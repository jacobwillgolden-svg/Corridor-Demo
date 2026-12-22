"""Somebody speaks while he does. The page holds his voice at once, and what was said decides who has the floor.

Until 20 December 2026 a sound over him cut the line off and he said it again, whole. On a phone, where his own voice
did that all the time, the page didn't listen while he spoke and had a "Tap to cut in" button.
"""

import asyncio

import pytest

from app.session import _the_callers
from tests.test_backup import Caller, google  # noqa: F401
from tests.test_noise import ID, SEND, _misheard, hears  # noqa: F401

LINE = "To Maria, the fee is $0.25. It can't be called back. Shall I send it?"


def _over(left):
    return ({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end", "left": left})


async def _speaking(caller, words):
    """He has been asked something, and his answer is still being played."""
    heard = caller.transport.send_event

    async def unheard(event):
        caller.transport.events.append(event)

    caller.transport.send_event = unheard
    await caller.transport.inbox.put({"type": "text", "text": words})
    caller.turns += 1
    while len(caller.seen("turn")) < caller.turns:
        await asyncio.sleep(0.02)
    caller.transport.send_event = heard


async def _said_over(caller, hears, words, left):  # noqa: F811
    hears["text"] = words
    lines = len(caller.seen("agent"))
    for message in _over(left):
        await caller.transport.inbox.put(message)
    for _ in range(400):
        await asyncio.sleep(0.02)
        if caller.seen("carry_on") or len(caller.seen("agent")) > lines:
            break
    await asyncio.sleep(0.2)
    return [event["text"] for event in caller.seen("agent")[lines:]]


async def _at_the_read_back():
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await _speaking(caller, SEND)
    assert caller.seen("agent")[-1]["text"].endswith("Shall I send it?")
    return caller


@pytest.mark.parametrize("words", ["", "...", "Send 50 USDT to Maria Gonzalez's saved", "Mhm.", "Okay, got it.", "Yes.", "Yeah, send it."])
async def test_he_goes_on_where_he_stopped(google, hears, words):  # noqa: F811
    caller = await _at_the_read_back()
    flushed = len(caller.seen("flush"))
    assert await _said_over(caller, hears, words, 6.0) == []
    assert len(caller.seen("carry_on")) == 1 and len(caller.seen("flush")) == flushed and not _misheard(caller)
    assert caller.seen("carry_on")[0]["yes"] == ""
    assert caller.seen("state")[-1]["state"] == "speaking"
    assert not caller.session.state.transfers()
    await caller.transport.inbox.put({"type": "played"})  # All of it, in the end.
    await asyncio.sleep(0.1)
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1, caller.seen("agent")
    await caller.hang_up()


async def test_a_yes_over_his_last_words_is_kept_till_he_has_finished(google, hears):  # noqa: F811
    caller = await _at_the_read_back()
    assert await _said_over(caller, hears, "Yes, send it.", 0.6) == []
    assert caller.seen("carry_on")[0]["yes"] == "Yes, send it." and not caller.session.state.transfers()
    await caller.transport.inbox.put({"type": "played"})
    await caller.says(caller.seen("carry_on")[0]["yes"])  # As the page does.
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("words", ["Send it.", "I send it?", "Shall I send it?", "it"])
async def test_his_own_shall_i_send_it_is_never_the_callers_yes(google, hears, words):  # noqa: F811
    caller = await _at_the_read_back()
    assert await _said_over(caller, hears, words, 0.2) == []
    assert caller.seen("carry_on")[0]["yes"] == ""
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.1)
    assert not caller.session.state.transfers()
    await caller.hang_up()


@pytest.mark.parametrize("words, sent", [("it. Yes, send it.", 1), ("Send it? Yes.", 1), ("Send it.", 0), ("it", 0)])
async def test_a_yes_right_after_his_last_word(google, hears, words, sent):  # noqa: F811
    """He has finished, and the end of his "Shall I send it?" is in the recording."""
    caller = await _at_the_read_back()
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.1)
    await _said_over(caller, hears, words, 0)
    assert len(caller.session.state.transfers()) == sent, caller.seen("agent")
    assert caller.seen("state")[-1]["state"] == "listening" or sent
    await caller.hang_up()


async def test_a_yes_after_his_own_words_is_the_callers(google, hears):  # noqa: F811
    caller = await _at_the_read_back()
    await _said_over(caller, hears, "Send it? Yes, please.", 0.2)
    assert caller.seen("carry_on")[0]["yes"] == "Yes, please."
    await caller.hang_up()


@pytest.mark.parametrize("words", ["No, wait.", "Yes, but make it 60.", "Stop.", "How much is the fee?"])
async def test_real_words_get_the_floor_and_the_read_back_doesnt_count(google, hears, words):  # noqa: F811
    caller = await _at_the_read_back()
    flushed = len(caller.seen("flush"))
    assert await _said_over(caller, hears, words, 6.0), "he answers"
    assert not caller.seen("carry_on") and len(caller.seen("flush")) > flushed
    assert caller.seen("you")[-1]["text"] == words
    assert not caller.session.state.transfers()
    await caller.hang_up()


@pytest.mark.parametrize("words", ["No.", "Wait.", "Stop."])
async def test_a_no_stops_him_even_if_he_has_just_said_the_word(google, hears, words):  # noqa: F811
    caller = await _at_the_read_back()
    caller.session.line += " There's no way back, so wait or stop."
    assert await _said_over(caller, hears, words, 0.2)
    assert not caller.seen("carry_on") and not caller.session.state.transfers()
    await caller.hang_up()


async def test_he_goes_on_when_the_words_cant_be_written_down(google, hears, monkeypatch):  # noqa: F811
    caller = await _at_the_read_back()

    def broken(pcm, live=False):
        raise RuntimeError("no words")

    monkeypatch.setattr("app.session.transcribe", broken)
    assert await _said_over(caller, hears, "", 6.0) == []
    assert len(caller.seen("carry_on")) == 1 and not caller.session.state.transfers()
    await caller.hang_up()


async def test_an_answer_that_comes_early_is_still_an_answer(google, hears):  # noqa: F811
    """"Who is it f..." "Maria Gonzalez." Nothing is read back, so a yes counts at once too."""
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await _speaking(caller, "Send 50 USDT.")
    assert await _said_over(caller, hears, "Maria Gonzalez", 0.4)
    assert caller.session.state.policy.prepared.recipient_name == "Maria Gonzalez"
    await caller.hang_up()


@pytest.mark.parametrize("left", [True, None, "6", [6]])
async def test_odd_seconds_are_an_ordinary_end_of_speech(google, hears, left):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    hears["text"] = SEND
    for message in _over(left):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(1.5)
    assert caller.seen("you")[-1]["text"] == SEND and not caller.seen("carry_on")
    await caller.hang_up()


def test_only_the_end_of_his_line_is_taken_off_when_he_has_finished():
    line = "We send to Panama, Colombia, Nigeria and India."
    assert _the_callers("and India. Panama.", line, 0) == "Panama."
    assert _the_callers("India.", line, 0) == "India."  # His last word, or the caller's answer.
    assert _the_callers("Panama.", line, 0) == "Panama."
    assert _the_callers("and India. Panama.", line, 6.0) == "and India. Panama."


@pytest.mark.parametrize("heard, callers", [
    ("the fee is 25 cents", ""),
    ("The fee is $0.25. It can't be called back.", ""),
    ("the fee is wait make it 300", "wait make it 300"),
    ("the fee is 25 cents and who pays it", "the fee is 25 cents and who pays it"),  # Too long to be the half second before he stops.
    ("Maria", "Maria"),  # One or two of his words may be the caller's own.
    ("the fee", "the fee"),
    ("No, the fee is too high.", "No, the fee is too high."),
    ("send 300 to Maria", "send 300 to Maria"),
    ("", ""),
])
def test_his_own_words_arent_the_callers(heard, callers):
    assert _the_callers(heard, LINE, 6.0) == callers
