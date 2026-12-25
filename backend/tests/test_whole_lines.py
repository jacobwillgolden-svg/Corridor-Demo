"""He finishes his lines. On 25 December 2026 he didn't, in a quiet room either: a scrap of his own voice in the microphone was written down
as a word and cut him off, and a voice that broke off in the middle of a line stayed like that, for every later caller too."""

import asyncio
import math
from array import array
from pathlib import Path

import pytest

from app import gemini, heard, limits, loud, said_before, whole_voice
from app.db import EventLog
from app.session import MOST_ASIDES, CallSession
from app.transport.browser import BrowserAudioTransport
from app.transport.small_sound import SmallSound
from tests.test_backup import Caller, google  # noqa: F401
from tests.test_noise import ID, SEND, hears  # noqa: F401
from tests.test_over_him import _at_the_read_back, _speaking
from tests.test_session import MemoryTransport

SCRAP = {"type": "audio", "pcm": b"\x00\x10" * 6000}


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


@pytest.mark.parametrize("words", ["Stop.", "No.", "Wait, wait.", "Cancel."])
async def test_a_short_stop_still_stops_him(google, hears, words):  # noqa: F811
    caller = await _at_the_read_back()
    flushed = len(caller.seen("flush"))
    await _aside(caller, hears, words)
    assert len(caller.seen("flush")) > flushed and not caller.session.state.transfers()
    assert caller.seen("you")[-1]["text"] == words
    await caller.hang_up()


async def test_a_yes_over_his_last_word_still_counts_once_he_has_finished(google, hears):  # noqa: F811
    caller = await _at_the_read_back()
    await _aside(caller, hears, "Yes, send it.", left=0.4)
    assert caller.seen("carry_on")[-1]["yes"] == "Yes, send it." and not caller.session.state.transfers()
    await caller.hang_up()


@pytest.mark.parametrize("words", ["Sure.", "Yes.", "Okay."])
async def test_a_short_yes_over_his_question_may_be_himself_so_he_asks(google, hears, words):  # noqa: F811
    """A scrap of his own "Shall I send it?" is written down as "Sure.", and that would send the money."""
    caller = await _at_the_read_back()
    await _aside(caller, hears, words, left=0.9)
    assert caller.seen("carry_on")[-1]["yes"] == "" and not caller.session.state.transfers()
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.3)
    assert caller.seen("agent")[-1]["text"] == loud.WAS_THAT_A_YES and not caller.session.state.transfers()
    # He goes on about it, and again something like a yes is in the microphone.
    await _speaking(caller, "How long does it take?")
    await _aside(caller, hears, words, left=0.9)
    assert caller.seen("carry_on")[-1]["yes"] == "" and not caller.session.state.transfers()
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.3)
    caller.turns = len(caller.seen("turn"))  # He has asked again, unbidden.
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1, "said when it's their turn, it counts"
    await caller.hang_up()


async def test_short_sounds_dont_use_up_the_call(google, hears):  # noqa: F811
    caller = await _asked_what()
    asked = caller.session.asked
    for _ in range(MOST_ASIDES + 5):
        await caller.transport.inbox.put(SCRAP)
        await caller.transport.inbox.put({"type": "speech_end", "left": 3.0, "aside": True})
        await asyncio.sleep(0.03)
    await asyncio.sleep(0.3)
    assert caller.session.asked == asked and not caller.session.pcm_buf and not caller.session.enough.is_set()
    assert len(caller.seen("carry_on")) <= MOST_ASIDES
    await caller.transport.inbox.put({"type": "audio", "pcm": SCRAP["pcm"] * 6})
    await caller.transport.inbox.put({"type": "speech_end", "left": 3.0, "aside": True})
    await asyncio.sleep(0.1)
    assert caller.session.asked == asked + 1, "a long one counts, whatever it's called"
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
    assert whole_voice.rest_of(sentences, 0.2) == " ".join(sentences)
    assert whole_voice.rest_of(sentences, 1.5) == " ".join(sentences)
    assert whole_voice.rest_of(sentences, 3.0) == " ".join(sentences[1:])
    assert whole_voice.rest_of(sentences, 60) == sentences[-1]


async def test_a_long_line_goes_out_in_pieces_and_stops_when_he_is_stopped(desk, monkeypatch):
    session, _, _ = desk
    whole = a_voice(LINE)
    monkeypatch.setitem(gemini._spoken, LINE, whole)
    sent = session.transport.send_audio

    async def until_stopped(pcm):
        await sent(pcm)
        if len(session.transport.audio) == 3:
            await session._barge_in()

    await session._say_line(LINE, fixed=False)
    assert b"".join(session.transport.audio) == whole and max(map(len, session.transport.audio)) <= 12_000
    session.transport.audio.clear()
    session.turn_index, session.muted = 2, False
    monkeypatch.setattr(session.transport, "send_audio", until_stopped)
    await session._say_line(LINE, fixed=False)
    assert len(session.transport.audio) == 3, "nothing more of it after the flush"


# His voice, four times smaller.

def _unpacked(piece: bytes) -> list[int]:
    from app.transport import small_sound

    at, index = int.from_bytes(piece[:2], "little", signed=True), piece[2]
    out = []
    for byte in piece[4:]:
        for code in (byte & 15, byte >> 4):
            step = small_sound._STEPS[index]
            by = (step >> 3) + (step if code & 4 else 0) + (step >> 1 if code & 2 else 0) + (step >> 2 if code & 1 else 0)
            at = max(-32768, min(32767, at - by if code & 8 else at + by))
            index = max(0, min(88, index + small_sound._NEXT[code & 7]))
            out.append(at)
    return out


def test_the_small_sound_is_the_same_voice():
    wave = array("h", (int(9000 * math.sin(i / 9) * math.sin(i / 700) + 3000 * math.sin(i / 3)) for i in range(24_001)))
    packer, sound = SmallSound(), wave.tobytes()
    cuts = [0, 5000, 5002, 17_006, len(sound)]  # Pieces of any length, also with an odd number of samples.
    small = [packer.pack(sound[start:end]) for start, end in zip(cuts, cuts[1:])]
    heard_again = [one for piece in small for one in _unpacked(piece)]
    assert len(heard_again) == 24_000 and sum(map(len, small)) < len(sound) / 3.9
    error = sum((one - other) ** 2 for one, other in zip(wave, heard_again))
    assert sum(one * one for one in wave) / error > 300, "25 decibels"


async def test_only_a_page_that_asks_gets_it():
    class Socket:
        def __init__(self):
            self.sent = []

        async def send_bytes(self, data):
            self.sent.append(data)

        async def send_json(self, event):
            self.sent.append(event)

    for small in (False, True):
        socket = Socket()
        transport = BrowserAudioTransport(socket, small)
        await transport.send_event({"type": "ready", "seconds": 300})
        await transport.send_audio(b"\x10\x00" * 6000)
        assert socket.sent[0] == ({"type": "ready", "seconds": 300, "sound": "small"} if small else {"type": "ready", "seconds": 300})
        assert len(socket.sent[1]) == (3004 if small else 12_000)


# What the page says of each line.

def test_the_record_takes_numbers_and_set_words_only():
    given = {
        "type": "record", "line": 3, "letters": 120, "came": 9.44, "heard": 5.1, "waited": 0.6, "holes": 1, "silent": 0.72, "end": "cut", "ping": 310, "quiet": 2.4, "stuck": 0,
        "sound": "interrupted, running", "said": "my card number", "came2": 1,
        "stops": [{"at": 5.1, "was": "caller", "level": 0.31, "limit": 0.04, "his": 0.4, "sure": -1, "took": 0.6, "then": "cut", "words": "secret"}, {"was": "Bob"}, 7],
    }
    found = heard.line(given)
    assert "card" not in str(found) and "secret" not in str(found) and "Bob" not in str(found) and found["end"] == "cut"
    assert [stop["was"] for stop in found["stops"]] == ["caller", "?"]
    found["stops"].pop()
    assert heard.in_short(found) == (
        "heard 5.1 of 9.44 s; end: cut; 1 holes, 0.72 s; caller at 5.1 s, level 0.31 over 0.04: cut; sound interrupted, running; "
        "first sound after 0.6 s; ping 310 ms; longest silence of the line 2.4 s"
    )
    for odd in ({}, {"line": "x", "came": float("nan"), "stops": "no", "end": ["all"], "sound": {"a": 1}}, {"line": True, "stops": [[]], "end": None, "sound": "<b>"}):
        assert heard.line(odd) == {"end": "?", "stops": []}
        assert heard.in_short(heard.line(odd))


async def test_each_line_is_kept_with_the_call(google, caplog):  # noqa: F811
    caller = Caller()
    await caller.turn()
    with caplog.at_level("INFO", logger="corridor.session"):
        for number in range(1, 3 + heard.MOST_LINES):
            await caller.transport.inbox.put({"type": "record", "line": number, "came": 2, "heard": 1, "end": "cut", "stops": []})
        await asyncio.sleep(0.5)
    kept = [event["payload"] for event in caller.session.log.events(caller.session.call_id) if event["kind"] == "heard"]
    assert len(kept) == heard.MOST_LINES and kept[0] == {"line": 1.0, "came": 2.0, "heard": 1.0, "end": "cut", "stops": []}
    assert any("line 1: heard 1 of 2 s; end: cut" in message for message in caplog.messages)
    await caller.hang_up()


# What else ended a line early.

async def test_a_late_played_isnt_about_his_next_line(google, hears):  # noqa: F811
    """The page's word that a line was over came a third of a second late, and counted for the read-back after it: a yes sent the money
    before he had read it out."""
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await _speaking(caller, "How long does it take to Panama?")
    cut = caller.seen("turn")[-1]["turn"]
    await _speaking(caller, SEND)
    assert caller.seen("agent")[-1]["text"].endswith("Shall I send it?") and caller.seen("turn")[-1]["turn"] != cut
    await caller.transport.inbox.put({"type": "played", "turn": cut})
    await asyncio.sleep(0.1)
    assert not caller.session.policy.readback_played
    hears["text"] = "Yes."
    for message in (SCRAP, {"type": "speech_end", "left": 8.0}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.4)
    assert not caller.session.state.transfers()
    await caller.transport.inbox.put({"type": "played", "turn": caller.seen("turn")[-1]["turn"]})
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


async def test_a_long_answer_still_ends_with_his_question(google, monkeypatch):  # noqa: F811
    caller = Caller()
    await caller.turn()
    many = [f"This is remark number {word}." for word in "one two three four five six seven".split()] + ["Who is calling, please?"]
    monkeypatch.setattr(caller.session, "_checked", lambda text: (many, None))
    await caller.session._speak_checked(" ".join(many))
    assert caller.seen("agent")[-1]["text"] == " ".join([*many[:5], many[-1]])
    await caller.hang_up()


def test_two_pieces_of_sound_in_one_message():
    import base64

    part = lambda sound: {"inlineData": {"data": base64.b64encode(sound).decode()}}  # noqa: E731
    assert gemini._audio_from_generate({"candidates": [{"content": {"parts": [part(b"\1\0"), {"text": "x"}, part(b"\2\0")]}}]}) == b"\1\0\2\0"
