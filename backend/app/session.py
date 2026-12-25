from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
import uuid
from typing import Any

from app import backup, explainers, handover, heard, limits, loud, shown, spoken, tracing, whole_voice
from app.calls import Ending, drop_call, register_call, replace_agent
from app.config import (
    CALL_SECONDS,
    CANT_HEAR,
    ENOUGH,
    ENGLISH,
    FAIL_LINE,
    GOODBYE,
    HELLO,
    MAX_AUDIO_BYTES,
    MAX_TEXT_CHARS,
    MAX_TURNS,
    MIND_YOUR_WORDS,
    AFTER_NO,
    MISHEARD,
    OUT_OF_TIME,
    QUIET_SECONDS,
    QUOTE_TTL_SECONDS,
    RUDE_GOODBYE,
    RUSHED,
    SENT_BUT_LATE,
    SENT_PLAINLY,
    SWAPPED,
    SWAPPED_BUT_LATE,
    TEXT_MODEL,
    TURN_TIMEOUT_SECONDS,
    TTS_MODEL,
    VOICE_TIMEOUT_SECONDS,
    use_fake_for,
)
from app.db import EventLog
from app.ears import Ears
from app.gemini import speak_stream, transcribe
from app.guard import FIXED_LINE, Guard, sentences
from app.daily import opens_at
from app.hermes_runtime import SYSTEM_PROMPT, echoes_prompt, make_agent
from app.limits import talk_refused, talked
from app.manners import filthy
from app.redaction import redact, redact_value
from app.coins import SWAPS
from app.numbers import extract_numbers
from app.script import ASK_PHONE, NO_DOMESTIC, SENT_ALREADY, SWAPPED_ALREADY, WHAT_NEXT, Desk, out_of_place, read_call, signs_off, speaks_another_language, what_to_change
from app.stranger import fits_a_stranger
from app.transport.protocol import AudioTransport

log = logging.getLogger("corridor.session")


BYTES_A_SECOND = 16_000 * 2
TALKING_BYTES = BYTES_A_SECOND * 8 // 10  # 0.8 s: the half second kept from before he spoke, and a short word.
_ASKS_TO_SEND = re.compile(
    r"\b(?:shall|should|can|may) (?:I|we)\b[^.?!]*\b(?:send|swap|go ahead|proceed)\b[^.?!]*\?|"
    r"\b(?:want|like|ready for|okay for|ok for) (?:me|us) to (?:send|swap|go ahead|proceed)\b[^.?!]*\?|\bready to (?:send|swap|proceed)\b[^.?!]*\?",
    re.IGNORECASE,
)
_TURNS_DOWN = re.compile(r"\b(?:no|nope|nah|not|stop|cancel|don't|do not|wait|hold on|never mind|forget it|change|wrong|instead|actually|later)\b", re.IGNORECASE)

_ASKS_LANGUAGE = re.compile(r"\b(?:speak|talk in|language)\b|\b(?:spanish|hindi|english|french|portuguese|arabic|hebrew)\W*\?", re.IGNORECASE)


# What a page may send. The microphone makes 25 messages a second, and after a gap they come all at once: 40 s of them fit.
MESSAGES_AT_ONCE = 1000
MESSAGES_A_SECOND = 100

MORE_TO_COME = 60.0  # Seconds left of a line that has only begun.
SECOND_EAR_SECONDS = 2.5  # For a number said in a loud room. He asks the other model before he takes it.
MOST_ASIDES = 40  # Short sounds over him that are written down on one call,
ASIDE_BYTES = BYTES_A_SECOND * 2  # and how long one can be.
PIECE_BYTES = 12_000  # A quarter of a second. He begins once the first is there, and nothing waits long behind one: not a pong, not "stop".
PLAYED_SECONDS = 30.0  # Longer than the line itself. Then the page has no sound, or is gone.
FIRST_SOUND_SECONDS = 6.0  # For a new line. His words are on the screen meanwhile, and without a sound they would be all there is.
GOODBYE_SECONDS = 40.0  # For the line he is in, and the goodbye after it.
MOST_SENTENCES = 6

# Said over him: the sounds of somebody listening, and a yes.
_LISTENING = re.compile(r"\W*(?:(?:m+h+m+|m+|h+m+|uh[- ]?huh|ah|oh|right|i see|got it|ok|okay)\b\W*)+", re.IGNORECASE)
_A_YES = re.compile(r"\W*(?:(?:yes|yeah|yep|yup|ok|okay|sure|correct|confirm|right|go ahead|send it|swap it|do it|please|thanks|thank you)\b\W*)+", re.IGNORECASE)
_ARE_YOU_THERE = re.compile(r"\W*(?:(?:hello|hey|hi|are you (?:still )?there|(?:is )?any(?:body|one) there|you there|can you hear me|do you hear me)\b\W*)+", re.IGNORECASE)
# With this much of his line left he is at the last amount or at "Shall I send it?". He still says the rest first.
NEARLY_DONE_SECONDS = 2.0


def _plain(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", spoken.in_words(text).lower())


def _his_words(heard: str, line: str, least: int) -> int:
    """How many of the words heard, from the first one, are in the line he was saying, in that order. None under `least`."""
    his, spoken = f" {' '.join(_plain(line))} ", heard.split()
    for end in range(len(spoken), 0, -1):
        start = _plain(" ".join(spoken[:end]))
        if len(start) >= least and f" {' '.join(start)} " in his:
            return end
    return 0


def _the_callers(heard: str, line: str, left: float) -> str:
    """What was said over him, without what the microphone took from his own voice: all of it, or a few words at the start.
    He stops within half a second, so a longer start is the caller saying it after him: "send 100 dollars to Maria Lopez"."""
    # "Last four" alone is shorter than the normal echo threshold. Keep any actual digits.
    if re.search(r"\blast four digits of your phone\b", line, re.I):
        heard = re.sub(r"^\s*last four\b[\s,.?!]*(?=\d|$)", "", heard, flags=re.I)
    spoken = heard.split()
    if left <= NEARLY_DONE_SECONDS:  # What it took is how his line ends: "...send it? Yes, send it."
        for end in range(min(5, len(spoken) - 1), 0, -1):
            if f" {' '.join(_plain(line))}".endswith(f" {' '.join(_plain(' '.join(spoken[:end])))}"):
                return " ".join(spoken[end:])
    end = _his_words(heard, line, least=3)
    return heard if end < len(spoken) and len(_plain(" ".join(spoken[:end]))) > 5 else " ".join(spoken[end:])


def _signed_off(text: str, last_line: str) -> bool:
    if signs_off(text, last_line):
        return True
    words = text.lower().replace("’", "'").strip(" .!,")
    if re.fullmatch(
        r"(?:(?:thanks|thank you|okay|ok|never mind|no)[ ,.!]+)*"
        r"(?:bye(?: bye)?|goodbye|good night|hang up|see you|have a (?:good|nice) (?:day|one)|"
        r"that's (?:all|it)|that is all|nothing else|i'm done|all done|no thanks?|no thank you)"
        r"(?:[ ,.!]+(?:thanks|thank you|bye|goodbye))?", words
    ):
        return True
    return words in {"no", "nope", "nah"} and "anything else" in last_line.lower()


def _rule(why: str) -> str:
    """The rule without the figure he said. The server's log says which rule stopped him and how long his answer was, never what was in it."""
    return re.sub(r"\bsaid \S+, which\b", "said a figure, which", why)


class CallSession:
    """One browser call: recorded caller words, Hermes tools, guard, then speech."""

    def __init__(
        self,
        transport: AudioTransport,
        log: EventLog | None = None,
        call_seconds: int | None = None,
        clock=time.monotonic,
        address: str = "",
    ) -> None:
        self.transport = transport
        self.log = log or EventLog()
        self.call_id = uuid.uuid4().hex[:12]
        self.clock = clock
        self.call_seconds = CALL_SECONDS if call_seconds is None else call_seconds
        self.state = register_call(self.call_id, address)
        self.state.talking = self._caller_is_talking
        self.policy = self.state.policy
        self.guard: Guard = self.state.guard
        self.history: list[dict[str, Any]] = []
        self.agent = None
        self.ended = False
        self.speaking = False
        self.muted = False
        self.pcm_buf = bytearray()
        self.said_misheard = False  # Once is enough, until the caller says something.
        self.unheard = loud.Lost()
        self.noisy = False  # It was loud around the caller in what they said last.
        self.line = ""  # All he is saying in this turn, or said in the last one.
        self.line_turn = 0
        self.sounded = 0  # Bytes of his voice in this turn.
        self.asides = 0
        self.maybe_yes = False  # Something like a yes was heard over his last words, and it may have been he himself.
        self.heard_lines = 0
        self.ears = Ears()
        self.turn_index = 0
        self.speech_ended_at: float | None = None
        self.latency_armed = False
        self.transcription_ms = 0.0
        self.agent_started_at = self.answer_ready_at = None
        self.awaiting_played = False
        self.played = asyncio.Event()
        self.turn_lock = asyncio.Lock()
        self.address = address
        self.live = False
        self.hears = False  # Whether what the microphone takes is written down: on live calls, and on free ones while there is some left today.
        self.unpaid = 0  # Bytes of a free caller's talking that aren't counted yet.
        self.google_voice = False
        self._may_ask = False  # Google for a new line. Without it, only lines that were made before are heard.
        self._no_voice: str | None = None  # What the page was told: when the voice is back, or "" if it's only for a moment.
        self._text_only = False
        self._greeting = b""
        self._tools_sent = 0
        self._steps: list[tuple] = []  # Shown to the caller this turn.
        self.agents = 0
        self.asked = 0
        self.enough = asyncio.Event()  # They have said all that one call has room for.
        self.warned = False  # About his words. The next time, he ends the call.
        self.hung_up = asyncio.Event()  # By him.
        self.lost = asyncio.Event()  # Its page went silent, and the caller is calling again.
        self.heard = 0  # Messages from the page. The number only has to change.
        self.closing = False
        self.tasks: set[asyncio.Task] = set()
        self.trace: tracing.CallTrace | tracing.NoTrace = tracing.OFF

    async def run(self, live: bool = False, backup: bool = False) -> None:
        self.live = live and not use_fake_for(live)
        closed = "" if self.live else talk_refused(self.address)
        self.hears = not closed
        self.log.start_call(self.call_id, "gemini" if self.live else "script", TEXT_MODEL if self.live else "script")
        self.trace = self.state.trace = tracing.begin(self.call_id)
        self.trace.note("start", mode="live" if self.live else "backup" if backup else "demo", microphone=self.hears)
        why = "over"
        try:
            await self._open_agent()
            await self._state("listening")
            await self.transport.send_event(
                {
                    "type": "ready",
                    "seconds": self.call_seconds,
                    "quote_seconds": QUOTE_TTL_SECONDS,
                    "live": self.live,
                    "mode": "live" if self.live else "backup" if backup else "demo",
                    "mic": self.hears,
                    "closed": closed,
                    "opens": opens_at(),
                }
            )
            self.log.add(self.call_id, "stage", {"stage": self.policy.stage})
            self._start(self._greet())
            browser = asyncio.create_task(self._from_browser())
            enough = asyncio.create_task(self.enough.wait())
            hung_up = asyncio.create_task(self.hung_up.wait())
            lost = asyncio.create_task(self.lost.wait())
            done, _ = await asyncio.wait(
                [browser, enough, hung_up, lost], timeout=self.call_seconds, return_when=asyncio.FIRST_COMPLETED
            )
            enough.cancel()
            hung_up.cancel()
            lost.cancel()
            if hung_up in done:
                why = "manners"
                browser.cancel()
            elif lost in done:
                why = "line"
                browser.cancel()
            elif browser not in done:
                why = "enough" if enough in done else "time"
                self.closing = True
                await self._say_goodbye(ENOUGH if enough in done else OUT_OF_TIME)
                browser.cancel()
            else:
                why = browser.result()
        except Exception:
            log.exception("call %s broke", self.call_id)
            why = "broke"
        finally:
            self.ended = True
            limits.tts.release(self.call_id)
            self.played.set()
            replace_agent(self.state, f"{self.call_id}-over")  # A late tool call can't act for a call that has ended.
            for task in self.tasks:
                task.cancel()
            self._stop_agent()
            self.ears.close()
            self._count_talking()
            drop_call(self.state)
            self.trace.end(why, stage=self.policy.stage, moved=self.state.transfers)
            self.log.end_call(self.call_id)
            self.log.close()
            await self.transport.send_event({"type": "ended", "why": why})
            await self.transport.close()

    def _start(self, work) -> None:
        task = asyncio.create_task(self._or_misheard(work))
        self.tasks.add(task)
        task.add_done_callback(self._finished)

    def _caller_is_talking(self) -> bool:
        """Another line is waiting for its turn, or enough sound has come in for a word."""
        return sum(not task.done() for task in list(self.tasks)) > 1 or len(self.pcm_buf) > TALKING_BYTES

    async def _or_misheard(self, work) -> None:
        """Whatever breaks in a turn, the caller is answered and can go on."""
        try:
            await work
        except Exception:
            log.exception("a turn of call %s broke", self.call_id)
            await self._say_fixed(MISHEARD)

    def _finished(self, task: asyncio.Task) -> None:
        self.tasks.discard(task)
        if not task.cancelled() and task.exception():
            log.error("a turn of call %s broke", self.call_id, exc_info=task.exception())

    async def _say_goodbye(self, line: str) -> None:
        try:
            async with asyncio.timeout(GOODBYE_SECONDS):
                await self._say_fixed(line)
        except TimeoutError:
            pass

    async def _go_to_backup(self) -> None:
        """The script answers and the caller types. Keep the greeting's speaker."""
        if not self.live:
            await self._stop_listening("off")
            return
        self.live = self.hears = False
        self._replace_agent()
        self.ears.close()
        self.trace.note("backup")
        self.log.add(self.call_id, "backup", {"turn": self.turn_index})
        await self.transport.send_event({"type": "mode", "mode": "backup"})

    async def _stop_listening(self, why: str) -> None:
        """A free call goes on, but from here on the caller types."""
        if not self.hears:
            return
        self.hears = False
        self.pcm_buf.clear()
        self.ears.close()
        self.log.add(self.call_id, "mic_closed", {"turn": self.turn_index, "why": why})
        await self.transport.send_event({"type": "mic", "closed": why, "opens": opens_at()})

    def _count_talking(self, pcm: bytes = b"") -> None:
        """A second at a time, and the rest when they stop."""
        if self.live:
            return
        self.unpaid += len(pcm)
        if self.unpaid and (not pcm or self.unpaid >= BYTES_A_SECOND):
            talked(self.address, self.unpaid / BYTES_A_SECOND)
            self.unpaid = 0

    def _replace_agent(self) -> None:
        self.agents += 1
        replace_agent(self.state, f"{self.call_id}-{self.agents}")
        self._stop_agent()

    def _stop_agent(self) -> None:
        """Its thread can't be killed, but it can be told to ask Gemini for nothing more."""
        agent, self.agent = self.agent, None
        if agent is not None and hasattr(agent, "interrupt"):
            try:
                agent.interrupt()
            except Exception as exc:
                log.warning("could not interrupt the old agent: %s", type(exc).__name__)

    async def _open_agent(self) -> None:
        self.agent = await asyncio.to_thread(self._make_agent, self.live)

    def _make_agent(self, live: bool) -> Any:
        return make_agent(self.state.agent_id, self._on_stream, self._on_interim, live)

    def _on_stream(self, delta: Any) -> None:
        # Stream deltas are captured only so tests can prove they are never spoken.
        return None

    def _on_interim(self, text: Any, already_streamed: bool = False) -> None:
        # Tool-call commentary is never spoken from this callback.
        return None

    async def _from_browser(self) -> str:
        """Takes what the page sends, until it stops. Gives how the call ended."""
        room, last = float(MESSAGES_AT_ONCE), time.monotonic()
        while not self.ended:
            try:
                message = await asyncio.wait_for(self.transport.receive(), timeout=QUIET_SECONDS)
            except TimeoutError:
                return "line"  # Nobody hung up. A phone that was locked is back later, and has to say what happened.
            if message is None:
                return "over"
            self.heard += 1
            await asyncio.sleep(0)  # Messages that are here already are read without a pause, so the other calls get their turn.
            now = time.monotonic()
            room, last = min(MESSAGES_AT_ONCE, room + (now - last) * MESSAGES_A_SECOND) - 1, now
            if room < 0:
                log.warning("call %s sent too many messages", self.call_id)
                return "over"
            kind = message.get("type")
            if kind == "start":
                continue
            if kind == "ping":
                await self.transport.send_event({"type": "pong"})
                continue
            if kind == "hangup" or kind == "end":
                self.played.set()
                return "over"
            if kind == "played":
                if message.get("turn") in (None, self.turn_index):  # One for a line that was cut comes late. It isn't about this one.
                    self.played.set()
                continue
            if kind == "record":
                self._heard_line(message)
                continue
            if kind == "speech_end" and message.get("aside") is True and len(self.pcm_buf) <= ASIDE_BYTES:
                self._aside(message.get("left"), message.get("noisy") is True)
                continue
            if kind in {"text", "speech_end"} and not self._room_for_a_turn():
                self.pcm_buf.clear()
                self.ears.forget()
                continue
            if kind == "text":
                self._start(self._caller_text(str(message.get("text") or "")))
            elif kind == "audio":
                pcm = message.get("pcm") or b""
                if not self.hears:
                    continue
                if not self.live and not self.pcm_buf and (closed := talk_refused(self.address)):
                    await self._stop_listening(closed)  # Asked once for each time they speak, so nobody is cut off.
                    continue
                self._count_talking(pcm)
                if len(self.pcm_buf) + len(pcm) > MAX_AUDIO_BYTES:
                    self.pcm_buf.clear()
                    self.ears.forget()
                    self._start(self._say_fixed(MISHEARD))
                    continue
                self.pcm_buf.extend(pcm)
                self.ears.hear(pcm)
                await self._state("hearing")
            elif kind == "speech_end":
                self._start(self._speech_ended_audio(message.get("left"), message.get("noisy") is True))
            elif kind == "barge_in":
                await self._barge_in()
        return "over"

    def _aside(self, left: Any, noisy: bool) -> None:
        """A short sound over him, and he went on. It counts as nothing they said, or a rubbing cable would use up the call."""
        self.asides += 1
        if self.asides > MOST_ASIDES or len(self.tasks) >= 8:
            self.pcm_buf.clear()
            self.ears.forget()
            return
        self._start(self._speech_ended_audio(left if left is not None else 0, noisy, aside=True))

    def _heard_line(self, message: dict[str, Any]) -> None:
        """How a line of his came through, by the page. So that after a call that went badly the cause can be read, not guessed."""
        self.heard_lines += 1
        if self.heard_lines > heard.MOST_LINES:
            return
        found = heard.line(message)
        self.log.add(self.call_id, "heard", found)
        log.info("call %s, line %.0f: %s", self.call_id, found.get("line", 0), heard.in_short(found))

    def _room_for_a_turn(self) -> bool:
        """A person says a few dozen things in a call. More than that is a script spending the key."""
        if self.asked >= MAX_TURNS:
            self.enough.set()
            return False
        if len(self.tasks) >= 8:
            return False
        self.asked += 1
        return True

    async def _caller_text(self, text: str, stopped_at: float | None = None, transcription_ms: float = 0.0, noisy: bool = False) -> None:
        text = " ".join(text.split())
        if not text:
            return
        if len(text) > MAX_TEXT_CHARS:
            await self._say_fixed("That's a lot at once. Could you give me the short version, please?")
            return
        self.said_misheard, self.noisy = False, noisy
        if self.speaking:
            await self._barge_in()
        await self._agent_turn(text, record=True, stopped_at=stopped_at, transcription_ms=transcription_ms)

    async def _speech_ended_audio(self, left: Any = None, noisy: bool = False, aside: bool = False) -> None:
        """The caller stopped speaking. `left`: they spoke over him, and he has this many seconds to go. The page holds his
        voice, or he had just finished (0). `noisy`: with music or voices around them that aren't much quieter than they are.
        `aside`: it was short, and he is still speaking."""
        over = isinstance(left, (int, float)) and not isinstance(left, bool)
        pcm = bytes(self.pcm_buf)
        self.pcm_buf.clear()
        self._count_talking()
        stopped_at = self.clock()
        if len(pcm) < 3200:
            self.ears.forget()
            await (self._carry_on("a noise") if over else self._state("listening"))
            return
        await self._state("thinking")
        try:
            text = await self.ears.words(may_send_money=self.policy.readback_played)
            if text is None:
                text = await asyncio.wait_for(
                    asyncio.to_thread(transcribe, pcm, self.hears), timeout=TURN_TIMEOUT_SECONDS
                )
        except Exception as exc:
            if backup.gemini_out():
                if over:
                    await self._barge_in()
                await self._go_to_backup()
                await self._say_fixed(CANT_HEAR)
            else:
                self.trace.note("failed", what="speech to text", error=type(exc).__name__)
                log.warning("speech to text failed: %s", type(exc).__name__)
                await (self._carry_on("not written down") if over else self._say_fixed(MISHEARD))
            return
        transcription_ms = round((self.clock() - stopped_at) * 1000, 1)
        backup.worked()
        text = " ".join((text or "").split())
        if over:
            text = _the_callers(text, self.line, float(left))
            if await self._still_his_turn(text, float(left), noisy, aside):
                return
            await self._barge_in()
        if not text:
            await self._no_words(noisy)
            return
        if not over and self.speaking and await self._still_his_turn(text, MORE_TO_COME):
            return  # Said while he was still thinking, and he has begun since. An "okay" doesn't cut him off.
        if noisy and (line := await self._unsure(text, pcm)):
            await self._ask_again(line, noisy)
            return
        await self._caller_text(text, stopped_at, transcription_ms, noisy)
        if not self.live and self.hears and not self.pcm_buf and (closed := talk_refused(self.address)):
            await self._stop_listening(closed)

    async def _unsure(self, text: str, pcm: bytes) -> str:
        """In a loud room, what he asks instead of acting on a yes or a number that may be the music's."""
        # What the money rules would take for a yes. "I do" and "let's go" are in every other song.
        agrees = self._agrees(text) or self.policy._clear_yes(text)
        if self.policy.prepared and self.policy.readback_played and agrees and not loud.whole_yes(text):
            self.trace.note("unsure", what="a yes")
            return loud.WHOLE_YES_SWAP if self.policy.prepared.kind in SWAPS else loud.WHOLE_YES
        if not loud.has_a_number(text):
            return ""
        try:  # Google's other model hears the whole recording. Numbers that music makes up don't come out alike twice.
            other = await asyncio.wait_for(asyncio.to_thread(transcribe, pcm, self.hears), timeout=SECOND_EAR_SECONDS)
        except Exception as exc:
            log.warning("no second try at a number: %s", type(exc).__name__)
            return ""  # He reads every amount back before it moves.
        if loud.same_numbers(text, other):
            return ""
        self.trace.note("unsure", what="a number")
        return loud.WHICH_NUMBER

    async def _ask_again(self, line: str, noisy: bool) -> None:
        """He says so once, and the page offers typing for as long as he can't make it out."""
        await self.transport.send_event({"type": "lost", "noisy": noisy})
        if line := self.unheard.again(line):
            await self._say_fixed(line)
        elif not self.turn_lock.locked():
            await self._state("listening")

    async def _still_his_turn(self, text: str, left: float, noisy: bool = False, aside: bool = False) -> bool:
        """Whether what was said over him leaves him the floor: a noise, his own voice, "mhm", or a yes before he has read it all."""
        reading_back = self.policy.prepared and not self.policy.readback_played
        # With a transfer waiting, no word of his own is the caller's yes, or his "Shall I send it?" would send it.
        # A "no" or "wait" always stops him, even if he has just said the word himself. Not in a scrap of sound: that may be he.
        sure = not aside and (not self.policy.prepared or _TURNS_DOWN.search(text))
        own = text if sure else " ".join(text.split()[_his_words(text, self.line, least=1):])
        # The "Sure." in a song, or in a scrap of his own "Shall I send it?", sends no money.
        plain_yes_counts = not noisy and not (aside and self.policy.prepared)
        if not re.search(r"\w", own):
            await self._carry_on("a noise")
        elif reading_back and (_A_YES.fullmatch(text) or _LISTENING.fullmatch(text)):
            # The yes counts once he has said it all. Only one said over his last words is kept till then.
            at_the_end = left <= NEARLY_DONE_SECONDS and bool(_A_YES.fullmatch(own))
            kept = own if at_the_end and (loud.whole_yes(own) or plain_yes_counts) else ""
            self.maybe_yes = at_the_end and not kept and not noisy
            await self._carry_on("a yes over the read-back", kept)
        elif (self.speaking or left > NEARLY_DONE_SECONDS) and (_LISTENING.fullmatch(text) or _A_YES.fullmatch(text)):
            # A yes near the end of his question is an answer, once he has asked it.
            answer = left <= NEARLY_DONE_SECONDS and _A_YES.fullmatch(text) and (loud.whole_yes(text) or plain_yes_counts)
            await self._carry_on("listening", text if answer else "")
        elif _ARE_YOU_THERE.fullmatch(text):  # On a weak line he is silent for a while. "Hello?" threw the rest of his line away.
            await self._carry_on("are you there")
        elif aside and not _TURNS_DOWN.search(own):  # A syllable of his own is written down as any word at all: "Hello.", "$100."
            await self._carry_on("a scrap of sound")
        else:
            return False
        return True

    async def _carry_on(self, why: str, kept: str = "") -> None:
        """Nobody took the floor, so he goes on where he stopped. On a live call from a phone on 2026-12-20 his own voice
        cut him off, and he hardly finished a sentence."""
        self.trace.note("carry_on", why=why)
        self.log.add(self.call_id, "carry_on", {"turn": self.turn_index, "why": why})
        await self.transport.send_event({"type": "carry_on", "nobody": why == "a noise", "yes": kept})
        await self._state("speaking" if self.speaking else "listening")

    async def _no_words(self, noisy: bool = False) -> None:
        """A door, a fan, a television. He asks once, in case it was the caller, and never talks over a read-back they heard."""
        if self.said_misheard or self.policy.readback_played or self.turn_lock.locked():
            if not self.turn_lock.locked():
                await self._state("listening")
            return
        self.said_misheard = True
        await self._ask_again(loud.COME_CLOSER if noisy else MISHEARD, noisy)

    async def _choose_voice(self) -> None:
        if not self.live:
            return
        try:
            try:
                pcm = await self._greeting_sound()
            except RuntimeError:  # It broke off, maybe. Without a greeting he has no voice on this call, so it's asked for once more.
                pcm = await self._greeting_sound()
        except Exception as exc:
            log.warning("Google greeting failed: %s", type(exc).__name__)
            if backup.gemini_out():
                await self._go_to_backup()
            return
        if pcm:
            self.google_voice, self._greeting = True, pcm
            self._may_ask = limits.tts.admit(TTS_MODEL, self.call_id)
            if not self._may_ask and limits.tts.back_at(TTS_MODEL, new_call=True):
                await self._tell_no_voice()  # Before he starts, or only his first words are heard and nobody knows why.

    async def _greeting_sound(self) -> bytes:
        greeting = speak_stream(HELLO, True, greeting=True)
        return await asyncio.wait_for(asyncio.to_thread(b"".join, greeting), VOICE_TIMEOUT_SECONDS)

    async def _tell_no_voice(self) -> None:
        """His answers go on in writing, and the page says so in one line. It only went quiet before, and looked broken."""
        back = limits.tts.back_at(TTS_MODEL, new_call=not self._may_ask)
        if self._no_voice is None or back and not self._no_voice:
            self._no_voice = back
            log.info("turn %s: no voice, %s", self.turn_index, f"back at {back}" if back else "for a moment")
            await self.transport.send_event({"type": "no_voice", "back": back})

    async def _greet(self) -> None:
        async with self.turn_lock:
            self.muted = False
            self.speech_ended_at = self.clock()
            self.latency_armed = True
            self.turn_index += 1
            self.trace.note("turn", by="greeting")
            await self._choose_voice()
            await self._speak_checked(HELLO)
            self.history.append({"role": "assistant", "content": HELLO})
            await self._finish_turn()

    async def _say_fixed(self, line: str) -> None:
        async with self.turn_lock:
            self.muted = False
            self.turn_index += 1
            self.trace.note("turn", by="fixed")
            await self._say_line(line, fixed=True)
            await self._finish_turn()

    async def _agent_turn(self, caller_text: str, record: bool, stopped_at: float | None = None,
                          transcription_ms: float = 0.0) -> None:
        async with self.turn_lock:
            if self.closing:
                return
            self.muted, stranger = False, False
            if record:
                known = self.policy.verified
                dropped = self.state.record_caller(caller_text)
                stranger = known and not self.policy.verified  # Somebody else has the phone now.
                if stranger:
                    self.history = handover.fresh_start(self.policy.passed_on)
                redacted = redact(caller_text)
                self.log.add(self.call_id, "turn", {"role": "caller", "text": redacted})
                await self.transport.send_event({"type": "you", "text": shown.words(caller_text)})
                if dropped or stranger:
                    await self.transport.send_event({"type": "dropped"})  # The page puts the quote away, and the account with it.
                    await self.transport.send_event({"type": "stage", "stage": self.policy.stage})
            self.speech_ended_at = stopped_at or self.clock()
            self.transcription_ms = transcription_ms
            self.agent_started_at = self.clock()
            self.answer_ready_at = None
            self.latency_armed = True
            self.turn_index += 1
            self.trace.note(
                "turn", by="caller", said=caller_text, how="typed" if stopped_at is None else "spoken",
                transcription_ms=transcription_ms if stopped_at is not None else None, ago=self.clock() - self.speech_ended_at,
            )
            self._steps = []
            # Right after the warning, a bare "Fuck Munchkin" is still that name.
            if filthy(caller_text, "name" if self.line == MIND_YOUR_WORDS else self.line):
                await self._mind_your_words()
                return
            await self._state("thinking")
            before = list(self.history)
            if self.policy.domestic:
                self._because("a fixed line", "the desk sends no dollars inside the United States")
                final = self._note_turn(caller_text, NO_DOMESTIC)
            elif self.policy.objection == "change":
                self._because("a fixed line", "the caller wants to change something, so he asks what")
                final = self._note_turn(caller_text, what_to_change(before, caller_text))
            elif self.live and self.policy.objection == "late":
                self._because("a fixed line", "it was sent already, so it's too late to change")
                final = self._note_turn(caller_text, SWAPPED_ALREADY if self._was_a_swap() else SENT_ALREADY)  # Too late to change.
            elif self.live and stranger:
                self._because("the script", "somebody else has the phone now, and the model still has the last account in its talk")
                final = await self._from_the_script(caller_text, before)  # The model still has the last account in its talk.
            elif self.live and (identity := self._identity_turn(caller_text)):
                if identity.phone:
                    self._because("the script", "code checks the customer ID and the phone's last four itself")
                    final = await self._from_the_script(caller_text, before)
                else:
                    self._because("a fixed line", "a customer ID without the phone's last four")
                    final = self._note_turn(caller_text, ASK_PHONE)
            elif self.live and self._agrees(caller_text):
                self._because("the script", "a clear yes to a read-back the caller has heard is settled by rules")
                final = await self._from_the_script(caller_text, before)  # The rules know a clear yes. The model once missed one.
            else:
                answer = await self._answer(caller_text)
                final = self._with_read_back(caller_text, answer)
                if final != answer:
                    self._replaced("The code", "the answer had to be a whole read-back, or one of the clerk's set lines", answer, final)
                if self.live and not self._just_sent() and (
                    why := "one of the clerk's set lines in the wrong place" if out_of_place(final, before, caller_text)
                    else "it said more than somebody without an ID may hear" if self._too_knowing(final) else ""
                ):
                    was, final = final, await self._from_the_script(caller_text, before)
                    self._replaced("The script", why, was, final)
                if self.live and final.strip() == AFTER_NO and not _TURNS_DOWN.search(caller_text) and not self.policy.prepared:
                    was, final = final, await self._from_the_script(caller_text, before)  # "Just this once." isn't a no either.
                    self._replaced("The script", "the model took it for a no, and it wasn't one", was, final)
            sent = self._just_sent()
            await self._emit_tools()
            passed, wrong = self._checked(final)
            if wrong and self.live:
                # The model said something untrue, so the caller hears the script's answer to the same words instead.
                was, final = final, (SWAPPED if self._was_a_swap() else SENT_PLAINLY) if sent else await self._from_the_script(caller_text, before)
                await self._stopped(wrong[0], final, was)
                await self._emit_tools()
            if GOODBYE.lower() in final.lower().replace("’", "'") and not _signed_off(caller_text, self.line):
                self._replaced("The code", "it said goodbye, and the caller hadn't", final, WHAT_NEXT)
                final = WHAT_NEXT
                if self.history and self.history[-1].get("role") == "assistant":
                    self.history[-1]["content"] = final
            if stranger:
                self.history = self.history[len(before) :]  # The note was for the script.
            self.answer_ready_at = self.clock()
            if not loud.cant_make_it_out(final, noisy=self.noisy and stopped_at is not None):
                self.unheard.found()
            elif stopped_at is not None:  # The model couldn't make it out either. What was typed always gets its answer.
                await self.transport.send_event({"type": "lost", "noisy": self.noisy})
                final = self.unheard.again(loud.COME_CLOSER if self.noisy else final)
            if final:
                await self._speak_checked(final)
            await self._finish_turn()

    async def _mind_your_words(self) -> None:
        """Our own code answers, so it costs no model request. The line isn't kept in the talk the model and the script
        read: the next thing said answers what he asked before."""
        self.closing = self.warned
        self._because("a fixed line", "the caller's language, for the second time" if self.warned else "the caller's language")
        self.log.add(self.call_id, "manners", {"turn": self.turn_index, "ended": self.warned})
        await self._say_line(RUDE_GOODBYE if self.warned else MIND_YOUR_WORDS, fixed=True)
        await self._finish_turn()
        if self.warned:
            self.hung_up.set()
        self.warned = True

    def _because(self, by: str, why: str) -> None:
        self.trace.note("answered", by=by, why=why)

    def _replaced(self, by: str, why: str, was: str, now: str) -> None:
        log.info("turn %s: %s replaced an answer of %d words: %s", self.turn_index, by.lower(), len(was.split()), _rule(why))
        self.trace.note("replaced", by=by, why=why, was=was, now=now)

    def _identity_turn(self, caller_text: str) -> Desk | None:
        """Verify both numbers locally. With only a bare ID, ask for the phone before the model can reuse the ID."""
        if self.policy.verified or self.policy.verify_locked:
            return None
        desk = read_call([*self.history, {"role": "user", "content": caller_text}])
        if desk.told_id and desk.customer and (desk.phone or re.fullmatch(r"\s*(?:CUST-)?\d{4}\W*", caller_text, re.I)):
            return desk
        return None

    def _agrees(self, caller_text: str) -> bool:
        """A clear yes to a read-back they have heard. `confirm_transfer` still decides whether it moves the money."""
        if not (self.policy.prepared and self.policy.readback_played):
            return False
        return read_call([*self.history, {"role": "user", "content": caller_text}]).agrees()

    def _too_knowing(self, answer: str) -> bool:
        """Before the ID he may only say what fits a stranger. The guard stops the plain claims, and says so on the page."""
        if self.policy.verified or self._checked(answer)[1]:
            return False
        return not fits_a_stranger(answer, self.state.caller_turns[self.policy.known_since :])

    def _with_read_back(self, caller_text: str, answer: str) -> str:
        """"It takes about twelve minutes. Shall I send it?" A yes to that wouldn't count, so he reads it back again."""
        prepared = self.policy.prepared
        if not self.live:
            return answer
        # An uncertain transcript isn't a question about the transfer. Don't append a confirmation.
        if re.search(r"\bonly speak English\b", answer, re.I):
            answer = ENGLISH if speaks_another_language(caller_text) or _ASKS_LANGUAGE.search(caller_text) else MISHEARD
        elif not prepared:
            return answer
        elif answer.strip().startswith(MISHEARD) and not extract_numbers(caller_text):
            answer = MISHEARD
        else:
            answer = self._complete_read_back(caller_text, answer)
        if self.history and self.history[-1].get("role") == "assistant" and self.history[-1].get("content") != answer:
            self.history[-1] = {"role": "assistant", "content": answer}
        return answer

    def _complete_read_back(self, caller_text: str, answer: str) -> str:
        prepared = self.policy.prepared
        assert prepared is not None
        before, read_back, after = answer.partition(prepared.readback)
        if read_back and not after.strip():
            return answer
        if answer.strip() in ("", MISHEARD):  # "One ten." at a read-back of $110.
            before = ""
        elif answer.strip() == AFTER_NO and not _TURNS_DOWN.search(caller_text):  # "Maria Gonzalez." isn't a no.
            before = ""
        elif not read_back and not (_ASKS_TO_SEND.search(answer) or RUSHED in answer):
            return answer
        if not read_back and re.match(r"\W*(?:no|nope|stop|cancel|don't|do not|wait|hold on)\b", caller_text, re.IGNORECASE):
            return answer
        rest = [part for part in sentences(before) if not _ASKS_TO_SEND.search(part) and not part.startswith("Please confirm")]
        return " ".join([*rest, prepared.readback])

    async def _answer(self, caller_text: str) -> str:
        """The model's answer; if it fails, the script's. The caller hears one answer either way."""
        for live in (True, False) if self.live else (False,):
            try:
                result = await asyncio.wait_for(
                    asyncio.to_thread(self._run_hermes, caller_text, live), timeout=TURN_TIMEOUT_SECONDS
                )
            except Exception as exc:
                # It may still be running, so it loses the call's tools for good.
                self._replace_agent()
                self.trace.note("failed", what="the model" if live else "the script", error=str(exc)[:300] or type(exc).__name__)
                log.warning("turn %s failed: %s", self.turn_index, str(exc)[:300] or type(exc).__name__)
                if self._just_sent():
                    return self._note_turn(caller_text, SWAPPED_BUT_LATE if self._was_a_swap() else SENT_BUT_LATE)
                # One slow answer costs one answer from the script. No money, or Google down, ends live for this call.
                if live and (backup.failed(exc) or backup.gemini_out()):
                    await self._go_to_backup()
                continue
            if live:
                backup.worked()
            elif self.live:
                self._replace_agent()  # The model answers the next turn again.
            self._because(*(("the model", "nothing in the rules settled it first") if live else
                            ("the script", "the model didn't answer in time") if self.live else ("the script", "the model isn't used on this call")))
            self.history = list(result.get("messages") or self.history)
            return str(result.get("final_response") or "")
        return self._note_turn(caller_text, FAIL_LINE)

    def _just_sent(self) -> bool:
        return any(
            item["name"] == "confirm_transfer" and item["result"].get("allowed")
            for item in self.state.tool_events[self._tools_sent :]
        )

    def _was_a_swap(self) -> bool:
        return (self.policy.confirmed_transfer or {}).get("kind") in SWAPS

    def _note_turn(self, caller_text: str, line: str) -> str:
        self.history += [{"role": "user", "content": caller_text}, {"role": "assistant", "content": line}]
        return line

    def _run_hermes(self, caller_text: str, live: bool) -> dict[str, Any]:
        if self.agent is None:
            agents = self.agents
            agent = self._make_agent(live)
            if agents != self.agents:
                raise RuntimeError("the turn was given up while the agent started")
            self.agent = agent
        # Interrupted, Hermes ends the turn after the tool that did it, without another request to Gemini.
        ending = self.state.ending = Ending(self.agent.interrupt) if live else None
        # A question about how coins work brings its reviewed note, for this turn only. Code picks it, not the model.
        notes = explainers.background(caller_text)
        self.agent.ephemeral_system_prompt = f"{SYSTEM_PROMPT}\n\n{notes}" if notes else SYSTEM_PROMPT
        result = dict(self.agent.run_conversation(caller_text, conversation_history=list(self.history) or None))
        if ending and ending.line:
            messages = list(result.get("messages") or [])
            while messages and messages[-1].get("role") == "assistant" and not messages[-1].get("tool_calls"):
                messages.pop()
            messages.append({"role": "assistant", "content": ending.line})
            return {"messages": messages, "final_response": ending.line}
        # Only an answer the model itself finished is spoken. Hermes also writes lines of its own (errors, billing,
        # "max iterations"), and those are for developers.
        if result.get("failed") or not str(result.get("turn_exit_reason")).startswith("text_response"):
            raise RuntimeError(str(result.get("error") or result.get("turn_exit_reason"))[:500])
        return result

    async def _emit_tools(self) -> None:
        events = self.state.tool_events[self._tools_sent :]
        self._tools_sent = len(self.state.tool_events)
        for item in events:
            name = item["name"]
            result = item["result"]
            step = (name, item.get("args"), result.get("allowed"), result.get("reason"))
            again, self._steps = step in self._steps, [*self._steps, step]
            self.log.add(
                self.call_id,
                "tool",
                {
                    "name": name,
                    "args": redact_value(item.get("args") or {}),
                    "result": result,
                    "operator_note": self.policy.operator_note(),
                },
            )
            if again or result.get("quiet"):
                continue  # The model did it and was stopped, and the script did it again: one step to the caller.
            if item.get("switched"):
                await self.transport.send_event({"type": "stage", "stage": "verification"})  # The page puts the last account away.
            await self.transport.send_event(shown.step(name, result))
            if item.get("dropped"):
                await self.transport.send_event({"type": "dropped"})  # A price from before the ID. He looks it up again.
            await self.transport.send_event({"type": "stage", "stage": self.policy.stage})

    async def _from_the_script(self, caller_text: str, before: list[dict[str, Any]]) -> str:
        self._replace_agent()
        self.history = before
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(self._run_hermes, caller_text, False), timeout=TURN_TIMEOUT_SECONDS
            )
            self.history = list(result.get("messages") or self.history)
            return str(result.get("final_response") or FIXED_LINE)
        except Exception as exc:
            self.trace.note("failed", what="the script", error=type(exc).__name__)
            log.warning("the script failed too: %s", type(exc).__name__)
            if self._just_sent():
                return self._note_turn(caller_text, SWAPPED_BUT_LATE if self._was_a_swap() else SENT_BUT_LATE)
            return self._note_turn(caller_text, FIXED_LINE)
        finally:
            self._replace_agent()  # The model answers the next turn again.

    async def _stopped(self, why: str, line: str, was: str) -> None:
        self._replaced("The guard", why, was, line)
        if self.history and self.history[-1].get("role") == "assistant":
            self.history[-1] = {"role": "assistant", "content": line}  # So he doesn't think he said it.
        await self.transport.send_event({"type": "stopped", "text": shown.words(line), "why": shown.stop(why)})

    def _checked(self, text: str) -> tuple[list[str], tuple[str, str] | None]:
        self.guard.new_turn()
        passed, wrong = self.guard.say(re.sub(r"(?<!\w)[*_]+|[*_]+(?!\w)", "", text).strip())  # "*Verified*, Alex."
        if not wrong:
            more, wrong = self.guard.end()
            passed = [*passed, *more]
        if not wrong and any(echoes_prompt(sentence) for sentence in passed):
            wrong = ("read out its own workings", FIXED_LINE)
        return passed, wrong

    async def _speak_checked(self, text: str) -> None:
        passed, wrong = self._checked(text)
        if wrong:
            line = wrong[1] or FIXED_LINE
            await self._stopped(wrong[0], line, text)
            passed = [line]
        if len(passed) > MOST_SENTENCES:
            passed = [*passed[: MOST_SENTENCES - 1], passed[-1]]  # The last one is what he asks.
        passed = passed or [FAIL_LINE]
        for line in [" ".join(passed)] if self.google_voice else passed:
            if self.muted:
                break
            await self._say_line(line, fixed=bool(wrong))
        self.guard.new_turn()

    async def _say_line(self, sentence: str, fixed: bool) -> None:
        if not sentence or self.muted:
            return
        if self.line_turn != self.turn_index:
            self.line, self.sounded = "", 0
        self.line = f"{self.line} {sentence}".strip()
        self.line_turn = self.turn_index
        self.policy.record_agent_speech(sentence)
        self.trace.note("say", line=sentence)
        self.log.add(self.call_id, "turn", {"role": "agent", "text": redact(sentence)})
        await self.transport.send_event({"type": "agent", "text": shown.words(sentence), "fixed": fixed})
        await self._state("speaking")
        if self.google_voice and self.live and not (sentence := await self._speak_live(sentence)):
            return
        if not self.muted:
            if self.live:
                await self._tell_no_voice()
            self._text_only = True
            self.speaking = True
            await self._report_latency()
            await self.transport.send_event({"type": "voice", "text": shown.words(sentence)})

    async def _speak_live(self, line: str) -> str:
        """Gives what of the line wasn't heard: nothing, or what the page shows instead. A voice that breaks off in the middle is asked
        once for the rest, from the sentence it was in."""
        sent, whole = await self._sound(line)
        if not whole and whole_voice.seconds(sent) >= whole_voice.BARELY:
            line = whole_voice.rest_of(sentences(line), whole_voice.seconds(sent))
            log.info("turn %s: his voice broke off after %.1f s, so he says the last %d letters again", self.turn_index, whole_voice.seconds(sent), len(line))
            self.trace.note("broke_off", after=round(whole_voice.seconds(sent), 1))
            _, whole = await self._sound(line)
        return "" if whole else line

    async def _sound(self, line: str) -> tuple[int, bool]:
        """Sends his voice for a line while it's being made. Gives how many bytes went out, and whether that was all there is to hear."""
        sent, began, pieces = 0, 0.0, None
        try:
            greeting, self._greeting = self._greeting, b""
            if greeting and line == HELLO:
                pieces = iter([greeting])
            else:
                self._may_ask = self._may_ask or limits.tts.admit(TTS_MODEL, self.call_id)
                pieces = speak_stream(line, True, kept_only=not self._may_ask)
            while not self.muted:
                # Once he speaks, the next piece may take as long as the page still has something to play, and a second more.
                ahead = whole_voice.seconds(sent) - (time.monotonic() - began) + 1.0
                async with asyncio.timeout(min(VOICE_TIMEOUT_SECONDS, max(1.5, ahead)) if sent else FIRST_SOUND_SECONDS):
                    pcm = await asyncio.to_thread(next, pieces, None)
                if pcm is None:
                    break
                for start in range(0, len(pcm), PIECE_BYTES):
                    if self.muted:
                        break
                    began = began or time.monotonic()
                    self._text_only = False
                    self.speaking = True
                    await self._report_latency()
                    await self.transport.send_audio(pcm[start : start + PIECE_BYTES])
                    sent += len(pcm[start : start + PIECE_BYTES])
                    await asyncio.sleep(0)  # A kept line is all here at once. The other calls get their turn.
        except Exception as exc:
            log.warning("voice failed: %s", type(exc).__name__)
            if backup.gemini_out():
                await self._go_to_backup()
            return sent, self.muted
        finally:
            self.sounded += sent
            with contextlib.suppress(ValueError, AttributeError):  # Still making a piece after a timeout.
                pieces.close()  # Cut off: the next line doesn't wait for the rest of this one.
        return sent, bool(sent) or self.muted

    async def _report_latency(self) -> None:
        if self.latency_armed and self.speech_ended_at is not None:
            now = self.clock()
            latency_ms = round((now - self.speech_ended_at) * 1000, 1)
            self.latency_armed = False
            payload = {"turn": self.turn_index, "latency_ms": latency_ms}
            self.trace.note("latency", ms=latency_ms)
            self.log.add(self.call_id, "latency", payload)
            if latency_ms > 3000 and self.answer_ready_at is not None and self.agent_started_at is not None:
                output = "text_fallback_ms" if self._text_only else "first_audio_ms"
                self.log.add(self.call_id, "timing", {
                    "turn": self.turn_index,
                    "transcription_ms": self.transcription_ms,
                    "agent_ms": round((self.answer_ready_at - self.agent_started_at) * 1000, 1),
                    output: round((now - self.answer_ready_at) * 1000, 1),
                })

    async def _finish_turn(self) -> None:
        self.trace.note("turn_end")
        self.awaiting_played = True
        self.played.clear()  # Before the browser is told, or a quick "played" would be lost.
        await self.transport.send_event({"type": "turn", "turn": self.turn_index})
        await self.transport.send_event({"type": "stage", "stage": self.policy.stage})
        if not self.muted:  # Cut off already: the browser has nothing left to play, and won't say it played it.
            try:
                await asyncio.wait_for(self.played.wait(), timeout=PLAYED_SECONDS + whole_voice.seconds(self.sounded))
            except asyncio.TimeoutError:
                self.muted = True
        heard = not self.muted
        self.awaiting_played = False
        if self.policy.prepared:
            self.policy.mark_readback_played(cut=not heard)
        self.speaking = False
        self.muted = False
        await self._state("listening")
        maybe_yes, self.maybe_yes = self.maybe_yes, False
        if maybe_yes and heard and self.policy.prepared:
            self._start(self._say_fixed(loud.WAS_THAT_A_YES_SWAP if self.policy.prepared.kind in SWAPS else loud.WAS_THAT_A_YES))

    async def _barge_in(self) -> None:
        again, self.muted = self.muted, True
        self.speaking = False
        self.played.set()
        if self.policy.prepared and not self.policy.readback_played:
            self.policy.mark_readback_played(cut=True)
        await self.transport.flush()
        if not again:
            self.trace.note("cut")
            self.log.add(self.call_id, "barge_in", {"turn": self.turn_index})
        await self._state("listening")

    async def _state(self, state: str) -> None:
        await self.transport.send_event({"type": "state", "state": state})
