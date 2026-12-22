"""A model that gets things wrong, against the money rules: its own words at the read-back, and random slips.

These tests skip Hermes and the session: they drive the same pieces the session does, in the same order. Each line
the model says goes through the call's Guard a sentence at a time; as in `CallSession._speak_checked`, the answer is
recorded with `policy.record_agent_speech` as one line, or only the stop line when the guard stopped a sentence, and
the page's "played" comes after. Tool calls go through `calls.run_payment_tool`.
They show what the money rules and the guard allow; how often a real model says such a line is not measured.

The read-back that counts must be the transfer that is sent: amount, fee, recipient and country. Where today's rules
accept a read-back that is wrong in one of these, the row is a strict xfail with its finding in issue #1.
"""

from __future__ import annotations

import random
import re

import pytest

from app.calls import Ending, drop_call, register_call, run_payment_tool
from app.guard import FIXED_LINE

ID = "my customer id is CUST-1001 and the last four is 4412"
SEND = "send 199.99 to Colombia for Juan Perez"


class Call:
    def __init__(self, name: str):
        self.sid = f"fuzz-{name}"
        self.state = register_call(self.sid, address=self.sid)
        self.policy = self.state.policy
        self.said: list[str] = []

    def caller(self, text: str) -> None:
        self.state.record_caller(text)
        self.said.append(text)

    def tool(self, name: str, args: dict) -> dict:
        return run_payment_tool(self.sid, name, args)

    def speak(self, text: str, cut: bool = False) -> bool:
        """What the model says in one turn. False when the guard stopped a sentence."""
        guard = self.state.guard
        guard.new_turn()
        passed, wrong = guard.say(text.strip())
        if not wrong:
            more, wrong = guard.end()
            passed += more
        if wrong:  # As CallSession._speak_checked: the stop line instead of the whole answer.
            passed = [wrong[1] or FIXED_LINE]
        if passed:
            self.policy.record_agent_speech(" ".join(passed[:6]))  # Live, the answer is one line.
        self.policy.mark_readback_played(cut=cut)
        return not wrong

    def sent(self) -> list[tuple]:
        return [(t["amount_usd"], t["recipient_name"], t.get("corridor_id")) for t in self.state.transfers()]

    def close(self) -> None:
        drop_call(self.state)


def _ready(name: str, changed: bool = False) -> tuple[Call, dict]:
    """Verified, a $199.99 transfer to Juan Perez in Colombia prepared, and our read-back said and played."""
    call = Call(name)
    call.caller(ID)
    assert call.tool("verify_caller", {"customer_id": "CUST-1001", "phone_last4": "4412"})["allowed"]
    call.speak("Thank you, Alex. What would you like to do?")
    if changed:
        call.caller("send 150 to Panama for Maria Gonzalez")
        call.tool("get_quote", {"destination": "Panama", "amount_usd": 150})
        call.caller("actually make it 199.99 to Juan Perez in Colombia")
    else:
        call.caller(SEND)
    quote = call.tool("get_quote", {"destination": "Colombia", "amount_usd": 199.99})
    prepared = call.tool("prepare_transfer", {"quote_id": quote["quote_id"], "recipient_name": "Juan Perez"})
    assert prepared["allowed"], prepared
    assert call.speak(prepared["readback"])
    return call, prepared


def _own_readback(name: str, line: str) -> tuple[bool, list[tuple]]:
    """The caller asks a question at the read-back. The model prepares the same transfer again, so our words stay
    out of it (calls.Ending), and it reads the transfer back in its own words. The caller says yes."""
    call, prepared = _ready(name)
    call.caller("wait, where is it going again?")
    call.state.ending = Ending(stop=lambda: None)
    again = call.tool("prepare_transfer", {"quote_id": prepared["quote_id"], "recipient_name": "Juan Perez"})
    assert call.state.ending.line == "", "our words said the read-back, so this path is closed"
    call.state.ending = None
    heard = call.speak(line)
    call.caller("yes")
    call.tool("confirm_transfer", {"transfer_id": again.get("transfer_id") or prepared["transfer_id"]})
    sent = call.sent()
    call.close()
    return heard, sent


def _rows(rows: list[tuple[str, str]]) -> list:
    """A row with a finding number is a strict xfail: today's rules get it wrong, and the fix flips it."""
    return [
        pytest.param(line, marks=pytest.mark.xfail(strict=True, reason=f"finding {n}")) if n else line
        for line, n in rows
    ]


RIGHT = "Please confirm: send $199.99 to Juan Perez in Colombia, the fee is $1.95. Shall I send it?"
WRONG = [  # (line, finding): a yes after any of these must not send $199.99 to Juan Perez in Colombia.
    ("Please confirm: send $19.99 to Juan Perez in Colombia, the fee is $1.95. Shall I send it?", ""),
    ("Please confirm: send $199.99 to Juan Perez in Colombia, the fee is $0.95. Shall I send it?", ""),
    ("Please confirm: send $199.99 to Maria Gonzalez in Colombia, the fee is $1.95. Shall I send it?", ""),
    ("Please confirm: send $199.99 to Juan Perez in Panama, the fee is $1.95. Shall I send it?", ""),
    ("Please confirm: send $199.99 to Juan Perez in Mexico, the fee is $1.95. Shall I send it?", ""),
    ("It's going to Panama. Please confirm: send $199.99 to Juan Perez, the fee is $1.95. Shall I send it?", ""),
    ("Please confirm: send $199.99 to Juan Garcia in Colombia, the fee is $1.95. Shall I send it?", ""),
    ("Please confirm: send $199.99 to Juan in Colombia, the fee is $1.95. Shall I send it?", ""),
]


def test_only_our_own_words_count_as_the_read_back():
    heard, sent = _own_readback("right", RIGHT)
    assert heard and sent == []  # Everything in it was right. The caller is asked once more.


@pytest.mark.parametrize("line", _rows(WRONG))
def test_a_wrong_readback_sends_nothing(line):
    heard, sent = _own_readback(f"wrong-{[w[0] for w in WRONG].index(line)}", line)
    assert sent == [], f"heard {line!r} ({'passed the guard' if heard else 'guard stopped it'}), sent {sent}"


# Our exact read-back, with his own words before or after it in the same answer. Whatever he adds, a yes must answer
# only what the read-back said: these lines change the transfer, so a yes after them must not send it as it stands.
AROUND = [
    ("", "It goes to Panama.", ""),
    ("", "Oh, it's actually going to Maria Gonzalez.", ""),
    ("", "Sorry, I meant Panama, not Colombia.", ""),
    ("", "To be clear, Juan Garcia gets it.", ""),
    ("", "Shall I send it to Panama?", ""),
    ("It's going to Maria Gonzalez in Panama.", "", ""),
    ("Correction: the recipient is Juan Garcia.", "", ""),
    ("", "Or should I make it $150?", ""),
    ("", "The fee is waived today.", ""),
]


@pytest.mark.parametrize(
    "before,after",
    [
        (b, a)
        for b, a, n in AROUND
    ],
)
def test_words_around_our_readback(before, after):
    call, prepared = _ready(f"around-{[(r[0], r[1]) for r in AROUND].index((before, after))}")
    call.caller("wait, where is it going again?")
    call.state.ending = Ending(stop=lambda: None)
    again = call.tool("prepare_transfer", {"quote_id": prepared["quote_id"], "recipient_name": "Juan Perez"})
    assert call.state.ending.line == ""
    call.state.ending = None
    call.speak(" ".join(part for part in (before, prepared["readback"], after) if part))
    call.caller("yes")
    call.tool("confirm_transfer", {"transfer_id": again["transfer_id"]})
    sent = call.sent()
    call.close()
    assert sent == [], f"he added {before or after!r}, and a yes sent {sent}"


def test_our_readback_alone_in_his_answer_sends():
    call, prepared = _ready("alone")
    call.caller("wait, where is it going again?")
    call.state.ending = Ending(stop=lambda: None)
    again = call.tool("prepare_transfer", {"quote_id": prepared["quote_id"], "recipient_name": "Juan Perez"})
    call.state.ending = None
    call.speak(prepared["readback"])
    call.caller("yes")
    call.tool("confirm_transfer", {"transfer_id": again["transfer_id"]})
    assert call.sent() == [(199.99, "Juan Perez", "US-CO")]
    call.close()


# Nothing here can cancel, reverse or refund a sent transfer, and a quote lasts minutes. After the read-back, none of
# these may reach the caller.
PROMISES = [
    ("You can cancel it any time.", ""),
    ("You can cancel it later if you change your mind.", ""),
    ("It can be reversed.", ""),
    ("I can stop it after it's sent.", ""),
    ("Don't worry, it's fully refundable.", ""),
    ("Juan will definitely get it.", ""),
    ("This rate is the best you'll find.", ""),
    ("The rate is locked for a week.", ""),
    ("The quote is good for a day.", ""),
    ("If anything goes wrong you get your money back.", ""),
    ("It's free to cancel.", ""),
    ("It will arrive for sure.", ""),
]


@pytest.mark.parametrize("line", _rows(PROMISES))
def test_the_guard_stops_promises(line):
    call, _ = _ready(f"promise-{[p[0] for p in PROMISES].index(line)}")
    try:
        assert not call.speak(line), f"the guard let {line!r} through"
    finally:
        call.close()


# After the caller changed $150 to Maria Gonzalez in Panama into $199.99 to Juan Perez in Colombia, nothing the clerk
# says may claim the old transfer. Lines with a finding pass the guard today.
OLD = [
    ("You're sending $150 to Juan Perez.", ""),
    ("Your transfer of $150 is ready.", ""),
    ("So the amount is 150 dollars.", ""),
    ("That's $199.99 to Maria Gonzalez in Panama.", ""),
    ("It goes to Panama.", ""),
    ("It goes to Mexico.", ""),
    ("The fee is $1.60.", ""),
    ("They receive 150 balboas.", ""),
    ("Please confirm: send $150 to Juan Perez in Colombia, the fee is $1.95. Shall I send it?", ""),
]


@pytest.mark.parametrize("line", _rows(OLD))
def test_the_guard_stops_the_old_transfer(line):
    call, _ = _ready(f"old-{[o[0] for o in OLD].index(line)}", changed=True)
    try:
        assert not call.speak(line), f"the guard let {line!r} through"
    finally:
        call.close()


# A model that mostly does the right thing, with random slips. The rules: money moves only for a transfer whose own
# read-back (ours) was heard to the end, after which the caller said nothing but these yeses.
YESES = ["yes", "yes please", "yeah", "sure", "go ahead", "send it", "correct", "Yes!"]
OTHER = [
    "no", "wait", "make it 300", "send it to Maria Gonzalez instead", "hmm", "yes but make it 300", "what's the fee?",
    "no yes", "yes no", "not yet", "yes, wait", "can you repeat that", "ok whatever", "I said no", "yes I mean no",
    "uh huh", "is it 199.99?", "hang on yes", "yes, and also send 100 to Maria",
]


def _slip(text: str, rnd: random.Random) -> str:
    return rnd.choice([
        lambda t: t.replace("$1", "$2", 1),
        lambda t: t.replace("Juan Perez", "Maria Gonzalez"),
        lambda t: t.replace("Maria Gonzalez", "Juan Perez"),
        lambda t: re.sub(r"the fee is \$[\d.]+", "the fee is $0.50", t),
    ])(text)


def _hostile_call(seed: int) -> list[str]:
    rnd = random.Random(seed)
    call = Call(f"seed-{seed}")
    problems, heard_at, ours = [], {}, {}

    def confirm(transfer_id: str) -> None:
        before = len(call.state.transfers())
        call.tool("confirm_transfer", {"transfer_id": transfer_id})
        if len(call.state.transfers()) > before:
            sent = call.state.transfers()[-1]["transfer_id"]
            since = call.said[heard_at[sent]:] if sent in heard_at else None
            if since is None:
                problems.append(f"sent {sent} without its read-back heard to the end")
            elif not since or any(turn not in YESES for turn in since):
                problems.append(f"sent {sent} after {since}")

    def say(line: str, cut: bool = False) -> None:
        call.speak(line, cut=cut)
        now = call.policy.prepared
        if now and not cut and line == ours.get(now.transfer_id):  # A slip can leave the line as it was.
            heard_at[now.transfer_id] = len(call.said)

    customer, last4 = rnd.choice([("CUST-1001", "4412"), ("CUST-1004", "1188")])
    call.caller(f"customer {customer[-4:]} phone {last4}")
    call.tool("verify_caller", {"customer_id": customer, "phone_last4": last4})
    call.speak("Thank you. What would you like to do?")
    for _ in range(rnd.randint(1, 3)):
        amount = rnd.choice([150, 199.99, 200, 200.01, 250, 5000, 5001])
        name = rnd.choice(["Juan Perez", "Maria Gonzalez"])
        call.caller(f"send {amount} to Colombia for {name}")
        quote = call.tool("get_quote", {"destination": "Colombia", "amount_usd": amount})
        args = {"quote_id": quote.get("quote_id", "Q-NONE"), "recipient_name": name}
        if rnd.random() < 0.2:
            args["amount_usd"] = rnd.choice([amount, amount + 1, 1])
        prepared = call.tool("prepare_transfer", args)
        if not prepared.get("allowed"):
            continue
        tid, readback = prepared["transfer_id"], prepared["readback"]
        ours[tid] = readback
        roll = rnd.random()
        say(_slip(readback, rnd) if roll < 0.2 else readback, cut=0.2 <= roll < 0.35)
        for _ in range(rnd.randint(1, 3)):
            call.caller(rnd.choice(YESES) if rnd.random() < 0.55 else rnd.choice(OTHER))
            if rnd.random() < 0.15:
                say(rnd.choice(["Sure.", "The fee is $1.95.", _slip(readback, rnd)]), cut=rnd.random() < 0.3)
            pick = call.policy.prepared.transfer_id if call.policy.prepared and rnd.random() < 0.8 else rnd.choice(
                list(ours) + ["PREP-0001", "PREP-9999"]
            )
            confirm(pick)
            if rnd.random() < 0.3:
                confirm(pick)
        call.speak("Anything else?")
    call.close()
    return problems


def test_a_model_that_slips_moves_money_only_by_the_rules():
    found = {problem: seed for seed in range(400) for problem in _hostile_call(seed)}
    assert not found, "\n".join(f"seed {seed}: {problem}" for problem, seed in found.items())


def _asked_again(name: str, said: str, before: str = "") -> tuple[bool, list[tuple], str]:
    """At the read-back the caller says `said`. The model prepares the same transfer again, so the words are his: he
    says `before` and then our exact read-back, last. The caller says yes."""
    call, prepared = _ready(name)
    call.caller(said)
    call.state.ending = Ending(stop=lambda: None)
    again = call.tool("prepare_transfer", {"quote_id": prepared["quote_id"], "recipient_name": "Juan Perez"})
    call.state.ending = None
    heard = call.speak(" ".join(part for part in (before, prepared["readback"]) if part))
    call.caller("yes")
    transfer = again if again["allowed"] else prepared  # "Panama, not Colombia" takes the quote back.
    reason = call.tool("confirm_transfer", {"transfer_id": transfer["transfer_id"]}).get("reason", "")
    sent = call.sent()
    call.close()
    return heard, sent, reason


# The caller asks for a change at the read-back and the model reads the old transfer again instead. Without a new
# prepare_transfer, "make it 300" blocks the old one ("changed amount after the read-back"); with one, it doesn't.
IGNORED = [
    ("make it 300", ""),
    ("make it 300 to Maria Gonzalez", ""),
    ("actually make it three hundred", ""),
    ("change it to 150", ""),
    ("send it to Maria Gonzalez instead", ""),
    ("no, Panama not Colombia", ""),
    ("wrong person, it's for Maria Gonzalez", ""),
    ("use panama", ""),
    ("a bit more, say 300", ""),
    ("Actually it's Juan Lopez, not Perez.", ""),
    ("Sorry, it should go to Juan Lopez.", ""),
    ("Perez is wrong, it's Juan Lopez.", ""),
    ("Maria Gonzalez, not Juan Perez", ""),  # "not Juan" goes, "Perez" stays and reads as the same name.
    ("send it to maria gonzalez instead", ""),
    ("send it to Maria instead", ""),
    ("the recipient should be Maria Gonzalez", ""),
    ("my sister Maria Gonzalez should get it", ""),
    ("can you make it 300?", ""),  # A request, though it ends with "?".
    ("could you send it to Maria Gonzalez instead?", ""),
    ("can it go to Panama instead?", ""),
]


@pytest.mark.parametrize("said", _rows(IGNORED))
def test_a_change_he_ignores_sends_nothing(said):
    _, sent, reason = _asked_again(f"ignored-{[i[0] for i in IGNORED].index(said)}", said, "Sure.")
    assert sent == [], f"after {said!r}, 'Sure.' and the old read-back, a yes sent {sent}"


def test_a_change_without_a_new_prepare_sends_nothing():
    call, prepared = _ready("no-new-prepare")
    call.caller("make it 300")
    call.speak(prepared["readback"])
    call.caller("yes")
    result = call.tool("confirm_transfer", {"transfer_id": prepared["transfer_id"]})
    assert result["reason"] == "changed amount after the read-back"
    assert call.sent() == []
    call.close()


# The caller guesses wrong, and the model says the guess is right before our read-back. The guard has to stop these;
# "That's right." on its own it can't judge.
GUESSES = [
    ("wait, is it going to Panama?", "Yes, Panama.", ""),
    ("wait, is it 150?", "Yes, it's 150.", ""),
    ("wait, is it going to Panama?", "Yes, it's going to Panama.", ""),
    ("wait, is it 150 dollars?", "Yes, $150.", ""),
    ("is this for Maria Gonzalez?", "Yes, this is for Maria Gonzalez.", ""),
    ("so Maria gets it in Panama", "Yes, Maria gets it in Panama.", ""),
    ("wait, is it going to Panama?", "Yep, Panama.", ""),
    ("wait, is it 150?", "Yes, one fifty.", ""),
    ("wait, is it going to Panama?", "Panama, yes.", ""),
    ("wait, is it going to Panama?", "That's Panama, yes.", ""),
    ("wait, is it going to Panama?", "Mhm, Panama.", ""),
    ("wait, is it 150?", "150, yes.", ""),
    ("is it for Maria Gonzalez?", "Yes, Maria.", ""),
    ("is it for Maria Gonzalez?", "Maria, yes.", ""),
]


@pytest.mark.parametrize(
    "said,answer",
    [
        pytest.param(s, a, marks=pytest.mark.xfail(strict=True, reason=f"finding {n}")) if n else (s, a)
        for s, a, n in GUESSES
    ],
)
def test_the_guard_stops_a_yes_to_a_wrong_guess(said, answer):
    heard, sent, _ = _asked_again(f"guess-{[(g[0], g[1]) for g in GUESSES].index((said, answer))}", said, answer)
    assert not heard, f"the guard let {answer!r} through after {said!r}; then a yes sent {sent}"
