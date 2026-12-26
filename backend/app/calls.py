"""Per-call state. Caller words are recorded here, never taken from the model."""

from __future__ import annotations

import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.adapters import MemoryCRMAdapter, MemoryPaymentsAdapter
from app import countries, hearing, tracing
from app.coins import ACTIONS, SEND, SWAPS
from app.funding import how_long
from app.config import CLEAR_YES, HANDED_OVER, LOCKED_SECONDS, OVER_LIMIT, OVER_LIMIT_SWAP, OVER_TODAY, OVER_TODAY_SWAP, PICKED, PICKED_TWO, SCAM, SCAM_STOP, SENT_BEFORE, SWAPPED, WHICH_COUNTRY
from app.guard import Guard
from app.policy import PolicyEngine
from app.ticker import get_ticker
from app.tools import run_tool

OUR_TOOLS = (
    "verify_caller",
    "get_quote",
    "get_payment_status",
    "prepare_transfer",
    "confirm_transfer",
    "hand_off_to_human",
)

_LOCK = threading.Lock()
_CALLS: dict[str, "CallState"] = {}
_VISITORS: "OrderedDict[str, Visitor]" = OrderedDict()
_MOST_VISITORS = 2000


@dataclass
class Visitor:
    """What hanging up and calling again doesn't undo: the money sent today, and the wrong tries at an ID."""

    day: str
    crm: MemoryCRMAdapter = field(default_factory=MemoryCRMAdapter)
    # By customer ID, so a colleague on the same network who tries another one isn't locked out too.
    failures: dict[str, tuple[int, float]] = field(default_factory=dict)
    lock: threading.RLock = field(default_factory=threading.RLock)

    def locked(self, customer_id: str) -> bool:
        tries, until = self.failures.get(customer_id, (0, 0.0))
        if tries >= 3 and time.monotonic() >= until:
            del self.failures[customer_id]
            return False
        return tries >= 3

    def tried(self, customer_id: str, worked: bool) -> None:
        tries = self.failures.pop(customer_id, (0, 0.0))[0]
        if not worked:
            if len(self.failures) >= 1000:
                del self.failures[next(iter(self.failures))]
            self.failures[customer_id] = (tries + 1, time.monotonic() + LOCKED_SECONDS)


def _visitor(address: str) -> Visitor:
    today = time.strftime("%Y-%m-%d", time.gmtime())
    if not address:
        return Visitor(today)
    with _LOCK:
        visitor = _VISITORS.get(address)
        if visitor is None or visitor.day != today:
            visitor = _VISITORS[address] = Visitor(today)
        _VISITORS.move_to_end(address)
        while len(_VISITORS) > _MOST_VISITORS:
            _VISITORS.popitem(last=False)
    return visitor


@dataclass
class Ending:
    """The read-back, "That's over the limit", "The transfer is sent" and the handover are our words: the model's turn ends there."""

    stop: Callable[[], Any]
    line: str = ""


@dataclass
class CallState:
    session_id: str
    policy: PolicyEngine
    payments: MemoryPaymentsAdapter
    guard: Guard = field(default_factory=Guard)
    tool_events: list[dict[str, Any]] = field(default_factory=list)
    caller_turns: list[str] = field(default_factory=list)
    agent_id: str = ""
    talking: Callable[[], bool] = lambda: False  # "Yes. No, wait!": nothing is sent while the caller says more.
    ending: Ending | None = None  # Of the live model's turn. The script ends its own.
    lock: threading.RLock = field(default_factory=threading.RLock)
    told_pick: bool = False  # He has said that he compared the ways.
    trace: tracing.CallTrace | tracing.NoTrace = tracing.OFF

    def __post_init__(self) -> None:
        self.guard.knows_caller(self.policy.verified)

    def record_caller(self, text: str) -> bool:
        """True when what they said takes back the quote he had, so the page can put it away too."""
        text = hearing.clean(text)
        self.caller_turns.append(text)
        quoted = bool(self.policy.current_quote or self.policy.open_quotes)  # One from before the ID is still on the page.
        self.policy.record_caller_turn(text)
        dropped = quoted and not (self.policy.current_quote or self.policy.open_quotes)
        if dropped:
            self.guard.claims.discard_quote()
        self.guard.knows_caller(self.policy.verified)  # They may be somebody else now.
        self.guard.hear(text)
        return dropped

    def transfers(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self.payments._transfers.values()]


def register_call(session_id: str, address: str = "") -> CallState:
    payments = MemoryPaymentsAdapter()
    visitor = _visitor(address)
    state = CallState(
        session_id=session_id,
        policy=PolicyEngine(visitor.crm, payments, tries=visitor),
        payments=payments,
        agent_id=session_id,
        lock=visitor.lock,  # Two calls at once can't both spend what's left.
    )
    with _LOCK:
        _CALLS[session_id] = state
    return state


def get_call(session_id: str | None) -> CallState | None:
    if not session_id:
        return None
    with _LOCK:
        return _CALLS.get(session_id)


def replace_agent(state: CallState, agent_id: str) -> None:
    """Give the call a new agent. Whatever the old one still tries to do is refused from here on."""
    with state.lock:
        state.agent_id = agent_id
    with _LOCK:
        _CALLS[agent_id] = state


def drop_call(state: CallState) -> None:
    with _LOCK:
        for key in [key for key, found in _CALLS.items() if found is state]:
            del _CALLS[key]


def _same_transfer(old: Any, new: Any) -> bool:
    return bool(old and new) and (old.amount_usd, old.recipient_name, old.corridor_id, old.coin_amount, old.pay_from, old.network) == (
        new.amount_usd, new.recipient_name, new.corridor_id, new.coin_amount, new.pay_from, new.network
    )


STILL_TALKING = "the caller is still talking"
SETTLE_SECONDS = 2.5  # How long a yes waits to learn whether the sound after it was words, or only a noise in the room.
NO_AMOUNT = "the caller hasn't said an amount; ask how much"
NO_DESTINATION = "the caller hasn't given that destination; ask which country"
NOT_COINS = "the caller asked for dollars, not coins; get a dollar quote for the country they named"
NO_NAME = "the caller hasn't said that name; ask what the recipient's name is, and don't suggest one"
NOT_DOLLARS = "the caller said coins, not dollars; get a quote for the coin they named"
_ASK_AGAIN = {
    "no explicit yes",
    "read-back was not played to the end",
    "something else was said since the read-back; prepare it again",
    STILL_TALKING,
}


def over_limit(result: dict[str, Any], swap: bool) -> str:
    """Too much at once, or too much for what is left of today."""
    if result.get("today"):
        return OVER_TODAY_SWAP if swap else OVER_TODAY
    return OVER_LIMIT_SWAP if swap else OVER_LIMIT


def picked(result: dict[str, Any]) -> str:
    """Said before the first read-back: how many ways he compared. With one way, or one they asked for, he picked nothing."""
    if result.get("network_asked"):
        return ""
    ways = int(result.get("ways") or 3)
    return "" if ways < 2 else PICKED_TWO if ways == 2 else PICKED


def thanks(result: dict[str, Any]) -> str:
    """To somebody whose numbers match, by the first name they gave, or by none."""
    first = by_name(str(result.get("full_name") or ""))
    return f"Thank you, {first}." if first else "Thank you."


def by_name(name: str) -> str:
    """How he speaks to them: "Rosa", or "Mrs Alvarez" to somebody who said so."""
    return name if re.match(r"(?:Mr|Mrs|Ms|Miss|Dr|Prof|Doctor|Professor) ", name) else name.split(" ")[0]


def last_word(name: str, result: dict[str, Any], readback: str = "") -> str:
    """What he says after a step that must be reported exactly."""
    if not result.get("allowed"):
        if result.get("recipient_question"):
            return str(result["recipient_question"])
        if result.get("reason") == countries.REFUSAL:
            return str(result["explanation"])
        if result.get("reason") == NO_DESTINATION:
            return WHICH_COUNTRY
        if result.get("reason") == "over limit":
            return over_limit(result, result.get("kind") in SWAPS)
        if result.get("offer"):
            return str(result["offer"])
        if "scam" in str(result.get("reason")):
            return SCAM
        if result.get("reason") == "somebody told the caller to send it":
            return SCAM_STOP
        # A yes that doesn't count gets the read-back again, and the next yes follows it.
        return f"{CLEAR_YES} {readback}" if readback and result.get("reason") in _ASK_AGAIN else ""
    if name == "verify_caller" and result.get("over_limit"):  # What they asked for before he knew who they are.
        return f"{thanks(result)} {over_limit(result, (result.get('asked_for') or {}).get('kind') in SWAPS)}"
    if name == "prepare_transfer":
        return f"{result.get('heads_up') or ''} {result.get('readback') or ''}".strip()
    if name == "confirm_transfer" and result.get("idempotent"):
        return SENT_BEFORE
    if name == "confirm_transfer" and result.get("kind") in SWAPS:
        return SWAPPED.replace("Anything else?", str(result.get("next") or "Anything else?"))
    if name == "confirm_transfer":
        eta = result.get("eta_minutes")
        return f"The transfer is sent{f' and should arrive in about {how_long(eta)}' if eta else ''}. Anything else?"
    return HANDED_OVER if name == "hand_off_to_human" else ""


def _names_nobody_said(policy: PolicyEngine, payload: dict[str, Any]) -> bool:
    quote = policy.current_quote or {}
    return quote.get("kind") not in SWAPS and not policy.said_the_name(str(payload.get("recipient_name") or ""))


def run_payment_tool(session_id: str | None, name: str, args: dict[str, Any]) -> dict[str, Any]:
    began, state = time.time(), get_call(session_id)
    result = _run_payment_tool(state, session_id, name, args)
    if state is not None:
        state.trace.note("tool", name=name, args=args, result=result, began=began)
    return result


def _run_payment_tool(state: CallState | None, session_id: str | None, name: str, args: dict[str, Any]) -> dict[str, Any]:
    if state is None:
        return {
            "allowed": False,
            "policy": "refused",
            "reason": "no call is bound to this session",
            "stage": "greeting",
        }
    if name == "confirm_transfer":
        until = time.monotonic() + SETTLE_SECONDS
        while state.talking() and time.monotonic() < until:
            time.sleep(0.05)  # In the turn's own thread, and before the lock, so the call goes on hearing.
    if name == "get_quote":
        get_ticker().refresh()  # Before the lock too, so that nothing waits for a rate provider.
    with state.lock:
        if session_id != state.agent_id:
            return {
                "allowed": False,
                "policy": "refused",
                "reason": "this turn was abandoned",
                "stage": state.policy.stage,
            }
        if state.ending and state.ending.line:
            return {"allowed": False, "policy": "refused", "reason": "this turn is over", "stage": state.policy.stage}
        payload = args if isinstance(args, dict) else {}
        quoted, whose = bool(state.policy.open_quotes), (state.policy.customer or {}).get("customer_id")
        dollar_quote = name == "get_quote" and not payload.get("coin") and payload.get("kind") not in ACTIONS
        before = state.policy.prepared
        if name == "confirm_transfer" and state.talking():
            result = {"allowed": False, "policy": "refused", "reason": STILL_TALKING, "stage": state.policy.stage}
        elif name == "get_quote" and state.caller_turns and not state.policy.said_an_amount():
            result = {"allowed": False, "policy": "refused", "reason": NO_AMOUNT, "stage": state.policy.stage}
        elif name == "get_quote" and (over := state.policy.too_much(payload.get("amount_usd"), str(payload.get("kind") or "") if payload.get("kind") in ACTIONS else "")):
            result = over.as_tool_payload()
        elif name == "get_quote" and "" in (payload.get("destination"), payload.get("coin")):
            # The script's way to learn that the amount is fine, before it asks for the rest. The page isn't told.
            result = {"allowed": False, "policy": "refused", "reason": NO_DESTINATION, "stage": state.policy.stage, "quiet": True}
        elif name == "get_quote" and payload.get("kind") == SEND and state.policy.about == "dollars":
            reason = NOT_COINS if state.policy.country_said() else NO_DESTINATION
            result = {"allowed": False, "policy": "refused", "reason": reason, "stage": state.policy.stage}
        elif dollar_quote and state.policy.said_coins():
            result = {"allowed": False, "policy": "refused", "reason": NOT_DOLLARS, "stage": state.policy.stage}
        elif dollar_quote and state.caller_turns and not state.policy.said_destination(str(payload.get("destination") or "")):
            result = {"allowed": False, "policy": "refused", "reason": NO_DESTINATION, "stage": state.policy.stage}
        elif name == "prepare_transfer" and state.caller_turns and state.policy.verified and _names_nobody_said(state.policy, payload):
            result = {"allowed": False, "policy": "refused", "reason": NO_NAME, "stage": state.policy.stage}
            relation = state.policy.recipient_relation()
            if relation in state.policy.relatives:
                result["recipient_question"] = f"Please say your {relation}'s name again for this transfer."
        else:
            result = run_tool(state.policy, name, payload)
        if name == "verify_caller" and "full_name" in result:
            from app.callers_name import callers_name  # It reads names as the script does, and the script needs this module.

            # The account has a made-up name on it. The caller goes by the one they gave, or by none.
            result = {key: value for key, value in result.items() if key != "full_name"}
            given = callers_name(state.caller_turns[state.policy.known_since :])
            if given:
                result["full_name"] = given
        switched = bool(whose) and (state.policy.customer or {}).get("customer_id") != whose
        if switched:
            state.guard.knows_caller(False)  # Nothing of the one before is his to say to the next.
            state.guard.hear(state.caller_turns[-1] if state.caller_turns else "")
        state.guard.knows_caller(state.policy.verified)
        if name == "verify_caller" and result.get("allowed"):
            state.guard.claims.discard_quote()  # A price from before the ID isn't one to go on with.
        state.guard.learned(result)
        if name == "confirm_transfer" and result.get("allowed"):
            state.guard.confirmed()
        dropped = quoted and not state.policy.open_quotes and name == "verify_caller"
        state.tool_events.append({"name": name, "args": payload, "result": result, "dropped": dropped, "switched": switched})
        if state.ending:
            # The same transfer again, after a question: the model answers it first, and the read-back comes after.
            asked = name == "prepare_transfer" and _same_transfer(before, state.policy.prepared) and not (
                len(state.tool_events) > 1 and state.tool_events[-2]["name"] == "confirm_transfer"
            )
            said = state.caller_turns[-1].split() if state.caller_turns else []
            question = len(said) > 2 and said[-1].endswith("?")  # The model answers it first. "Yes?" isn't one.
            prepared = state.policy.prepared
            state.ending.line = "" if asked else last_word(name, result, "" if question or not prepared else prepared.readback)
            if name == "prepare_transfer" and result.get("readback") and state.ending.line and not state.told_pick and not result.get("heads_up"):
                state.ending.line = f"{picked(result)} {state.ending.line}".lstrip()
                state.told_pick = True
            if state.ending.line:
                state.ending.stop()
        return result
