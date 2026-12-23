"""Speech to text while the caller is still speaking, so his words are there about 0.3 s after he stops, not 1.1 s."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import time

from websockets.asyncio.client import ClientConnection, connect
from websockets.protocol import State

from app.config import EARS_SECONDS, EARS_URL, GEMINI_API_KEY, LISTEN_MODEL, STT_VOCABULARY

log = logging.getLogger("corridor.ears")

# Google doesn't promise that the last words come before its "complete", and "Yes. No, wait." must not be read as "Yes."
LATE_SECONDS = 0.15
LATE_YES_SECONDS = 0.4
REOPEN_SECONDS = 4


class Ears:
    """One connection for the whole call. If anything goes wrong the recording is still there, and is sent in one piece."""

    def __init__(self) -> None:
        self._line: ClientConnection | None = None
        self._sound: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._words: asyncio.Task[str] | None = None
        self._before: asyncio.Task[str] | None = None
        self._late = LATE_SECONDS
        self._timeouts = 0
        self._reopening: asyncio.Task[None] | None = None
        self._closed = False
        self._steps: list[tuple[str, float]] = []  # What the line was doing, and since when. For the log.
        self._some = False  # Whether any of his words had come.

    def _at(self, step: str) -> None:
        self._steps.append((step, time.monotonic()))

    def _slow(self) -> str:
        """"connecting 0.3 s, setting up 1.2 s, no words had come": which step was slow, and never what was said."""
        ends = [since for _, since in self._steps[1:]] + [time.monotonic()]
        took = [f"{step} {end - since:.1f} s" for (step, since), end in zip(self._steps, ends)]
        return ", ".join([*took, "some words had come" if self._some else "no words had come"])

    def hear(self, pcm: bytes) -> None:
        if not EARS_URL:
            return
        if self._words is None:
            if self._timeouts >= 2:
                return
            self._sound = asyncio.Queue()
            self._closed = self._some = False
            if self._reopening is None or self._reopening.done():
                self._steps = []
            self._words = asyncio.create_task(self._listen(self._sound, self._before))
        self._sound.put_nowait(pcm)

    async def words(self, may_send_money: bool = False) -> str | None:
        """What he said, now that he has stopped. None when it isn't known, and the recording has to be sent."""
        self._late = LATE_YES_SECONDS if may_send_money else LATE_SECONDS
        words, self._words = self._words, None
        if words is None:
            # After two timeouts use the full recording immediately for one utterance.
            # Once it's complete, try streaming again on the next one.
            self._timeouts = 0
            return None
        self._before = words
        self._sound.put_nowait(None)
        try:
            text = await asyncio.wait_for(words, timeout=EARS_SECONDS)
            self._timeouts = 0
            return text
        except Exception as exc:
            self._timeouts = self._timeouts + 1 if isinstance(exc, TimeoutError) else 0
            log.warning("streaming speech to text failed: %s, %s", type(exc).__name__, self._slow())
            if isinstance(exc, TimeoutError) and not self._closed:  # At once, so the next thing he says doesn't wait for a new line.
                if self._reopening is None or self._reopening.done():
                    self._steps = []
                    self._reopening = asyncio.create_task(self._reopen())
                self._before = self._reopening
            return None

    def forget(self) -> None:
        """It was only a noise, or too long."""
        words, self._words = self._words, None
        if words:
            words.cancel()

    def close(self) -> None:
        self._closed = True
        self.forget()
        if self._reopening:
            self._reopening.cancel()
        self._hang_up()

    def _hang_up(self) -> None:
        line, self._line = self._line, None
        if line:
            line.transport.abort()

    async def _listen(self, sound: asyncio.Queue[bytes | None], before: asyncio.Task[str] | None) -> str:
        if before:
            await asyncio.wait([before])  # One at a time on the line.
        heard = None
        try:
            line = await self._open()
            with contextlib.suppress(TimeoutError):
                while True:  # Whatever still came for the last time he spoke isn't part of this.
                    await asyncio.wait_for(line.recv(), 0.01)
            await line.send(json.dumps({"realtimeInput": {"activityStart": {}}}))
            heard = asyncio.create_task(self._until_final(line))
            self._at("while he spoke")
            while (pcm := await sound.get()) is not None:
                audio = {"data": base64.b64encode(pcm).decode("ascii"), "mimeType": "audio/pcm;rate=16000"}
                await line.send(json.dumps({"realtimeInput": {"audio": audio}}))
            await line.send(json.dumps({"realtimeInput": {"activityEnd": {}}}))
            self._at("waiting for Google")
            return await heard
        except BaseException:
            if heard:
                heard.cancel()
            self._hang_up()  # Or its late words would be taken for the next ones.
            raise

    async def _reopen(self) -> None:
        try:
            async with asyncio.timeout(REOPEN_SECONDS):
                await self._open()
        except BaseException as exc:
            self._hang_up()
            if not isinstance(exc, Exception):
                raise

    async def _open(self) -> ClientConnection:
        if self._line and self._line.state is State.OPEN:
            return self._line
        self._at("connecting")
        self._line = await connect(
            EARS_URL, additional_headers={"x-goog-api-key": GEMINI_API_KEY}, open_timeout=3, close_timeout=1, max_size=2**20
        )
        setup = {
            "model": f"models/{LISTEN_MODEL}",
            "generationConfig": {"responseModalities": ["TEXT"]},
            "inputAudioTranscription": {"languageCodes": ["en-US"], "customVocabulary": STT_VOCABULARY},
            # The browser says when he starts and stops.
            "realtimeInputConfig": {"automaticActivityDetection": {"disabled": True}},
        }
        self._at("setting up")
        await self._line.send(json.dumps({"setup": setup}))
        while "setupComplete" not in json.loads(await self._line.recv()):
            pass
        return self._line

    async def _until_final(self, line: ClientConnection) -> str:
        words, until, now = "", None, asyncio.get_running_loop().time
        while True:
            try:
                message = await asyncio.wait_for(line.recv(), None if until is None else until - now())
            except TimeoutError:
                return words
            said = json.loads(message).get("serverContent") or {}
            words += str((said.get("inputTranscription") or {}).get("text") or "")
            self._some = bool(words)
            if until is None and (said.get("generationComplete") or said.get("turnComplete")):
                until = now() + self._late
