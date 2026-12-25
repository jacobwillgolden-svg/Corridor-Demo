"""Music around the caller. The page says so (`noisy`), and then he rather asks again than guesses.

A "yeah" from a song is a clear yes to the money rules, and speech to text can write down a number that nobody said.
"""

import asyncio

import pytest

from app import loud
from app.config import MISHEARD
from tests.test_backup import Caller, google  # noqa: F401
from tests.test_endings import _model
from tests.test_noise import ID, SEND, hears  # noqa: F401
from tests.test_over_him import _at_the_read_back, _speaking

LOUD_SOUND = ({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end", "noisy": True})


@pytest.fixture
def ear(monkeypatch):
    """What each try at the next sound makes of it: the first one, and the second he asks for when there's a number in it."""
    tries: list[str] = []
    monkeypatch.setattr("app.session.transcribe", lambda pcm, live=False: tries.pop(0) if tries else "")
    return tries


async def _in_the_noise(caller, ear, *tries, quiet=False):
    ear[:] = tries
    lines = len(caller.seen("agent"))
    for message in LOUD_SOUND:
        await caller.transport.inbox.put(message)
    for _ in range(150 if not quiet else 50):
        await asyncio.sleep(0.02)
        if len(caller.seen("agent")) > lines:
            break
    await asyncio.sleep(0.1)
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.1)
    caller.turns = len(caller.seen("turn"))
    return " ".join(event["text"] for event in caller.seen("agent")[lines:])


async def _waiting_for_a_yes():
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await caller.says(SEND)
    assert caller.seen("agent")[-1]["text"].endswith("Shall I send it?")
    return caller


@pytest.mark.parametrize("sung", ["Yeah.", "Yeah, yeah, yeah.", "Oh yeah.", "Do it.", "Sure.", "I do.", "Let's go.", "Of course.", "Absolutely."])
async def test_a_songs_yeah_sends_no_money(google, ear, sung):  # noqa: F811
    caller = await _waiting_for_a_yes()
    assert await _in_the_noise(caller, ear, sung) == loud.WHOLE_YES
    assert not caller.session.state.transfers() and caller.seen("lost")
    await _in_the_noise(caller, ear, "Yes, send it.", "Yeah, send it.")  # He said how, and that counts at once.
    assert len(caller.session.state.transfers()) == 1, caller.seen("agent")
    await caller.hang_up()


@pytest.mark.parametrize("second", ["Yes. No, wait.", "Guess who's sending it.", "", None])
async def test_a_whole_yes_has_to_be_heard_alike_twice(google, monkeypatch, second):  # noqa: F811
    """At the edge of what can be made out, a free recogniser wrote "Yes, send it." for "Yes, no, wait."."""
    tries = ["Yes, send it.", second]

    def transcribe(pcm, live=False):
        if (said := tries.pop(0)) is None:
            raise RuntimeError("busy")
        return said

    monkeypatch.setattr("app.session.transcribe", transcribe)
    caller = await _waiting_for_a_yes()
    await caller.turn(*LOUD_SOUND)
    assert caller.seen("agent")[-1]["text"] == loud.WHOLE_YES and not caller.session.state.transfers()
    await caller.says("Yes")  # A tap on the button.
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("words, asks", [("Yeah.", False), ("Yes, send it.", True)])
async def test_nor_does_one_sung_over_his_last_words(google, hears, words, asks):  # noqa: F811
    """Without noise it would be kept, and count once he has finished."""
    caller = await _at_the_read_back()
    hears["text"] = words
    for message in ({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end", "left": 0.6, "noisy": True}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(1)
    assert caller.seen("carry_on")[0]["yes"] == ""
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.4)
    assert (caller.seen("agent")[-1]["text"] == loud.WAS_THAT_A_YES) is asks and not caller.session.state.transfers()
    await caller.hang_up()


async def test_a_yes_that_sends_nothing_counts_in_a_loud_room_too(google, hears):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await _speaking(caller, "How long does it take to Panama?")
    hears["text"] = "Yes."
    for message in ({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end", "left": 0.6, "noisy": True}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.5)
    assert caller.seen("carry_on")[-1]["yes"] == "Yes."
    await caller.hang_up()


async def test_without_noise_a_plain_yes_is_enough(google, hears):  # noqa: F811
    caller = await _waiting_for_a_yes()
    hears["text"] = "Yes."
    await caller.turn({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end"})
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


async def test_a_number_counts_only_if_it_is_heard_alike_twice(google, ear):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    assert await _in_the_noise(caller, ear, "Send 15 USDT to Maria.", "Send 50 USDT to Maria.") == loud.WHICH_NUMBER
    assert await _in_the_noise(caller, ear, "Seven hundred dollars", "", quiet=True) == loud.TYPE_IT, "nobody said that one"
    assert not caller.seen("you")[1:] and not caller.session.state.policy.current_quote
    said = await _in_the_noise(caller, ear, "Send fifty USDT to Maria.", "Send 50 USDT to Maria.")
    assert "send 50 USDT" in said and "Maria Gonzalez" in said and said.endswith("Shall I send it?")
    await caller.hang_up()


async def test_when_the_second_try_breaks_the_first_one_counts(google, monkeypatch):  # noqa: F811
    """Otherwise nobody could say a number any more. He reads every amount back."""
    tries = ["Send 50 USDT to Maria."]

    def transcribe(pcm, live=False):
        if not tries:
            raise RuntimeError("busy")
        return tries.pop()

    monkeypatch.setattr("app.session.transcribe", transcribe)
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await caller.turn(*LOUD_SOUND)
    assert "send 50 USDT" in caller.seen("agent")[-1]["text"]
    await caller.hang_up()


async def test_he_says_once_that_it_is_loud_then_offers_typing_and_then_leaves_it_to_the_page(google, ear):  # noqa: F811
    """He went round in "I didn't catch that". Half the time there are no words, and half the time words that mean nothing here."""
    sung = ["I never thought I'd see the day.", "This is not where I belong.", "So I wait.", ""]
    _model(dict.fromkeys(sung, MISHEARD))
    caller = Caller()
    await caller.turn()
    said = [await _in_the_noise(caller, ear, words, quiet=True) for words in sung]
    assert [line for line in said if line in loud.LINES] == said[:2] == [loud.COME_CLOSER, loud.TYPE_IT] and not said[2] and not said[3]
    assert len(caller.seen("lost")) >= 3 and MISHEARD not in str(caller.seen("agent"))
    assert caller.seen("state")[-1]["state"] == "listening"
    await caller.says(ID)  # Typing always works, and gets its answer.
    assert caller.session.state.policy.verified
    assert await _in_the_noise(caller, ear, "") == loud.COME_CLOSER, "he understood something since, so he may say so again"
    await caller.hang_up()


@pytest.mark.parametrize("one, other, same", [
    ("Send 250 dollars.", "send two hundred and fifty dollars", True),
    ("My ID is CUST-1001, and the last four is 4412.", "C U S T one zero zero one, last four, four four one two", True),
    ("Send 15 dollars.", "Send 50 dollars.", False),
    ("Send 250 dollars.", "", False),
    ("Four four one two.", "4412", True),
    ("Four four one two.", "4 4 1 5", False),
])
def test_the_same_numbers_may_be_written_differently(one, other, same):
    assert loud.same_numbers(one, other) is same


@pytest.mark.parametrize("text, whole", [("Yes, send it.", True), ("Yeah, go ahead.", True), ("Swap it.", True), ("Yeah.", False), ("Sure, do it.", False), ("Go ahead.", False)])
def test_a_whole_yes_says_what_to_do(text, whole):
    assert loud.whole_yes(text) is whole
