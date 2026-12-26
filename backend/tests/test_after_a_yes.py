"""What comes after a yes, or after the read-back, and can't be made out. It may have been a "no", so no money goes out on what was said before."""

import asyncio

import pytest

from app import loud
from app.calls import drop_call, last_word, register_call, run_payment_tool
from app.config import MISHEARD, SENT_BEFORE
from tests.test_backup import google  # noqa: F401
from tests.test_noise import hears  # noqa: F401
from tests.test_over_him import _at_the_read_back
from tests.test_whole_lines import SCRAP, _aside, _until


async def _over_his_last_words(caller, hears, words, left):  # noqa: F811
    hears["text"] = words
    for message in (SCRAP, {"type": "speech_end", "left": left}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.4)


def _speech_to_text_fails(monkeypatch):
    def fails(*_):
        raise TimeoutError

    monkeypatch.setattr("app.session.transcribe", fails)


@pytest.mark.parametrize("words", ["Hold it!", "Hold up.", "What?", "Hello?", "Three hundred.", "Maria Lopez."])
async def test_a_short_word_after_a_yes_that_waits_stops_him(google, hears, words):  # noqa: F811
    """The page keeps "Yes, send it." until he has finished. "Hold it!" was then taken for a scrap of sound, and the money went out."""
    caller = await _at_the_read_back()
    await _over_his_last_words(caller, hears, "Yes, send it.", 1.6)
    assert caller.seen("carry_on")[-1]["yes"] == "Yes, send it."
    flushed = len(caller.seen("flush"))
    await _aside(caller, hears, words, left=0.6)
    assert len(caller.seen("flush")) > flushed and not caller.session.state.transfers(), "the page forgets the yes with that"
    await caller.hang_up()


async def test_and_so_do_words_that_nobody_wrote_down(google, hears, monkeypatch):  # noqa: F811
    caller = await _at_the_read_back()
    await _over_his_last_words(caller, hears, "Yes, send it.", 1.6)
    flushed = len(caller.seen("flush"))
    _speech_to_text_fails(monkeypatch)
    await _over_his_last_words(caller, hears, "", 0.8)
    await _until(lambda: caller.seen("agent")[-1]["text"] == MISHEARD)
    assert len(caller.seen("flush")) > flushed and caller.seen("agent")[-1]["text"] == MISHEARD
    await caller.hang_up()


@pytest.mark.parametrize("answer", ["Sure.", "Yes.", "Yes, of course."])
async def test_a_yes_to_say_it_once_more_sends_nothing(google, hears, monkeypatch, answer):  # noqa: F811
    """He had read it out, and what they said to it was lost. "I didn't catch that. Say it once more?" "Sure." """
    caller = await _at_the_read_back()
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.1)
    with monkeypatch.context() as lost:
        _speech_to_text_fails(lost)
        for message in (SCRAP, {"type": "speech_end"}):
            await caller.transport.inbox.put(message)
        await _until(lambda: caller.seen("agent")[-1]["text"] == MISHEARD)
    caller.turns = len(caller.seen("turn"))
    await caller.says(answer)
    assert not caller.session.state.transfers() and caller.seen("agent")[-1]["text"].endswith("Shall I send it?"), "he reads it out again"
    await caller.says("Yes.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("words, whole", [("Yes, sell it.", True), ("Yes, buy it.", True), ("Yes, swap it.", True), ("Yes.", False)])
def test_what_says_in_a_loud_room_what_to_do(words, whole):
    """At a sale only "swap it" counted, a word that nobody had used."""
    assert bool(loud.whole_yes(words)) is whole


async def _read_out_and_heard(caller):
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.1)


async def test_a_song_that_was_there_before_doesnt_take_a_tapped_yes_back(google, hears):  # noqa: F811
    """He tells people in a loud room to tap the button. As long as the music kept the microphone open, it was refused each time."""
    caller = await _at_the_read_back()
    await _read_out_and_heard(caller)
    for _ in range(4):
        await caller.transport.inbox.put(SCRAP)
    await asyncio.sleep(1.0)
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


async def test_but_what_begins_with_it_or_after_it_does(google, hears):  # noqa: F811
    caller = await _at_the_read_back()
    await _read_out_and_heard(caller)
    for _ in range(4):
        await caller.transport.inbox.put(SCRAP)
    await caller.says("Yes, send it.")
    assert not caller.session.state.transfers()
    await caller.hang_up()


async def test_a_word_cut_off_by_the_backup_mode_isnt_heard_for_ever(google, hears):  # noqa: F811
    """The page puts its microphone away then, and the end of the word never comes. No yes counted for the rest of the call."""
    caller = await _at_the_read_back()
    await _read_out_and_heard(caller)
    for _ in range(4):
        await caller.transport.inbox.put(SCRAP)
    await asyncio.sleep(0.1)
    await caller.session._go_to_backup()
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


def test_a_transfer_confirmed_once_more_isnt_called_sent():
    """ "Send her the same again", and the model confirmed the old one. "The transfer is sent", he said, and nothing new was."""
    call = register_call("once-more")

    def use(name, **args):
        return run_payment_tool(call.session_id, name, args)

    try:
        call.record_caller("customer 1001 phone 4412")
        assert use("verify_caller", customer_id="1001", phone_last4="4412")["allowed"]
        call.record_caller("Send 100 dollars to Maria Gonzalez in Panama.")
        ready = use("prepare_transfer", quote_id=use("get_quote", destination="Panama", amount_usd=100)["quote_id"], recipient_name="Maria Gonzalez")
        call.policy.record_agent_speech(ready["readback"])
        call.policy.mark_readback_played()
        said = []
        for words in ("Yes.", "Send her the same again."):
            call.record_caller(words)
            said.append(last_word("confirm_transfer", use("confirm_transfer", transfer_id=ready["transfer_id"])))
        assert said[0].startswith("The transfer is sent") and said[1] == SENT_BEFORE and len(call.transfers()) == 1
        call.guard.new_turn()
        assert not (call.guard.say(SENT_BEFORE)[1] or call.guard.end()[1])
    finally:
        drop_call(call)
