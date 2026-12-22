"""Sounds with no words in them. A live call on 2026-12-20 went round in "I didn't catch that", and a typed yes was refused."""

import asyncio

import pytest

from app.config import MISHEARD
from tests.test_backup import Caller, google  # noqa: F401

ID = "My customer id is CUST-1001 and the last four is 4412."
SEND = "Send 50 USDT to Maria."
SOUND = ({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end"})


async def _noise(caller, times=1):
    for _ in range(times):
        for message in SOUND:
            await caller.transport.inbox.put(message)
    await asyncio.sleep(1.0)


def _misheard(caller):
    return sum(MISHEARD in event["text"] for event in caller.seen("agent"))


@pytest.fixture
def hears(monkeypatch):
    """What the next sound turns out to be, and how long it takes to find out."""
    found = {"text": "", "seconds": 0.0}

    def transcribe(pcm, live=False):
        import time

        time.sleep(found["seconds"])
        return found["text"]

    monkeypatch.setattr("app.session.transcribe", transcribe)
    return found


async def test_he_asks_once_and_then_waits_for_words(google, hears):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.turn(*SOUND)
    await _noise(caller, 4)
    assert _misheard(caller) == 1
    await caller.says(ID)
    await caller.turn(*SOUND)
    assert _misheard(caller) == 2, "the caller spoke since, so he may ask again"
    await caller.hang_up()


async def test_noise_after_the_read_back_doesnt_spoil_a_yes(google, hears):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await caller.says(SEND)
    await _noise(caller, 3)
    assert not _misheard(caller)
    hears["seconds"] = 1.0
    for message in SOUND:  # Still being written down when the yes comes.
        await caller.transport.inbox.put(message)
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1, caller.seen("agent")
    await caller.hang_up()


async def test_words_still_stop_a_yes(google, hears):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await caller.says(SEND)
    hears.update(text="No, wait, don't send it.", seconds=1.0)
    for message in SOUND:
        await caller.transport.inbox.put(message)
    await caller.says("Yes, send it.")
    await asyncio.sleep(1.5)
    assert not caller.session.state.transfers()
    await caller.hang_up()


@pytest.mark.parametrize("text, sent", [("", 1), ("No, wait, don't send it.", 0)])
async def test_a_sound_that_starts_as_he_acts_on_the_yes(google, hears, monkeypatch, text, sent):  # noqa: F811
    """The second live call: the burst came after the yes was heard, and just before the money moved."""
    from app import calls

    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await caller.says(SEND)
    hears.update(text=text, seconds=0.8)
    loop, real, done = asyncio.get_running_loop(), calls.get_call, []

    def get_call(session_id):
        state = real(session_id)
        if state and state.policy.readback_played and state.caller_turns[-1].startswith("Yes") and not done:
            done.append(True)
            for message in SOUND:
                asyncio.run_coroutine_threadsafe(caller.transport.inbox.put(message), loop).result(2)
            import time

            time.sleep(0.3)
        return state

    monkeypatch.setattr(calls, "get_call", get_call)
    await caller.says("Yes, send it.")
    await asyncio.sleep(2)
    assert done and len(caller.session.state.transfers()) == sent, caller.seen("agent")
    await caller.hang_up()
