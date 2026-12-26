"""What comes after a yes, or after the read-back, and can't be made out. It may have been a "no", so no money goes out on what was said before."""

import asyncio
import time

import pytest

from app import loud
from app.calls import drop_call, last_word, register_call, run_payment_tool
from app.config import MISHEARD, SENT_BEFORE
from app.db import EventLog
from app.session import CallSession
from tests.test_backup import google  # noqa: F401
from tests.test_noise import hears  # noqa: F401
from tests.test_over_him import _at_the_read_back
from tests.test_session import MemoryTransport
from tests.test_whole_lines import SCRAP, _aside, _played_and_asks, _speaks_on, _until


async def _over_his_last_words(caller, hears, words, left):  # noqa: F811
    hears["text"] = words
    for message in (SCRAP, {"type": "speech_end", "left": left}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.4)


def _speech_to_text_fails(monkeypatch):
    def fails(*_):
        raise TimeoutError

    monkeypatch.setattr("app.session.transcribe", fails)


async def _a_yes_waits(caller, hears, tapped):  # noqa: F811
    """The page keeps it until he has finished. Of one that was tapped the server hears only with the next sound."""
    if not tapped:
        await _over_his_last_words(caller, hears, "Yes, send it.", 1.6)
        assert caller.seen("carry_on")[-1]["yes"] == "Yes, send it."
    return {"kept": True} if tapped else {}


@pytest.mark.parametrize("tapped", [False, True])
@pytest.mark.parametrize("words", ["Hold it!", "Hold up.", "Nevermind.", "Don\u2019t."])
async def test_a_short_no_after_a_yes_that_waits_stops_him(google, hears, words, tapped):  # noqa: F811
    """"Hold it!" was taken for a scrap of sound, and the money went out."""
    caller = await _at_the_read_back()
    kept, hears["text"] = await _a_yes_waits(caller, hears, tapped), words
    flushed = len(caller.seen("flush"))
    for message in (SCRAP, {"type": "speech_end", "left": 0.6, "aside": True, **kept}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.5)
    assert len(caller.seen("flush")) > flushed and not caller.session.state.transfers(), "the page forgets the yes with that"
    await caller.hang_up()


@pytest.mark.parametrize("tapped, noisy", [(False, False), (True, False), (True, True)])
@pytest.mark.parametrize("words", ["What?", "Three hundred.", "Maria Lopez.", "Leave it.", "Hello.", "$100."])
async def test_after_any_other_short_word_he_goes_on_and_asks_for_the_yes_again(google, hears, words, tapped, noisy):  # noqa: F811
    """It can be a syllable of his own voice or of a song, and then he mustn't begin all over again. It can be the caller too, who wants
    something else by now, and the money went out."""
    caller = await _at_the_read_back()
    _speaks_on(caller)
    kept, hears["text"] = await _a_yes_waits(caller, hears, tapped), words
    flushed = len(caller.seen("flush"))
    for message in (SCRAP, {"type": "speech_end", "left": 0.6, "aside": True, "noisy": noisy, **kept}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.5)
    assert caller.seen("carry_on")[-1]["forget"] is True and len(caller.seen("flush")) == flushed
    await _played_and_asks(caller)
    await caller.transport.inbox.put({"type": "text", "text": "Yes, send it."})
    await _until(lambda: caller.session.state.transfers())
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("words", ["Mm-hm.", ""])
async def test_somebody_who_only_listens_takes_no_tap_back(google, hears, words):  # noqa: F811
    caller = await _at_the_read_back()
    flushed, hears["text"] = len(caller.seen("flush")), words
    for message in (SCRAP, {"type": "speech_end", "left": 2.0, "aside": True, "kept": True}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.5)
    assert len(caller.seen("flush")) == flushed and not caller.seen("carry_on")[-1].get("forget")
    await caller.hang_up()


async def test_a_no_that_is_cut_in_two_when_the_sound_is_given_up(google, hears):  # noqa: F811
    """The first half of "No, wait" was here, and the page gave up the sound. Nobody heard it, and the yes before it sent the money."""
    caller = await _at_the_read_back()
    await _read_out_and_heard(caller)
    for message in ({"type": "text", "text": "Yes, send it."}, *(SCRAP,) * 3, {"type": "no_sound"}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(3)
    assert not caller.session.state.transfers()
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


@pytest.mark.parametrize("noisy", [False, True])
async def test_after_a_tap_he_asks_for_what_nobody_wrote_down(google, hears, monkeypatch, noisy):  # noqa: F811
    caller = await _at_the_read_back()
    _speech_to_text_fails(monkeypatch)
    for message in (SCRAP, {"type": "speech_end", "left": 2.0, "kept": True, "noisy": noisy}):
        await caller.transport.inbox.put(message)
    await _until(lambda: caller.seen("agent")[-1]["text"] == MISHEARD)
    assert caller.seen("flush") and caller.seen("agent")[-1]["text"] == MISHEARD
    await caller.hang_up()


@pytest.mark.parametrize("no", [({"type": "text", "text": "No, don't send it."},), (SCRAP, {"type": "speech_end"}), (SCRAP, {"type": "speech_end", "left": 0, "aside": True})])
async def test_a_no_that_he_has_no_room_for_takes_it_back_too(google, monkeypatch, no):  # noqa: F811
    """After a gap all that was said in it comes at once: a yes, seven sounds of the room, and "No, don't send it." He takes eight things at a
    time, so the last was thrown away without a word, and the money went out."""
    heard = [""] * 7 + ["No, don't send it."]

    def transcribe(*_):
        time.sleep(0.4)
        return heard.pop(0)

    monkeypatch.setattr("app.session.transcribe", transcribe)
    caller = await _at_the_read_back()
    await _read_out_and_heard(caller)
    for message in ({"type": "text", "text": "Yes, send it."}, *((SCRAP, {"type": "speech_end"}) * 7), *no):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(4)
    assert not caller.session.state.transfers()
    await caller.hang_up()


async def test_a_no_right_behind_a_yes_when_the_line_had_stood_still(google):  # noqa: F811
    """The connection didn't break. Nothing came through for a while, and then what was said in it, the yes first."""
    caller = await _at_the_read_back()
    await _read_out_and_heard(caller)
    await asyncio.sleep(3.3)
    await caller.transport.inbox.put({"type": "text", "text": "Yes, send it."})
    await asyncio.sleep(0.7)
    await caller.transport.inbox.put({"type": "text", "text": "No, wait."})
    await asyncio.sleep(3)
    assert not caller.session.state.transfers()
    await caller.hang_up()


async def test_a_yes_alone_after_that_counts_a_moment_later(google):  # noqa: F811
    caller = await _at_the_read_back()
    await _read_out_and_heard(caller)
    await asyncio.sleep(3.3)
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("noisy", [False, True])
async def test_what_was_said_before_the_sound_was_given_up_is_written_down(google, monkeypatch, noisy):  # noqa: F811
    """The line had just been found too weak for sound. His stand-in for a call without ears heard "Hello." in "Yes, send it."."""
    for ear in ("transcribe", "transcribe_again"):
        monkeypatch.setattr(f"app.session.{ear}", lambda pcm, live: "Yes, send it." if live else "Hello.")
    caller = await _at_the_read_back()
    await _read_out_and_heard(caller)

    async def words(**_):
        await asyncio.sleep(0.3)  # Somebody else listens first, and has nothing.

    monkeypatch.setattr(caller.session.ears, "words", words)
    for message in (SCRAP, {"type": "speech_end", "noisy": noisy}, {"type": "no_sound"}):
        await caller.transport.inbox.put(message)
    await _until(lambda: caller.session.state.transfers())
    assert caller.seen("you")[-1]["text"] == "Yes, send it."
    await caller.hang_up()


@pytest.mark.parametrize("answer", ["Sure.", "Yes.", "Yes, of course."])
async def test_a_yes_to_say_it_once_more_sends_nothing(google, hears, monkeypatch, answer):  # noqa: F811
    """He had read it out, and what they said to it was lost. "I didn't catch that. Say it once more?" "Sure." """
    caller = await _at_the_read_back()
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.1)
    with monkeypatch.context() as lost:
        _speech_to_text_fails(lost)
        turns = len(caller.seen("turn"))
        for message in (SCRAP, {"type": "speech_end"}):
            await caller.transport.inbox.put(message)
        await _until(lambda: caller.seen("agent")[-1]["text"] == MISHEARD and len(caller.seen("turn")) > turns)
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


@pytest.mark.parametrize("left", [4.0, 2.5, 1.0])
async def test_a_yes_over_his_question_whether_that_was_one_counts(google, hears, left):  # noqa: F811
    """He had read it all out, and asks "Tell me in a few words what to do". Who did so at once, over the first half of that, wasn't heard."""
    caller = await _at_the_read_back()
    _speaks_on(caller)
    await _aside(caller, hears, "Yes.", left=0.9)
    await _played_and_asks(caller)
    await _over_his_last_words(caller, hears, "Yes, send it.", left)
    assert caller.seen("carry_on")[-1]["yes"] == "Yes, send it."
    await caller.hang_up()


@pytest.mark.parametrize("words", ["That's right.", "Yes, that's right.", "Of course.", "Absolutely.", "Yes, please do.", "Yes, 50 USDT."])
async def test_any_clear_yes_over_his_last_words_is_kept(google, hears, words):  # noqa: F811
    """He was cut off by them, asked for a clear yes and began again. Only "yes" and "send it" were kept till he had finished."""
    caller = await _at_the_read_back()
    flushed = len(caller.seen("flush"))
    await _over_his_last_words(caller, hears, words, 0.8)
    assert caller.seen("carry_on") and caller.seen("carry_on")[-1]["yes"] == words and len(caller.seen("flush")) == flushed
    await caller.hang_up()


@pytest.mark.parametrize("words", ["Send it, please.", "Send it now.", "Send it, thank you."])
async def test_send_it_please_right_after_his_question(google, hears, words):  # noqa: F811
    """ "Send it" is how his own question ends, and was taken off as his. What was left, "please.", got "I need a clear yes", each time."""
    caller = await _at_the_read_back()
    _speaks_on(caller)
    await _read_out_and_heard(caller)
    await _over_his_last_words(caller, hears, words, 0)
    await _until(lambda: caller.seen("agent")[-1]["text"] == loud.BE_CERTAIN)
    assert caller.seen("agent")[-1]["text"] == loud.BE_CERTAIN and not caller.session.state.transfers()
    await _read_out_and_heard(caller)
    await _over_his_last_words(caller, hears, words, 0)
    await _until(lambda: caller.session.state.transfers())
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("words", ["Yes.", "Yeah.", "Sure.", "Send it."])
async def test_a_scrap_of_sound_over_that_question_sends_nothing(google, hears, words):  # noqa: F811
    """It may be a song's "yeah", or a syllable of his own that was written down as any word at all."""
    caller = await _at_the_read_back()
    _speaks_on(caller)
    await _aside(caller, hears, "Yes.", left=0.9)
    await _played_and_asks(caller)
    for left in (3.5, 60):
        await _aside(caller, hears, words, left=left)
        assert caller.seen("carry_on")[-1]["yes"] == ""
    await caller.hang_up()


@pytest.mark.parametrize("words", ["The network fee, that's right.", "The Tron network, that's correct.", "It can't be called back, correct."])
async def test_a_detail_said_back_is_no_yes(google, hears, words):  # noqa: F811
    """With his own words taken off the front, "that's right" was left, and that sent the money before he had asked."""
    caller = await _at_the_read_back()
    await _over_his_last_words(caller, hears, words, 1.0)
    assert not [event for event in caller.seen("carry_on") if event["yes"]] and not caller.session.state.transfers()
    await caller.hang_up()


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


@pytest.mark.parametrize("words", ["Don\u2019t send it.", "Leave it.", "Half of it.", "To my sister, please.", "To Juan Perez, please.", "Let me check first.", "Oh baby the night is young."])
async def test_but_what_is_written_down_of_it_does(google, hears, words):  # noqa: F811
    """In a loud room too: nobody can tell a line of a song from "Leave it." or "Half of it." He reads it out again, and the next tap counts."""
    caller = await _at_the_read_back()
    await _read_out_and_heard(caller)
    for _ in range(4):
        await caller.transport.inbox.put(SCRAP)
    await asyncio.sleep(1.0)
    await caller.transport.inbox.put({"type": "text", "text": "Yes, send it."})
    await asyncio.sleep(0.4)
    hears["text"] = words
    await caller.transport.inbox.put({"type": "speech_end", "noisy": True})
    await asyncio.sleep(3.5)
    assert not caller.session.state.transfers()
    await caller.hang_up()


async def test_a_tap_in_the_middle_of_a_sentence_waits_for_its_end(google, hears):  # noqa: F811
    """ "Hmm, is that the right Maria?", a tap, and "No, stop."."""
    caller = await _at_the_read_back()
    await _read_out_and_heard(caller)
    for _ in range(4):
        await caller.transport.inbox.put(SCRAP)
    await asyncio.sleep(1.2)
    await caller.transport.inbox.put({"type": "text", "text": "Yes, send it."})
    await asyncio.sleep(0.8)
    hears["text"] = "Hmm, is that the right Maria? No, stop."
    await caller.transport.inbox.put({"type": "speech_end"})
    await asyncio.sleep(3.5)
    assert not caller.session.state.transfers()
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


async def test_the_card_goes_back_with_him_to_an_earlier_quote(tmp_path):
    """ "What does it cost to Panama? And to Colombia? Panama then." He read out Panama and sent it, beside a card that said Colombia."""
    session = CallSession(MemoryTransport(), log=EventLog(tmp_path / "c.db"))
    call = session.state

    def use(name, **args):
        return run_payment_tool(call.agent_id, name, args)

    try:
        call.record_caller("customer 1001 phone 4412")
        use("verify_caller", customer_id="1001", phone_last4="4412")
        call.record_caller("What does it cost to send 250 dollars to Panama? And to Colombia? Panama then, to Maria Gonzalez.")
        panama = use("get_quote", destination="Panama", amount_usd=250)["quote_id"]
        use("get_quote", destination="Colombia", amount_usd=250)
        assert use("prepare_transfer", quote_id=panama, recipient_name="Maria Gonzalez")["allowed"]
        await session._emit_tools()
        steps = [(event["name"], event["result"].get("destination_name")) for event in session.transport.events if event["type"] == "tool"]
        assert steps == [("verify_caller", None), ("get_quote", "Panama"), ("get_quote", "Colombia"), ("get_quote", "Panama"), ("prepare_transfer", None)]
    finally:
        drop_call(call)
