"""Calls as traces in Langfuse: one trace for a call, one step for a turn. Off unless both keys are set.

During a call nothing here does more than add a note to a list. When the call is over, one background thread masks the
notes, puts them in order and hands them to Langfuse's SDK, so a slow, full or broken Langfuse can't reach a caller.
"""

from __future__ import annotations

import atexit
import copy
import logging
import math
import os
import queue
import random
import re
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from app.redaction import redact

log = logging.getLogger("corridor.tracing")

MOST_NOTES = 3000  # In one call. A long one has a few hundred.
MOST_WAITING = 50  # Calls that wait to be sent. More are dropped.
MOST_CHARS = 4000
SEND_SECONDS = 5  # What one request to Langfuse may take, in the background.
LAST_SECONDS = 3.0  # What the server waits for Langfuse when it stops.

ENDED = {
    "over": "the caller hung up, or left",
    "line": "nothing came from the page any more",
    "time": "the call reached its time limit",
    "enough": "the caller said as much as one call has room for",
    "manners": "the clerk hung up after a warning about language",
    "broke": "something broke",
}


def enabled() -> bool:
    return all(os.getenv(name, "").strip() for name in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"))


def sample_rate() -> float:
    """The share of calls that is traced, 0 to 1. What can't be read counts as 1."""
    try:
        rate = float(os.getenv("LANGFUSE_SAMPLE_RATE", "").strip() or 1)
    except ValueError:
        return 1.0
    return min(1.0, max(0.0, rate)) if math.isfinite(rate) else 1.0


# --- During the call -------------------------------------------------------------------------------------------------


class NoTrace:
    """The call isn't traced."""

    on = False

    def note(self, kind: str, **data: Any) -> None:
        return None

    def end(self, why: str, **data: Any) -> None:
        return None


OFF = NoTrace()
_MOVED = ("kind", "amount_usd", "coin", "coin_amount", "recipient_name", "status")


class CallTrace:
    on = True

    def __init__(self, call_id: str) -> None:
        self.call_id = call_id
        self.notes: list[tuple[float, str, dict[str, Any]]] = []

    def note(self, kind: str, **data: Any) -> None:
        """Never waits and never raises. Lists are safe to add to from the turn's own thread."""
        try:
            if len(self.notes) < MOST_NOTES:
                self.notes.append((time.time(), kind, copy.deepcopy(data)))  # The call goes on changing its own.
        except Exception:
            pass

    def end(self, why: str, moved: Callable[[], list[dict[str, Any]]] | None = None, **data: Any) -> None:
        """`moved` is asked in here, so a fault in it can't keep the call from ending."""
        try:
            if moved:
                data["moved"] = [{key: item[key] for key in _MOVED if item.get(key) is not None} for item in moved()]
        except Exception:
            pass
        self.note("end", why=why, **data)
        try:
            _sender.waiting.put_nowait(self)
        except Exception:  # Full: Langfuse has been slow for many calls. This one isn't traced.
            pass


def begin(call_id: str) -> CallTrace | NoTrace:
    try:
        if not enabled() or _sender.client is None or random.random() >= sample_rate():
            return OFF
        return CallTrace(call_id)
    except Exception:
        return OFF


def on_model_answer(session_id: str = "", **said: Any) -> None:
    """Hermes' own hook after a request to the model: tokens, times and the answer as the model gave it."""
    _model_note(session_id, said, lambda: {
        "text": getattr(said.get("assistant_message"), "content", None) or "",
        "asks_for": [
            {"tool": call.function.name, "arguments": call.function.arguments}
            for call in getattr(said.get("assistant_message"), "tool_calls", None) or []
        ],
        "usage": said.get("usage"),
        "finish": said.get("finish_reason"),
        "first": said.get("first_chunk_at"),
    })


def on_model_error(session_id: str = "", **said: Any) -> None:
    error = said.get("error") or {}
    _model_note(session_id, said, lambda: {"error": f"{error.get('type')}: {error.get('message')}", "status": said.get("status_code")})


def _model_note(session_id: str, said: dict[str, Any], details) -> None:
    try:
        from app.calls import get_call

        call = get_call(session_id)
        if call is None or not call.trace.on or said.get("model") == "corridor-script":  # The script isn't a model.
            return
        call.trace.note("model", model=said.get("model"), began=said.get("started_at"), ended=said.get("ended_at"), **details())
    except Exception:
        pass


# --- What leaves the server ------------------------------------------------------------------------------------------

_KEYS = re.compile(r"\bAIza[\w-]{20,}|\b[ps]k-lf-[\w-]+|\bBearer\s+\S+")
_EMAIL = re.compile(r"[\w.+'-]+\s*@\s*[\w-]+(?:\s*\.\s*[\w-]+)+")
_WORD = r"[a-z0-9]+"
_SPOKEN_EMAIL = re.compile(
    rf"\b{_WORD}(?:\s+(?:dot|underscore|dash|hyphen|plus)\s+{_WORD})*\s+(?:at|@)\s+{_WORD}(?:\s+(?:dash|hyphen)\s+{_WORD})*(?:\s+dot\s+|\.){_WORD}(?:\s+dot\s+{_WORD})*\b",
    re.IGNORECASE,
)
_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b|(?<![\w:])(?:[0-9a-f]{0,4}:){3,7}[0-9a-f]{0,4}(?![\w:])", re.IGNORECASE)
_PHONE = re.compile(
    r"(?<![\w$.,])(?:\+?\d{1,3}[\s.-]*)?\(?\d{3}\)?[\s.-]*\d{3}[\s.-]*\d{4}(?!\w)"  # (555) 123-4567, 555.123.4567
    r"|\+\d[\d\s().-]{6,}\d"
    r"|(?<![\w$.,-])\(?\d(?:[\s()/-]*\d){8,}(?!\w)"  # Nine digits or more, however they are grouped.
    r"|(?<![\w$.,-])\d{3}-\d{4}(?![\w-])"
)
_DIGIT = r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine|double|triple|\d{1,4})"
_SAID_DIGITS = re.compile(rf"\b(?:{_DIGIT}[\s,.-]+){{6,}}{_DIGIT}\b", re.IGNORECASE)  # Seven or more in a row.
# 0.00234568 bitcoin is no account number, and a quote or a transfer has an ID of our own.
_OURS = re.compile(r"(?<![\d.])0\.\d{1,10}(?![\d.])|\b(?:Q|TX|PAY|PREP)-(?!\d{7,8}\b)[0-9A-F]{4,8}\b")


def mask(text: str) -> str:
    """Without what looks like a card, a phone number, an e-mail address, an IP address or a key. The demo's own customer
    IDs and last four digits stay."""
    cut = len(text) > MOST_CHARS
    if cut:  # First, so a very long line costs no time. Its last bit goes too, since half a number isn't recognised.
        text = text[: MOST_CHARS - 80]
    for name in ("GEMINI_API_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_PUBLIC_KEY"):
        if len(key := os.getenv(name, "").strip()) >= 8:
            text = text.replace(key, "[key]")
    text = _KEYS.sub("[key]", text)
    text = _SPOKEN_EMAIL.sub("[e-mail]", _EMAIL.sub("[e-mail]", text))
    text = _IP.sub("[address]", text)
    kept = _OURS.findall(text)
    text = _OURS.sub("\0", text.replace("\0", ""))
    text = redact(_SAID_DIGITS.sub("[number]", _PHONE.sub("[number]", text)))
    for ours in kept:
        text = text.replace("\0", ours, 1)
    return f"{text} [cut]" if cut else text


def clean(value: Any) -> Any:
    if isinstance(value, str):
        return mask(value)
    if isinstance(value, dict):
        return {str(key): clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [clean(item) for item in value]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return "[number]" if abs(value) >= 1e8 else value  # Nobody sends that much here. A phone or a card is as long.
    return mask(str(value))


# --- The trace, in plain dictionaries --------------------------------------------------------------------------------


def _step(kind: str, name: str, start: float, end: float | None = None, **rest: Any) -> dict[str, Any]:
    return {"kind": kind, "name": name, "start": start, "end": start if end is None else max(start, end), "steps": [], **rest}


_TURNS = {"greeting": "Greeting", "fixed": "Fixed line", "caller": "Turn"}
_INSTEAD = {"The guard": "a replacement, since the guard stopped the first answer", "The script": "the script"}
_CAUSES = {"answered", "replaced", "failed", "backup", "carry_on", "cut", "unsure", "broke_off"}


def build(trace: CallTrace) -> dict[str, Any]:
    """The notes as a tree: the call, its turns, and in each turn the model requests and tools."""
    began = trace.notes[0][0] if trace.notes else time.time()
    call = _step("agent", "Bank teller call", began, input={}, output={}, metadata={"call_id": trace.call_id})
    turns: list[dict[str, Any]] = []
    early: list[tuple[str, dict[str, Any]]] = []  # Between two turns, so it is why the next one goes as it does.
    late: list[tuple[str, float, dict[str, Any], float]] = []
    is_open = False
    for at, kind, data in trace.notes:
        call["end"] = max(call["end"], at)
        if kind == "start":
            call["metadata"].update(data)
        elif kind == "turn":
            begun = at - float(data.pop("ago", 0.0))
            turn = _step("span", _TURNS.get(str(data.get("by")), "Turn"), begun, at, input=data.get("said"), output=[], metadata={"why": []})
            turn["metadata"].update({key: value for key, value in data.items() if key not in ("said", "by") and value is not None})
            turns.append(turn)
            for earlier in early:
                _explain(turn, *earlier)
            early, is_open = [], True
        elif kind in ("model", "tool"):
            late.append((kind, float(data.get("began") or at), data, at))
        elif kind == "end":
            call["output"] = {"ended": ENDED.get(data.pop("why"), "the call ended"), **data}
        elif not turns or not is_open and kind != "cut" and kind != "latency":
            early.append((kind, data))
        elif kind == "say":
            turns[-1]["output"].append(data["line"])
        elif kind == "latency":
            turns[-1]["metadata"]["answered_after_ms"] = data["ms"]
        elif kind == "turn_end":
            turns[-1]["end"], is_open = max(turns[-1]["start"], at), False
        elif kind in _CAUSES:
            _explain(turns[-1], kind, data)
    for kind, started, data, at in sorted(late, key=lambda item: item[1]):
        # By when it began: what an abandoned turn still does belongs to that turn.
        turn = next((turn for turn in reversed(turns) if turn["start"] <= started), turns[0] if turns else call)
        turn["steps"].append(_model(turn, started, data, at) if kind == "model" else _tool(started, data, at))
    for number, turn in enumerate(turns):
        turn["name"] = f"{number + 1:02d} {turn['name']}"
        turn["output"] = " ".join(turn["output"])
        if not turn["metadata"]["why"]:
            del turn["metadata"]["why"]
    call["steps"] = [*call["steps"], *turns]
    call["input"] = {"caller": [turn["input"] for turn in turns if turn["input"]]}
    call["output"]["replaced_answers"] = sum(bool(turn.get("replaced")) for turn in turns)
    return call


def _explain(turn: dict[str, Any], kind: str, data: dict[str, Any]) -> None:
    why = turn["metadata"]["why"]
    if kind == "answered":
        turn["metadata"]["answered_by"] = data["by"]
        why.append(f"Answered by {data['by']}: {data['why']}")
    elif kind == "replaced":
        turn["level"], turn["replaced"] = "WARNING", True
        turn["metadata"]["answered_by"] = _INSTEAD.get(data["by"], "a fixed line")
        turn["status"] = f"{data['by']} replaced the answer: {data['why']}"
        why.append({"replaced_by": data["by"], "because": data["why"], "was": data.get("was", ""), "now": data.get("now", "")})
    elif kind == "failed":
        turn["level"] = "WARNING"
        why.append(f"Failed: {data['what']} ({data['error']})")
    elif kind == "backup":
        why.append("Gemini can't be used now, so the script answers for the rest of the call")
    elif kind == "carry_on":
        why.append(f"The clerk went on talking: {data['why']}")
    elif kind == "unsure":
        why.append(f"It was loud around the caller, so he asked again instead of acting on {data['what']}")
    elif kind == "broke_off":
        why.append(f"His voice broke off after {data['after']} s, and he said the rest again")
    elif kind == "cut":
        turn["metadata"]["cut_off_by_caller"] = True


def _model(turn: dict[str, Any], started: float, data: dict[str, Any], at: float) -> dict[str, Any]:
    before = [step["name"] for step in turn["steps"] if step["kind"] == "tool"]
    asked = {"result_of": before[-1]} if before else turn["input"]
    step = _step("generation", "Model", started, data.get("ended") or at, input=asked, model=data.get("model"), metadata={})
    if data.get("error"):
        step.update(level="ERROR", status=data["error"], output=None)
        if data.get("status"):
            step["metadata"]["http_status"] = data["status"]
        return step
    step["output"] = {key: data[key] for key in ("text", "asks_for") if data.get(key)}
    step["first"] = data.get("first")
    step["metadata"]["finish_reason"] = data.get("finish")
    step["usage"], step["cost"] = _usage(data.get("usage") or {}, str(data.get("model") or ""))
    return step


def _tool(started: float, data: dict[str, Any], at: float) -> dict[str, Any]:
    result = data["result"]
    step = _step("tool", data["name"], started, at, input=data["args"], output=result, metadata={"allowed": result.get("allowed")})
    if not result.get("allowed"):
        step.update(level="WARNING", status=str(result.get("reason") or "refused"))
    return step


def _usage(used: dict[str, Any], model: str) -> tuple[dict[str, int], dict[str, float]]:
    """Tokens as Hermes counted them, and the cost by Hermes' own price list. Empty where it isn't known."""
    names = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "reasoning_tokens")
    count = {name: max(0, int(used.get(name) or 0)) for name in names}
    if not any(count.values()):
        return {}, {}
    thought = min(count["reasoning_tokens"], count["output_tokens"])  # Hermes counts it in the output as well.
    tokens = {
        "input": count["input_tokens"], "output": count["output_tokens"] - thought, "output_reasoning_tokens": thought,
        "cache_read_input_tokens": count["cache_read_tokens"], "cache_creation_input_tokens": count["cache_write_tokens"],
    }
    tokens = {name: number for name, number in tokens.items() if number or name in ("input", "output")}
    try:
        from agent.usage_pricing import CanonicalUsage, estimate_usage_cost

        found = estimate_usage_cost(model, CanonicalUsage(**count), provider="google")
        return tokens, {"total": float(found.amount_usd)} if found.amount_usd is not None else {}
    except Exception:
        return tokens, {}


def units(step: dict[str, Any]) -> int:
    """What Langfuse counts: one for the trace, and one for each observation in it."""
    def observations(one: dict[str, Any]) -> int:
        return 1 + sum(observations(inner) for inner in one["steps"])

    return 1 + observations(step)


# --- The background thread -------------------------------------------------------------------------------------------


class Sender:
    def __init__(self) -> None:
        self.waiting: queue.Queue[CallTrace] = queue.Queue(MOST_WAITING)
        self.client: Any = None  # None: nothing can be sent.

    def start(self) -> None:
        """Imports the SDK, so it runs before the server has other threads: two of them importing at once can deadlock."""
        try:
            self.client = _connect()
        except Exception as exc:
            log.warning("calls aren't traced: %s", str(exc) if isinstance(exc, Unusable) else type(exc).__name__)
            return
        threading.Thread(target=self._work, name="tracing", daemon=True).start()

    def _work(self) -> None:
        while True:
            trace = self.waiting.get()
            try:
                send(self.client, build(trace))
            except Exception as exc:
                log.warning("a call wasn't traced: %s", type(exc).__name__)
            finally:
                self.waiting.task_done()

    def stop(self) -> None:
        """Send what is left, but don't keep the server waiting for it."""
        def rest() -> None:
            self.waiting.join()
            self.client.flush()

        if self.client is not None:
            last = threading.Thread(target=rest, daemon=True)
            last.start()
            last.join(LAST_SECONDS)


class Unusable(RuntimeError):
    """Its text is ours, so it can be logged."""


def _connect() -> Any:
    address = os.getenv("LANGFUSE_BASE_URL", "").strip()
    if not address:  # The SDK would go to the EU region, where keys of another one are refused.
        raise Unusable("LANGFUSE_BASE_URL isn't set")
    try:
        from langfuse import Langfuse
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
    except ImportError as exc:
        raise Unusable("the langfuse package isn't installed") from exc
    # Its own provider, so Hermes' or anybody else's spans can't end up here, and nothing about this machine is added.
    provider = TracerProvider(resource=Resource({"service.name": "corridor-demo"}), shutdown_on_exit=False)
    client = Langfuse(
        public_key=os.environ["LANGFUSE_PUBLIC_KEY"].strip(),
        secret_key=os.environ["LANGFUSE_SECRET_KEY"].strip(),
        base_url=address,
        timeout=SEND_SECONDS,
        tracer_provider=provider,
        sample_rate=1.0,  # `begin` has chosen the calls already.
    )
    atexit.unregister(client._resources.shutdown)  # It waits as long as Langfuse does. `stop` doesn't.
    return client


def send(client: Any, call: dict[str, Any]) -> None:
    from langfuse import propagate_attributes

    with propagate_attributes(trace_name=call["name"], tags=[clean(call["metadata"].get("mode") or "call")]):
        _observe(client, call, None)


def _observe(client: Any, step: dict[str, Any], parent: Any) -> None:
    """The SDK's `start_observation` begins now, and these began earlier, so the span is started here with its own time,
    the way the SDK itself does it for events."""
    from langfuse import LangfuseAgent, LangfuseGeneration, LangfuseSpan, LangfuseTool
    from opentelemetry import trace as otel

    kinds = {"agent": LangfuseAgent, "generation": LangfuseGeneration, "tool": LangfuseTool, "span": LangfuseSpan}
    # An empty context would lose the trace's name, so the parent goes on top of the present one.
    context = otel.set_span_in_context(parent) if parent is not None else None
    span = client._otel_tracer.start_span(step["name"], context=context, start_time=int(step["start"] * 1e9))
    more: dict[str, Any] = {}
    if step["kind"] == "generation":
        more = {"model": step["model"], "usage_details": step.get("usage") or None, "cost_details": step.get("cost") or None}
        if step.get("first"):
            more["completion_start_time"] = datetime.fromtimestamp(step["first"], timezone.utc)
    seen = kinds[step["kind"]](
        otel_span=span, langfuse_client=client, input=clean(step["input"]), output=clean(step["output"]),
        metadata=clean(step["metadata"]), level=step.get("level"), status_message=clean(step.get("status")), **more,
    )
    for inner in step["steps"]:
        _observe(client, inner, span)
    seen.end(end_time=int(step["end"] * 1e9))


_sender = Sender()


def start() -> None:
    """Once, first thing when the server starts. It asks Langfuse nothing."""
    if enabled():
        _sender.start()


def stop() -> None:
    """When the server stops. Not at exit: a server that is told to stop never gets that far."""
    _sender.stop()
