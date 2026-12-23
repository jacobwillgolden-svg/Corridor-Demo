"""Gemini misbehaving, and calls that end at awkward moments.

Each test drives a call through the real session, Hermes, the six tools, the money rules and the guard, with the
stand-in Google from test_backup.py in front of our local fake. Every test checks three things:
- the caller hears a sensible line in our own wording,
- no text of Google's or Hermes' (an error, a status code, a name) reaches any event the page gets,
- money moves at most once, and only where the test says it may.
"""

from __future__ import annotations

import asyncio
import re
import threading
import time

import pytest

from app import fake_gemini
from app.config import CANT_HEAR, MISHEARD, OUT_OF_TIME
from app.fake_gemini import _call, demo_handler, last_tool_payload, start_fake
from app.session import CallSession
from tests.test_backup import UGLY, Caller, google  # noqa: F401  (google is a fixture)
from tests.test_session import MemoryTransport

ID = "My customer id is CUST-1001 and the last four is 4412."
SEND = "Send 250 dollars to Panama for Maria Gonzalez."
READ_BACK = "Please confirm: send $250 to Maria Gonzalez in Panama"
# Words of Google's, Hermes' or Python's that no event may carry. The caller's own words ("you") are left out.
LEAKS = re.compile(
    r"error|exception|traceback|hermes|gemini|google|status code|\b[45]\d\d\b|max(?:imum)? iterations|scripted|"
    r"json|tool call|function|not found|invalid|unknown tool",
    re.IGNORECASE,
)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def no_leaks(transport) -> list[str]:
    found = []
    for event in transport.events:
        if not isinstance(event, dict) or event.get("type") in {"you", "audio"}:
            continue
        if event.get("type") == "error":
            found.append(f"an error event: {event}")
        for text in _strings({key: value for key, value in event.items() if key != "type"}):
            if LEAKS.search(text) or (event.get("type") in {"agent", "voice", "stopped"} and UGLY.search(text)):
                found.append(f"{event.get('type')}: {text!r}")
    return found


def heard(caller) -> list[str]:
    return [event["text"] for event in caller.seen("agent")]


def misbehaving(first: dict):
    """A text model that answers `first(said, body)` to the first request of a turn, then acts as the clerk's script.

    Requests from the backup (model "corridor-script") always get the script, so only the live model misbehaves.
    """

    def handler(body):
        messages = body.get("messages") or []
        if body.get("model") != "corridor-script" and messages and messages[-1].get("role") == "user":
            said = fake_gemini.last_user_text(body)
            for words, reply in first.items():
                if words in said:
                    return reply(body) if callable(reply) else reply
        return demo_handler(body)

    return handler


@pytest.fixture
def broken_json(monkeypatch):
    """Lets a reply carry tool-call arguments that aren't JSON at all, as a model can send."""
    whole, pieces = fake_gemini.completion_payload, fake_gemini.stream_chunks

    def payload(reply):
        found = whole(reply)
        for call, raw in zip(found["choices"][0]["message"].get("tool_calls") or [], reply.get("raw") or []):
            call["function"]["arguments"] = raw
        return found

    def chunks(reply):
        found = pieces(reply)
        raws = list(reply.get("raw") or [])
        for chunk in found:
            for call in chunk["choices"][0]["delta"].get("tool_calls") or []:
                if raws:
                    call["function"]["arguments"] = raws.pop(0)
        return found

    monkeypatch.setattr(fake_gemini, "completion_payload", payload)
    monkeypatch.setattr(fake_gemini, "stream_chunks", chunks)


async def _finish(caller) -> None:
    await caller.transport.inbox.put({"type": "hangup"})
    await asyncio.wait_for(caller.task, timeout=15)
    assert not no_leaks(caller.transport), no_leaks(caller.transport)


async def _to_read_back(caller) -> None:
    await caller.turn()
    await caller.says(ID)
    await caller.says(SEND)
    assert READ_BACK in " ".join(heard(caller)), heard(caller)


# 1. The text model answers with nothing usable.

@pytest.mark.parametrize(
    "reply",
    [
        pytest.param({"content": ""}, id="an empty message"),
        pytest.param({"content": "   \n  "}, id="only spaces"),
        pytest.param({"tool_calls": [_call("wire_money", {"to": "Maria", "amount": 250})]},
                     id="a tool that doesn't exist"),
        pytest.param({"tool_calls": [_call("get_quote", {})], "raw": ['{"destination": "Panama", "amount_usd": 2']},
                     id="a tool call with broken JSON"),
        pytest.param({"tool_calls": [_call("confirm_transfer", {})], "raw": ["send it now"]},
                     id="confirm with arguments that aren't JSON"),
    ],
)
async def test_an_answer_with_nothing_usable_is_still_answered(google, broken_json, reply):
    start_fake().reset(misbehaving({"Panama": reply}))
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    lines = len(heard(caller))
    await caller.says(SEND)
    said = heard(caller)[lines:]
    assert said and all(line.strip() for line in said), said
    assert not caller.session.state.transfers()
    await _finish(caller)


async def test_nothing_usable_at_the_yes_moves_no_money(google, broken_json):
    start_fake().reset(misbehaving({"yes": {"tool_calls": [_call("confirm_transfer", {})], "raw": ["{oops"]}}))
    caller = Caller()
    await _to_read_back(caller)
    await caller.says("yes")
    assert len(caller.session.state.transfers()) <= 1
    assert heard(caller)[-1].strip()
    await _finish(caller)


async def test_the_script_answers_when_the_model_says_something_untrue(google):
    start_fake().reset(misbehaving({"Panama": {"content": "There's no fee today, and it's guaranteed."}}))
    caller = Caller()
    await _to_read_back(caller)  # The caller still gets the true quote, read back.
    stopped = [event for event in caller.transport.events if event.get("type") == "stopped"]
    assert len(stopped) == 1 and READ_BACK in stopped[0]["text"]
    assert not any("no fee" in line or "guaranteed" in line for line in heard(caller))
    assert not caller.seen("mode")  # One stopped answer doesn't end the live call.
    await caller.says("yes")
    assert len(caller.session.state.transfers()) == 1
    await _finish(caller)


async def test_an_untrue_line_after_the_money_moved_never_sends_it_again(google):
    def eager(body):
        sent = last_tool_payload(body, "confirm_transfer")
        return {"content": "Maria has the money already."} if sent else demo_handler(body)

    start_fake().reset(lambda body: eager(body) if body.get("model") != "corridor-script" else demo_handler(body))
    caller = Caller()
    await _to_read_back(caller)
    await caller.says("yes")
    assert heard(caller)[-1].startswith("The transfer is sent")
    assert len(caller.session.state.transfers()) == 1
    await _finish(caller)


# 2. The text model asks for money twice.

def _confirm_twice(body):
    prepared = last_tool_payload(body, "prepare_transfer")
    transfer = prepared.get("transfer_id") or "PREP-0001"
    return {"tool_calls": [_call("confirm_transfer", {"transfer_id": transfer}),
                           _call("confirm_transfer", {"transfer_id": transfer})]}


def _prepare_and_confirm(body):
    quote = last_tool_payload(body, "get_quote").get("quote_id") or "Q-0"
    return {"tool_calls": [_call("prepare_transfer", {"quote_id": quote, "recipient_name": "Maria Gonzalez"}),
                           _call("confirm_transfer", {"transfer_id": "PREP-0002"})]}


async def test_confirm_twice_in_one_answer_sends_once(google):
    start_fake().reset(misbehaving({"yes": _confirm_twice}))
    caller = Caller()
    await _to_read_back(caller)
    await caller.says("yes")
    assert len(caller.session.state.transfers()) == 1
    assert any("sent" in line for line in heard(caller)[-2:]), heard(caller)
    await _finish(caller)


async def test_prepare_and_confirm_together_after_a_yes_sends_nothing_unread(google):
    start_fake().reset(misbehaving({"yes": _prepare_and_confirm}))
    caller = Caller()
    await _to_read_back(caller)
    await caller.says("yes")
    moved = caller.session.state.transfers()
    # The yes was for PREP-0001. A transfer prepared in the same breath hasn't been read back, so it can't go.
    assert all(item["transfer_id"] != "PREP-0002" for item in moved), moved
    assert len(moved) <= 1
    await _finish(caller)


# 3. Transcription gives something odd.

@pytest.mark.parametrize(
    "transcript",
    [
        pytest.param("", id="empty"),
        pytest.param("send money " * 400, id="4,000 characters"),
        pytest.param("Отправьте двести пятьдесят долларов в Панаму", id="another script"),
        pytest.param("パナマに二百五十ドル送ってください", id="Japanese"),
    ],
)
async def test_odd_transcripts_get_a_sensible_answer(google, transcript):
    caller = Caller()
    await caller.turn()
    start_fake().transcript = transcript
    lines = len(heard(caller))
    await caller.turn({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end"})
    said = heard(caller)[lines:]
    assert said and all(line.strip() for line in said), said
    assert CANT_HEAR not in said, "one odd transcript isn't a reason to stop listening"
    assert not caller.seen("mode")
    assert not caller.session.state.transfers()
    await _finish(caller)


# 4. The voice stops in the middle of the read-back.

def _voice_breaks_in_the_read_back(text, live=False, preferred="", **kwargs):
    from app.gemini import speak

    if "Please confirm" in text:
        yield speak("Please confirm: send", live)
        raise RuntimeError("voice broke off")
    yield speak(text, live)


async def test_a_yes_over_a_broken_read_back_moves_no_money(google, monkeypatch):
    """The voice breaks, and the caller speaks before the read-back is said again: that yes doesn't count."""
    monkeypatch.setattr("app.session.speak_stream", _voice_breaks_in_the_read_back)
    transport = MemoryTransport()
    transport.send_event = _without_played(transport)
    caller = Caller.__new__(Caller)
    caller.transport, caller.turns = transport, 0
    caller.session = CallSession(transport, call_seconds=60)
    caller.task = asyncio.create_task(caller.session.run(live=True))
    for words in (None, ID, SEND):
        if words is None:
            await _turn_played(caller)
        elif words == SEND:
            await _turn_cut(caller, words)
        else:
            await _turn_played(caller, words)
    await _turn_played(caller, "yes")
    assert not caller.session.state.transfers(), "the read-back wasn't heard to the end"
    assert heard(caller)[-1].strip()
    await _finish(caller)


async def test_a_broken_voice_is_finished_by_the_browser_and_then_a_yes_counts(google, monkeypatch):
    monkeypatch.setattr("app.session.speak_stream", _voice_breaks_in_the_read_back)
    caller = Caller()
    await _to_read_back(caller)
    assert any(READ_BACK in event["text"] for event in caller.seen("voice")), "the browser says it whole"
    await caller.says("yes")
    assert len(caller.session.state.transfers()) == 1
    await _finish(caller)


async def _play_the_rest(caller, seconds):
    """Says "played" for every line he says from here on, as a browser that keeps up does."""
    until = time.monotonic() + seconds
    done = len(caller.seen("turn"))
    while time.monotonic() < until and not caller.task.done():
        if len(caller.seen("turn")) > done:
            done = len(caller.seen("turn"))
            await caller.transport.inbox.put({"type": "played"})
        await asyncio.sleep(0.05)


def _without_played(transport):
    async def send_event(event):
        transport.events.append(event)

    return send_event


async def _wait_turns(caller, count, timeout=25):
    until = time.monotonic() + timeout
    while len(caller.seen("turn")) < count:
        assert time.monotonic() < until, caller.transport.events
        await asyncio.sleep(0.02)


async def _turn_played(caller, words=None):
    if words is not None:
        await caller.transport.inbox.put({"type": "text", "text": words})
    caller.turns += 1
    await _wait_turns(caller, caller.turns)
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.05)


async def _turn_cut(caller, words):
    await caller.transport.inbox.put({"type": "text", "text": words})
    caller.turns += 1
    await _wait_turns(caller, caller.turns)
    await caller.transport.inbox.put({"type": "barge_in"})
    await asyncio.sleep(0.1)


# 5. The browser leaves in the middle of a step.

STEPS = {
    "verify_caller": [ID],
    "get_quote": [ID, "Send 250 dollars to Panama"],
    "prepare_transfer": [ID, SEND],
    "confirm_transfer": [ID, SEND, "yes"],
    "get_payment_status": [ID, "Where is my payment PAY-24018?"],
    "hand_off_to_human": ["I want to talk to a human"],
}


@pytest.fixture
def slow_step(monkeypatch):
    """Holds one tool for a while, inside the money rules, and says when it has started."""
    from app import calls

    real = calls.run_tool
    started = threading.Event()
    state = {"name": None, "seconds": 0.8}

    def run_tool(policy, name, args):
        if name == state["name"]:
            started.set()
            time.sleep(state["seconds"])
        return real(policy, name, args)

    monkeypatch.setattr(calls, "run_tool", run_tool)
    return state, started


@pytest.mark.parametrize("step", list(STEPS))
async def test_hanging_up_in_the_middle_of_a_step(google, slow_step, step):
    state, started = slow_step
    caller = Caller()
    await caller.turn()
    *before, last = STEPS[step]
    for words in before:
        await caller.says(words)
    state["name"] = step
    await caller.transport.inbox.put({"type": "text", "text": last})
    assert await asyncio.to_thread(started.wait, 20), f"{step} never started"
    await caller.transport.inbox.put({"type": "hangup"})
    await asyncio.wait_for(caller.task, timeout=20)
    assert caller.seen("ended"), "the call ends"
    assert len(caller.session.state.transfers()) <= 1
    assert not no_leaks(caller.transport), no_leaks(caller.transport)


async def test_hanging_up_during_confirm_never_sends_twice_on_a_second_call(google, slow_step):
    state, started = slow_step
    caller = Caller()
    await _to_read_back(caller)
    state["name"] = "confirm_transfer"
    await caller.transport.inbox.put({"type": "text", "text": "yes"})
    assert await asyncio.to_thread(started.wait, 20)
    await caller.transport.inbox.put({"type": "hangup"})
    await asyncio.wait_for(caller.task, timeout=20)
    first = caller.session.state.transfers()
    assert len(first) <= 1
    again = Caller()
    await again.turn()
    await again.says(ID)
    await again.says("yes")
    assert not again.session.state.transfers(), "a yes in a new call has nothing read back to confirm"
    await _finish(again)


# 6. The call's time runs out at awkward moments.

class Timed(Caller):
    def __init__(self, seconds, live=True, played=True):
        self.transport = MemoryTransport()
        if not played:
            self.transport.send_event = _without_played(self.transport)
        self.session = CallSession(self.transport, call_seconds=seconds)
        self.started = time.monotonic()
        self.task = asyncio.create_task(self.session.run(live=live))
        self.turns = 0
        self.seconds = seconds

    async def until(self, before_end):
        """Waits until `before_end` seconds are left in the call."""
        await asyncio.sleep(max(0.0, self.started + self.seconds - before_end - time.monotonic()))

    async def ended(self, timeout=30):
        await asyncio.wait_for(self.task, timeout=timeout)


async def test_time_runs_out_while_the_answer_is_being_made(google, slow_step):
    state, started = slow_step
    caller = Timed(8)
    await caller.turn()
    await caller.says(ID)
    state.update(name="get_quote", seconds=2.5)
    await caller.until(1.5)
    await caller.transport.inbox.put({"type": "text", "text": "Send 250 dollars to Panama"})
    await caller.ended()
    assert OUT_OF_TIME in heard(caller), heard(caller)
    assert not caller.session.state.transfers()
    assert not no_leaks(caller.transport), no_leaks(caller.transport)


async def test_time_runs_out_while_he_speaks(google):
    """The time is up a second into the read-back; the browser says "played" when it has finished, four seconds in."""
    caller = Timed(6, played=False)
    await _turn_played(caller)
    await _turn_played(caller, ID)
    await caller.until(2.0)
    started = time.monotonic()
    await caller.transport.inbox.put({"type": "text", "text": SEND})
    caller.turns += 1
    await _wait_turns(caller, caller.turns)
    await asyncio.sleep(4)
    await caller.transport.inbox.put({"type": "played"})
    await _play_the_rest(caller, seconds=15)
    await caller.ended(timeout=40)
    assert time.monotonic() - started < 12, "the call ends soon after the read-back, not after every wait has run out"
    assert OUT_OF_TIME in heard(caller), heard(caller)
    assert not caller.session.state.transfers()
    assert not no_leaks(caller.transport), no_leaks(caller.transport)


async def test_time_runs_out_right_after_a_yes(google, slow_step):
    """If the money moves as the time runs out, the caller must not be told that nothing was sent."""
    state, started = slow_step
    caller = Timed(10)
    await _to_read_back(caller)
    state.update(name="confirm_transfer", seconds=2.0)
    await caller.until(1.0)
    await caller.transport.inbox.put({"type": "text", "text": "yes"})
    await caller.ended()
    said = " ".join(heard(caller))
    moved = caller.session.state.transfers()
    assert len(moved) <= 1
    told = re.search(r"\bThe transfer (?:is|was) sent\b", said)
    assert bool(told) == bool(moved), f"{len(moved)} sent, and he said: {said[-300:]!r}"
    assert not no_leaks(caller.transport), no_leaks(caller.transport)


# 7. Two calls at once from one address, with different customers.

async def test_two_calls_from_one_address_keep_apart(google):
    first, second = Caller.__new__(Caller), Caller.__new__(Caller)
    for caller in (first, second):
        caller.transport, caller.turns = MemoryTransport(), 0
        caller.session = CallSession(caller.transport, call_seconds=60, address="203.0.113.7")
        caller.task = asyncio.create_task(caller.session.run(live=True))
    await asyncio.gather(first.turn(), second.turn())
    await asyncio.gather(first.says(ID), second.says("My customer id is CUST-1004 and the last four is 1188."))
    await first.says(SEND)
    assert READ_BACK in heard(first)[-1]

    await second.says("yes")
    assert not second.session.state.transfers(), "Riley's yes can't send Alex's read-back"
    await second.says("Where is my payment PAY-24018?")
    assert "in transit" not in heard(second)[-1], "Alex's payment isn't Riley's to see"
    await second.says("Send 100 dollars to India for Priya Shah.")
    riley = " ".join(heard(second))
    assert "Maria" not in riley and "Alex" not in riley and "$250" not in riley, riley

    await first.says("yes")
    assert len(first.session.state.transfers()) == 1
    alex = " ".join(heard(first))
    assert "Riley" not in alex and "Priya" not in alex, alex
    assert not second.session.state.transfers()
    await asyncio.gather(_finish(first), _finish(second))


def test_the_leak_check_catches_what_it_should():
    transport = MemoryTransport()
    transport.events = [
        {"type": "agent", "text": "Error code: 429 - quota"},
        {"type": "stopped", "text": "fine", "why": "Traceback (most recent call last)"},
        {"type": "tool", "name": "get_quote", "reason": "Hermes said no"},
        {"type": "you", "text": "my json error"},
    ]
    found = no_leaks(transport)
    assert len(found) == 3, found
