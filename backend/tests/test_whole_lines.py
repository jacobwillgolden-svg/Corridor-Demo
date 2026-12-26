"""He finishes his lines. Until 25 December 2026 a scrap of his own voice in the microphone was written down as a word and cut him off, and a
voice that broke off in the middle of a line stayed like that, for every later caller too."""

import asyncio
import time

import pytest

from app import gemini, heard, limits, loud, said_before, whole_voice
from app.db import EventLog
from app.session import MOST_ASIDES, CallSession, _just_said
from tests.test_backup import Caller, google  # noqa: F401
from tests.test_noise import ID, SEND, hears  # noqa: F401
from tests.test_over_him import _at_the_read_back, _speaking
from tests.test_session import MemoryTransport

SCRAP = {"type": "audio", "pcm": b"\x00\x10" * 6000}
WHOLE = whole_voice.whole  # The other tests do without.


async def _until(there, seconds: float = 6.0):
    """Waits for what has to come, however busy the machine is."""
    for _ in range(int(seconds / 0.02)):
        if there():
            return
        await asyncio.sleep(0.02)


async def _played_and_asks(caller):
    """The page has played his line, and he asks whether that was a yes."""
    lines = len(caller.seen("agent"))
    await caller.transport.inbox.put({"type": "played"})
    await _until(lambda: len(caller.seen("agent")) > lines and caller.seen("turn")[-1]["n"] == caller.session.turn_index)
    assert caller.seen("agent")[-1]["text"] == loud.BE_CERTAIN and not caller.session.state.transfers()


def a_voice(line: str, letters_a_second: float = 16.0) -> bytes:
    return b"\x10\x10" * int(24_000 * len(line) / letters_a_second)


# A short sound over him. He goes on meanwhile, and only words that mean "stop" stop him.

async def _aside(caller, hears, words, left=5.0):  # noqa: F811
    hears["text"] = words
    told, lines = len(caller.seen("carry_on")), len(caller.seen("agent"))
    for message in (SCRAP, {"type": "speech_end", "left": left, "aside": True}):
        await caller.transport.inbox.put(message)
    for _ in range(200):
        await asyncio.sleep(0.02)
        if len(caller.seen("carry_on")) > told or len(caller.seen("agent")) > lines:
            break
    await asyncio.sleep(0.05)


@pytest.mark.parametrize("words", ["Hello.", "$100.", "Wonderful.", "Fella.", "You.", "Thank you.", "Maria?", "Send.", "I'll listen.", ""])
async def test_a_syllable_of_his_own_never_cuts_him_off(google, hears, words):  # noqa: F811
    """What a free recogniser made of scraps of his voice, a third of a second long. As the caller's words they stopped him for good."""
    for waiting in (False, True):
        caller = await _at_the_read_back() if waiting else await _asked_what()
        flushed, said = len(caller.seen("flush")), len(caller.seen("you"))
        await _aside(caller, hears, words)
        assert caller.seen("carry_on") and len(caller.seen("flush")) == flushed and len(caller.seen("you")) == said
        assert caller.seen("state")[-1]["state"] == "speaking" and not caller.session.state.transfers()
        await caller.hang_up()


async def _asked_what():
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await _speaking(caller, "How long does it take to Panama?")
    return caller


@pytest.mark.parametrize("words", ["Stop.", "No.", "Wait, wait.", "Cancel.", "Don\u2019t send it."])
async def test_a_short_stop_still_stops_him(google, hears, words):  # noqa: F811
    caller = await _at_the_read_back()
    flushed = len(caller.seen("flush"))
    await _aside(caller, hears, words)
    assert len(caller.seen("flush")) > flushed and not caller.session.state.transfers()
    assert caller.seen("you")[-1]["text"] == words.replace("\u2019", "'")
    await caller.hang_up()


async def test_a_yes_over_his_last_word_still_counts_once_he_has_finished(google, hears):  # noqa: F811
    caller = await _at_the_read_back()
    hears["text"] = "Yes, send it."
    for message in (SCRAP, {"type": "speech_end", "left": 0.4}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.4)
    assert caller.seen("carry_on")[-1]["yes"] == "Yes, send it." and not caller.session.state.transfers()
    await caller.hang_up()


@pytest.mark.parametrize("words", ["Sure.", "Yes.", "Okay.", "Sure, send it."])
async def test_a_short_yes_over_his_question_may_be_himself_so_he_asks(google, hears, words):  # noqa: F811
    """A scrap of his own "Shall I send it?" is written down as "Sure.", and that would send the money."""
    caller = await _at_the_read_back()
    await _aside(caller, hears, words, left=0.9)
    assert caller.seen("carry_on")[-1]["yes"] == "" and not caller.session.state.transfers()
    await _played_and_asks(caller)
    # He goes on about it, and again something like a yes is in the microphone.
    caller.turns = len(caller.seen("turn"))  # He has asked, unbidden.
    await _speaking(caller, "How long does it take?")
    await _aside(caller, hears, words, left=0.9)
    assert caller.seen("carry_on")[-1]["yes"] == "" and not caller.session.state.transfers()
    turns = len(caller.seen("turn"))
    await caller.transport.inbox.put({"type": "played"})
    await _until(lambda: len(caller.seen("turn")) > turns)
    await _until(lambda: caller.seen("state")[-1]["state"] == "listening")
    caller.turns = len(caller.seen("turn"))  # He has asked again, unbidden.
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1, "said when it's their turn, it counts"
    await caller.hang_up()


def _speaks_on(caller):
    """From here on the page doesn't say of itself that it has played a line."""
    async def unheard(event):
        caller.transport.events.append(event)

    caller.transport.send_event = unheard


@pytest.mark.parametrize("words", ["Sure, send it.", "Sure. Send it.", "Sure.", "Send it."])
@pytest.mark.parametrize("left", [0.4, 0])
async def test_his_own_question_in_the_microphone_sends_no_money(google, hears, words, left):  # noqa: F811
    """ "Shall I send it?" from the loudspeaker, as speech to text may write it down. He asks, and his own voice doesn't answer that either."""
    caller = await _at_the_read_back()
    _speaks_on(caller)
    if not left:
        await caller.transport.inbox.put({"type": "played"})
    hears["text"] = words
    for message in (SCRAP, {"type": "speech_end", "left": left}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.4)
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.4)
    assert caller.seen("agent")[-1]["text"] == loud.BE_CERTAIN
    for echo in ("Tell me in a few words.", "What to do.", "What to do, or tap the button."):
        hears["text"] = echo
        for message in (SCRAP, {"type": "speech_end", "left": 0.3}):
            await caller.transport.inbox.put(message)
        await asyncio.sleep(0.3)
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.4)
    assert not caller.session.state.transfers() and not [event for event in caller.seen("carry_on") if event["yes"]]
    await caller.hang_up()


@pytest.mark.parametrize("left", [1.0, 0])
async def test_what_he_asks_for_then_counts_also_over_his_last_words(google, hears, left):  # noqa: F811
    """He said "Say: yes, send it. Or tap the button.", and whoever did so at once was taken for his own voice."""
    caller = await _at_the_read_back()
    _speaks_on(caller)
    await _aside(caller, hears, "Yes.", left=0.9)
    await _played_and_asks(caller)
    if not left:
        await caller.transport.inbox.put({"type": "played"})
        await asyncio.sleep(0.1)
    hears["text"] = "Yes, send it."
    for message in (SCRAP, {"type": "speech_end", "left": left}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.5)
    if left:
        assert caller.seen("carry_on")[-1]["yes"] == "Yes, send it."
        await caller.transport.inbox.put({"type": "played"})
        await caller.transport.inbox.put({"type": "text", "text": "Yes, send it."})  # The page passes it on.
    await asyncio.sleep(1.5)
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("words", ["Send it.", "Sure.", "Yes."])
async def test_he_takes_the_words_he_has_asked_for(google, hears, words):  # noqa: F811
    """Right after his last word. They were taken for his own voice, since they were somewhere in his line."""
    caller = await _at_the_read_back()
    _speaks_on(caller)
    await _aside(caller, hears, "Yes.", left=0.9)
    await _played_and_asks(caller)
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.1)
    hears["text"] = words
    for message in (SCRAP, {"type": "speech_end", "left": 0}):
        await caller.transport.inbox.put(message)
    await _until(lambda: caller.session.state.transfers())
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


def test_only_his_last_words_can_be_in_the_microphone():
    line = "I need a clear yes. Please confirm: 50 dollars to Maria Gonzalez in Panama. Shall I send it?"
    assert _just_said(line, 0) == "Panama. Shall I send it?"
    assert _just_said(line, 1.5) == "dollars to Maria Gonzalez in Panama. Shall I send it?"
    assert _just_said(line, 60) == line


async def test_if_the_page_let_go_of_a_yes_he_asks(google, hears):  # noqa: F811
    """A yes over his last words is kept until he has finished. But then the page heard more from them, and that was only a cough."""
    caller = await _at_the_read_back()
    _speaks_on(caller)
    hears["text"] = "Yes, send it."
    for message in (SCRAP, {"type": "speech_end", "left": 1.0, "k": 7}):
        await caller.transport.inbox.put(message)
    await _until(lambda: caller.seen("carry_on"))
    assert caller.seen("carry_on")[-1] == {"type": "carry_on", "nobody": False, "yes": "Yes, send it.", "k": 7}
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.1)
    hears["text"] = ""
    for message in (SCRAP, {"type": "speech_end"}):
        await caller.transport.inbox.put(message)
    await _until(lambda: caller.seen("agent")[-1]["text"] == loud.BE_CERTAIN)
    assert caller.seen("agent")[-1]["text"] == loud.BE_CERTAIN and not caller.session.state.transfers()
    await caller.hang_up()


async def test_a_short_yes_that_sends_nothing_is_an_answer_also_when_it_comes_late(google, monkeypatch):  # noqa: F811
    def slowly(pcm, live=False):
        time.sleep(0.5)
        return "Yes."

    caller = await _asked_what()
    monkeypatch.setattr("app.session.transcribe", slowly)
    for message in (SCRAP, {"type": "speech_end", "left": 0.3, "aside": True}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.2)
    await caller.transport.inbox.put({"type": "played"})
    await _until(lambda: caller.seen("you")[-1]["text"] == "Yes.")
    assert caller.seen("you")[-1]["text"] == "Yes."
    await caller.hang_up()


@pytest.mark.parametrize("words, short", [("Yes.", True), ("Yes, send it.", False)])
async def test_he_asks_also_when_the_words_come_after_he_has_finished(google, monkeypatch, words, short):  # noqa: F811
    """A yes over his last word, and speech to text took longer than the page waits. Nobody said anything, and both waited."""
    def slowly(pcm, live=False):
        time.sleep(0.5)
        return words

    monkeypatch.setattr("app.session.transcribe", slowly)
    caller = await _at_the_read_back()
    for message in (SCRAP, {"type": "speech_end", "left": 0.3, **({"aside": True} if short else {})}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.2)
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(1)
    assert caller.seen("agent")[-1]["text"] == loud.BE_CERTAIN and not caller.session.state.transfers()
    await caller.hang_up()


async def test_short_sounds_dont_use_up_the_call(google, hears):  # noqa: F811
    caller = await _asked_what()
    asked = caller.session.asked
    for _ in range(MOST_ASIDES):
        await caller.transport.inbox.put(SCRAP)
        await caller.transport.inbox.put({"type": "speech_end", "left": 3.0, "aside": True})
        await asyncio.sleep(0.02)
    await asyncio.sleep(0.3)
    assert caller.session.asked == asked and not caller.session.pcm_buf and not caller.session.enough.is_set()
    # More than that count. But a short "no" is written down for as long as the call lasts.
    await _aside(caller, hears, "Hello.")
    assert caller.session.asked == asked + 1
    flushed = len(caller.seen("flush"))
    await _aside(caller, hears, "No!")
    assert len(caller.seen("flush")) > flushed and caller.session.asked == asked + 3, "the sound, and the turn it became"
    await caller.hang_up()


async def test_a_long_one_counts_whatever_it_is_called(google, hears):  # noqa: F811
    caller = await _asked_what()
    asked = caller.session.asked
    await caller.transport.inbox.put({"type": "audio", "pcm": SCRAP["pcm"] * 6})
    await caller.transport.inbox.put({"type": "speech_end", "left": 3.0, "aside": True})
    await asyncio.sleep(0.2)
    assert caller.session.asked == asked + 1
    await caller.hang_up()


@pytest.mark.parametrize("words", ["Yeah.", "Okay, thank you.", "Yes."])
async def test_somebody_who_listens_aloud_lets_him_finish(google, hears, words):  # noqa: F811
    caller = await _asked_what()
    hears["text"] = words
    flushed = len(caller.seen("flush"))
    for message in (SCRAP, {"type": "speech_end", "left": 5.0}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.5)
    assert caller.seen("carry_on") and len(caller.seen("flush")) == flushed
    await caller.hang_up()


# His voice breaks off.

LINE = "It takes about twelve minutes. Nothing moves before you say so. Which country are you sending the money to?"


@pytest.fixture
def desk(monkeypatch, tmp_path):
    """A call in the middle, and Google's voice for its next line: `broken` is what goes wrong the first time."""
    monkeypatch.setattr(gemini, "use_fake_for", lambda live: False)
    monkeypatch.setattr(whole_voice, "whole", WHOLE)
    monkeypatch.setattr(said_before, "_ROOT", tmp_path / "said")
    monkeypatch.setattr(gemini, "_spoken", gemini.OrderedDict())
    monkeypatch.setattr(gemini, "_resting", {})
    monkeypatch.setattr(gemini, "_post", lambda *args: pytest.fail("no other request"))
    asked = []

    def stream(line, live, model):
        fault = broken.pop() if broken else ""
        asked.append(line)
        sound = a_voice(line)
        for start in range(0, len(sound), 12_000):
            if fault and start >= len(sound) // 2:
                if fault == "fails":
                    raise RuntimeError("speech request failed (500): internal")
                return
            yield sound[start : start + 12_000]

    broken: list[str] = []
    monkeypatch.setattr(gemini, "_stream_pcm", stream)
    session = CallSession(MemoryTransport(), log=EventLog(tmp_path / "c.db"))
    session.live = session.google_voice = session._may_ask = True
    session.turn_index = 1
    limits.tts.admit(gemini.TTS_MODEL, session.call_id)
    yield session, broken, asked
    session.log.close()


@pytest.mark.parametrize("fault", ["fails", "says it is finished"])
async def test_a_voice_that_breaks_off_takes_the_line_up_again(desk, fault):
    session, broken, asked = desk
    broken.append(fault)
    await session._say_line(LINE, fixed=False)
    # Half of it is heard: all of the first sentence, and some of the second.
    assert asked == [LINE, "Nothing moves before you say so. Which country are you sending the money to?"]
    assert not [event for event in session.transport.events if event["type"] in ("voice", "no_voice")]
    assert [event["text"] for event in session.transport.events if event["type"] == "agent"] == [LINE], "the words are shown once"


async def test_a_line_cut_short_is_never_kept(desk):
    """It was, for all later callers and across restarts, and each of them heard half of it."""
    session, broken, asked = desk
    broken.append("says it is finished")
    await session._say_line(LINE, fixed=False)
    session.transport.audio.clear()
    await session._say_line(LINE, fixed=False)
    assert sum(map(len, session.transport.audio)) == len(a_voice(LINE)) and asked[-1] == LINE
    said_before.keep(LINE, a_voice(LINE)[:100_000])  # One from before is made anew.
    gemini._spoken.clear()
    assert gemini._cached(LINE) is None


async def test_if_the_rest_doesnt_come_either_it_is_written(desk):
    session, broken, asked = desk
    broken += ["fails", "fails"]
    await session._say_line(LINE, fixed=False)
    written = [event["text"] for event in session.transport.events if event["type"] == "voice"]
    assert written == [asked[-1]] and LINE.endswith(written[0]), "only what wasn't heard, so nobody waits for what was"


def test_where_he_goes_on():
    sentences = ["It takes about twelve minutes.", "Nothing moves before you say so.", "Which country is it?"]
    assert whole_voice.rest_of(sentences, 0.2) == sentences
    assert whole_voice.rest_of(sentences, 1.5) == sentences
    assert whole_voice.rest_of(sentences, 3.0) == sentences[1:]
    assert whole_voice.rest_of(sentences, 60) == sentences[-1:]


async def test_a_line_that_was_made_before_goes_out_in_pieces(desk, monkeypatch):
    """In one it was 300 KB, and on a weak line the page heard nothing until all of it was there, not even its pong, and hung up."""
    session, _, _ = desk
    monkeypatch.setitem(gemini._spoken, LINE, a_voice(LINE))
    await session._say_line(LINE, fixed=False)
    sent = session.transport.audio
    assert b"".join(sent) == a_voice(LINE) and {len(piece) for piece in sent[:-1]} == {whole_voice.PIECE}


async def test_nothing_more_of_it_goes_out_once_he_is_stopped(desk, monkeypatch):
    session, broken, asked = desk
    sent = session.transport.send_audio

    async def until_stopped(pcm):
        await sent(pcm)
        if len(session.transport.audio) == 3:
            await session._barge_in()

    monkeypatch.setattr(session.transport, "send_audio", until_stopped)
    broken.append("fails")
    await session._say_line(LINE, fixed=False)
    assert len(session.transport.audio) == 3 and asked == [LINE], "and nobody asks for the rest of it"


# What the page says of each line.

def test_the_record_takes_numbers_and_set_words_only():
    given = {
        "type": "record", "line": 3, "letters": 120, "written": 40, "came": 9.44, "heard": 5.1, "waited": 0.6, "gap": 2.4, "holes": 1, "silent": 0.72, "end": "cut", "stuck": 0,
        "sound": "interrupted, running", "said": "my card number", "came2": 1,
        "stops": [{"at": 5.1, "was": "caller", "level": 0.31, "limit": 0.04, "his": 0.4, "sure": -1, "took": 0.6, "held": 0.4, "then": "cut", "words": "secret"}, {"was": "Bob"}, 7],
    }
    found = heard.line(given)
    assert "card" not in str(found) and "secret" not in str(found) and "Bob" not in str(found) and found["end"] == "cut"
    assert [stop["was"] for stop in found["stops"]] == ["caller", "?"]
    found["stops"].pop()
    assert heard.in_short(found) == (
        "heard 5.1 of 9.44 s; end: cut; 40 of 120 letters only written; 1 holes, 0.72 s; caller at 5.1 s, level 0.31 over 0.04: cut, silent for 0.4 s; "
        "sound interrupted, running; first sound after 0.6 s; longest wait for more 2.4 s"
    )
    for odd in ({}, {"line": 10**400, "stops": [{"at": -(10**400)}] * 0}, {"line": "x", "came": float("nan"), "stops": "no", "end": ["all"], "sound": {"a": 1}}, {"line": True, "stops": [[]], "end": None, "sound": "<b>"}):
        assert heard.line(odd) == {"end": "?", "stops": []}
        assert heard.in_short(heard.line(odd))


async def test_each_line_is_kept_with_the_call(google, caplog):  # noqa: F811
    caller = Caller()
    await caller.turn()
    with caplog.at_level("INFO", logger="corridor.session"):
        for number in range(1, 3 + heard.MOST_LINES):
            await caller.transport.inbox.put({"type": "record", "line": number, "came": 2, "heard": 1, "end": "cut", "stops": []})
        while caller.session.heard_lines < 2 + heard.MOST_LINES:
            await asyncio.sleep(0.02)
    kept = [event["payload"] for event in caller.session.log.events(caller.session.call_id) if event["kind"] == "heard"]
    assert len(kept) == heard.MOST_LINES and kept[0] == {"line": 1.0, "came": 2.0, "heard": 1.0, "end": "cut", "stops": []}
    assert any("line 1: heard 1.0 of 2.0 s; end: cut" in message for message in caplog.messages)
    await caller.hang_up()


# What else ended a line early.

async def test_a_late_played_isnt_about_his_next_line(google, hears):  # noqa: F811
    """The page's word that a line was over came a third of a second late, and counted for the read-back after it: a yes sent the money
    before he had read it out."""
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await _speaking(caller, "How long does it take to Panama?")
    cut = caller.seen("turn")[-1]["n"]
    await _speaking(caller, SEND)
    assert caller.seen("agent")[-1]["text"].endswith("Shall I send it?") and caller.seen("turn")[-1]["n"] != cut
    await caller.transport.inbox.put({"type": "played", "n": cut})
    await asyncio.sleep(0.1)
    assert not caller.session.policy.readback_played
    hears["text"] = "Yes."
    for message in (SCRAP, {"type": "speech_end", "left": 8.0}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.4)
    assert not caller.session.state.transfers()
    await caller.transport.inbox.put({"type": "played", "n": caller.seen("turn")[-1]["n"]})
    await asyncio.sleep(0.1)
    assert caller.session.policy.readback_played
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("words, goes_on", [("Okay.", True), ("Mhm.", True), ("Thank you.", True), ("", True), ("And make it 60 dollars.", False)])
async def test_a_word_from_before_he_began_doesnt_cut_him_off(google, hears, words, goes_on):  # noqa: F811
    """Said while he was still thinking, so the page didn't hold him, and written down once he had begun."""
    caller = await _asked_what()
    hears["text"] = words
    flushed = len(caller.seen("flush"))
    for message in (SCRAP, {"type": "speech_end"}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.6)
    assert (len(caller.seen("flush")) == flushed) is goes_on
    await caller.hang_up()


@pytest.mark.parametrize("words, kept", [("Mhm.", ""), ("Right.", "Right."), ("Yes.", "Yes."), ("Uh-huh.", "")])
async def test_his_last_two_seconds_are_heard_too(google, hears, words, kept):  # noqa: F811
    caller = await _asked_what()
    flushed = len(caller.seen("flush"))
    hears["text"] = words
    for message in (SCRAP, {"type": "speech_end", "left": 1.4}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.4)
    assert len(caller.seen("flush")) == flushed and caller.seen("carry_on")[-1]["yes"] == kept, "an answer waits until he has asked"
    await caller.hang_up()


@pytest.mark.parametrize("words", ["Hello?", "Hello, are you there?", "Can you hear me?"])
async def test_hello_into_a_silence_doesnt_end_his_line(google, hears, words):  # noqa: F811
    caller = await _at_the_read_back()
    flushed = len(caller.seen("flush"))
    hears["text"] = words
    for message in (SCRAP, {"type": "speech_end", "left": 60}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.4)
    assert caller.seen("carry_on") and len(caller.seen("flush")) == flushed
    await caller.hang_up()


@pytest.mark.parametrize("ends", [
    ["Who is calling, please?"],
    ["Please confirm: send 0.8 ether, worth $2,000, to Ada on the Base network.", "The fee is $0.85, and it can't be called back.", "Shall I send it?"],  # The fee was left out.
])
async def test_a_long_answer_still_ends_with_all_he_asks(google, monkeypatch, ends):  # noqa: F811
    caller = Caller()
    await caller.turn()
    remarks = [f"This is remark number {word}." for word in "one two three four five six seven".split()]
    monkeypatch.setattr(caller.session, "_checked", lambda text: ([*remarks, *ends], None))
    await caller.session._speak_checked(" ".join([*remarks, *ends]))
    assert caller.seen("agent")[-1]["text"] == " ".join([*remarks[: 6 - len(ends)], *ends])
    await caller.hang_up()


async def test_nor_does_it_leave_out_a_warning():
    """ "Check the zeros: you usually send Ada about $120" was cut for the answers before it, and the page said that he had said it."""
    caller = Caller(live=False)
    await caller.turn()
    await caller.says(ID)
    await caller.says("How long does it take? What's the rate? Send 2000 dollars of ether to Ada.")
    said = " ".join(event["text"] for event in caller.seen("agent"))
    assert "Check the zeros" in said and "Please confirm: send 0.8 ether" in said and said.endswith("Shall I send it?"), said
    await caller.says("Yes.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


async def test_nor_the_answer_to_what_they_asked():
    """With two warnings before the read-back there was no room for his answer, and he said nothing about it."""
    caller = Caller(live=False)
    await caller.turn()
    await caller.says(ID)
    await caller.says("Who are my contacts? And send 2000 dollars of ether to Ada in Panama")
    said = " ".join(event["text"] for event in caller.seen("agent"))
    assert "Your saved contacts are" in said and "Check the country" in said and "Check the zeros" in said and said.endswith("Shall I send it?"), said
    await caller.hang_up()


def test_two_pieces_of_sound_in_one_message():
    import base64

    part = lambda sound: {"inlineData": {"data": base64.b64encode(sound).decode()}}  # noqa: E731
    assert gemini._audio_from_generate({"candidates": [{"content": {"parts": [part(b"\1\0"), {"text": "x"}, part(b"\2\0")]}}]}) == b"\1\0\2\0"


# What is written down late belongs to the line it was said over.

async def test_a_yes_over_the_line_before_isnt_the_answer_to_the_read_back(google, monkeypatch):  # noqa: F811
    """Speech to text took longer than his next line. The page would have kept that yes until he had read it all out."""
    def slowly(pcm, live=False):
        time.sleep(1.5)
        return "Yes."

    caller = await _asked_what()
    monkeypatch.setattr("app.session.transcribe", slowly)
    _speaks_on(caller)
    for message in (SCRAP, {"type": "speech_end", "left": 1.0}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.2)
    turns = len(caller.seen("turn"))
    for message in ({"type": "played"}, {"type": "text", "text": SEND}):
        await caller.transport.inbox.put(message)
    await _until(lambda: len(caller.seen("turn")) > turns)
    assert caller.seen("agent")[-1]["text"].endswith("Shall I send it?")
    await _until(lambda: caller.seen("carry_on"))
    assert caller.seen("carry_on")[-1]["yes"] == ""
    await caller.hang_up()


async def test_a_scrap_of_sound_doesnt_say_that_he_is_thinking(google, hears):  # noqa: F811
    """He is speaking. The page took it for the caller's turn, and a yes into a hole of his line for one after it."""
    caller = await _asked_what()
    before = len(caller.seen("state"))
    await _aside(caller, hears, "Hello.")
    assert "thinking" not in [event["state"] for event in caller.seen("state")[before:]]
    await caller.hang_up()


async def test_a_yes_typed_before_he_has_read_it_out_gets_it_read_out_again(google):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    think = caller.session._run_hermes

    def slowly(text, live):
        time.sleep(1)
        return think(text, live)

    caller.session._run_hermes = slowly
    await caller.transport.inbox.put({"type": "text", "text": SEND})
    await asyncio.sleep(0.3)
    turns = len(caller.seen("turn"))
    await caller.transport.inbox.put({"type": "text", "text": "yes"})
    await _until(lambda: len(caller.seen("turn")) > turns + 1, 20)
    assert not caller.session.state.transfers() and caller.seen("agent")[-1]["text"].endswith("Shall I send it?")
    caller.session._run_hermes = think
    caller.turns = len(caller.seen("turn"))
    await caller.says("yes")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("seconds", [0, 0.5])
async def test_unless_they_say_yes_to_it_now(google, seconds):  # noqa: F811
    """One that was tapped while he read it out comes right behind his last word. The early one came first and had him read it all out again,
    the good one was too early for that, and he read it out a third time."""
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    _speaks_on(caller)
    turns = len(caller.seen("turn"))
    for words in (SEND, "yes"):
        await caller.transport.inbox.put({"type": "text", "text": words})
    await _until(lambda: len(caller.seen("turn")) > turns)
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(seconds)
    await caller.transport.inbox.put({"type": "text", "text": "Yes, send it."})
    await _until(lambda: caller.session.state.transfers(), 4)
    assert len(caller.session.state.transfers()) == 1 and str(caller.seen("agent")).count("Please confirm") == 1
    await caller.hang_up()


@pytest.mark.parametrize("more, sent", [(["Yes, send it."], 1), (["Thank you."], 1), (["Yes.", "No, wait."], 0)])
async def test_one_more_yes_takes_nothing_back(google, more, sent):  # noqa: F811
    """Two taps on the button. "The caller said more", so he refused the first one, read it all out again, and refused the second as well."""
    caller = await _at_the_read_back()
    for message in ({"type": "played"}, *({"type": "text", "text": words} for words in ("Yes, send it.", *more))):
        await caller.transport.inbox.put(message)
    await _until(lambda: caller.session.state.transfers() or "wait" in str(caller.seen("you")), 12)
    assert len(caller.session.state.transfers()) == sent and str(caller.seen("agent")).count("Please confirm") == 2 - sent
    await caller.hang_up()


async def test_a_tap_and_a_word_at_once_are_one_yes(google, hears):  # noqa: F811
    """The word, right after his last one, cut off his answer to the tap."""
    caller = await _at_the_read_back()
    hears.update(text="Yes.", seconds=0.2)
    for message in ({"type": "played"}, {"type": "text", "text": "Yes, send it."}, SCRAP, {"type": "speech_end", "left": 0}):
        await caller.transport.inbox.put(message)
    await _until(lambda: "is sent" in caller.seen("agent")[-1]["text"])
    assert len(caller.session.state.transfers()) == 1 and "is sent" in caller.seen("agent")[-1]["text"]
    await caller.hang_up()
