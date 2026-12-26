from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
from collections import deque
from typing import Any

from fastapi import WebSocket

from app.small_sound import squeeze, unfold

log = logging.getLogger("corridor.line")

SEND_SECONDS = 10.0  # For one message to leave. A slow line needs a second or two.
PIECE = 24_000 * 2 // 5  # Bytes: a fifth of a second of his voice. The page plays it as it comes, and used to wait for the whole greeting.
AHEAD_PIECES = 40  # Eight seconds of his voice that the page hasn't confirmed. More would only be in the way when somebody cuts in.
AFTER_SECONDS = 120.0  # A page that comes back after the call has ended still learns how it ended.
KEPT = 1000  # Messages that the page hasn't confirmed. One that says nothing of so many can't come back.
_HUNG_UP = {1000, 1001}  # Our page says goodbye with 1000, and a tab that is closed with 1001. A connection that is just gone comes as 1005.
NOT_NEEDED = 4000  # This connection, and the call goes on. Whoever is closed with a number answers with the same.
_A_KEY = re.compile(r"[\w-]{22,64}", re.ASCII)  # 128 bits at least.
_VOICE = ("pcm", "sound")  # Not sent yet, and as it was sent.

_CALLS: dict[str, "BrowserAudioTransport"] = {}  # By key: the calls a page can come back to.


def _readable(value: Any) -> Any:
    """Text without half characters and control codes, which a database or a screen can choke on."""
    if not isinstance(value, str):
        return value
    return "".join(ch if ch.isprintable() else " " for ch in value.encode("utf-8", "ignore").decode("utf-8"))


class BrowserAudioTransport:
    """Browser microphone and speaker over the FastAPI WebSocket, and over the next one when that breaks.

    Binary frames are 16 kHz PCM in and 24 kHz PCM out. JSON carries start,
    text, speech_end, barge_in, and hangup, plus transcript, stage, and tools.
    `noisy` in speech_end says that it was loud around the caller, and `lost` tells the page that he couldn't make it out.
    `aside` in speech_end: a sound of half a second or less, and he went on over it. `kept`: a yes that was tapped waits on the page until
    he has finished. `record` says how a line of his came through.
    Spoken over him, the page holds his voice and says in speech_end how many seconds he has left (`left`), or 60 if
    the rest of his line isn't there yet. The answer is flush (they have the floor) or carry_on (he goes on).

    A page that can come back starts with a key it has made up, which nobody else knows ({"type": "start", "line": key}). Both ends count
    the messages they take. When the connection breaks, the call waits here, and the page comes on a new one with its key and its
    count: {"type": "again", "line": key, "got": 41}. It hears the count of this end ({"type": "line", "got": 12}), and each sends what
    the other hasn't had. So everything arrives once and in its order, a yes too, and who is calling doesn't have to be checked again.
    With `more` in its "again" the page says {"type": "caught_up"} after the last of what had waited. Until then no money goes out on a
    yes: there may be a "no" behind it. Not counted: start, again, line, ping and pong.

    From a {"type": "small"} on, the sound of whoever sent it is a quarter of the size (small_sound.py). After a {"type": "no_sound"} the
    page wants none. `lost` in it: words that the caller had said in a gap went with it.
    """

    def __init__(self, socket: WebSocket, key: Any = None) -> None:
        self.socket: WebSocket | None = socket  # None while the page is away.
        self.gone = False  # The page has hung up, or it can't come back.
        self.away_since = 0.0
        self._latest = socket
        self._key = key if isinstance(key, str) and _A_KEY.fullmatch(key) and key not in _CALLS else ""
        self._closing = False  # The call is over, and the page gets what is left of it.

        self._inbox: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(256)
        self._taking = asyncio.Lock()  # One message after the other, also while two connections change places.
        self._taken = 0  # Messages from the page.
        self._small_in = False

        self._waiting: deque[tuple[str, Any]] = deque()  # Not sent yet.
        self._unsure: deque[tuple[str, Any]] = deque(maxlen=KEPT)  # Sent, and not confirmed.
        self._sent = 0  # Together with those that are confirmed.
        self._small_out = self._no_sound = False
        self._step = 0
        self._moved = asyncio.Event()  # Something for the writer: a message, a confirmation or the end.

        if self._key:
            _CALLS[self._key] = self
        self._reader = asyncio.create_task(self._read(socket))
        self._writer = asyncio.create_task(self._write(socket))

    @property
    def behind(self) -> bool:
        """The page is away, or some of his voice is still on its way to it."""
        return not self.gone and (self.socket is None or any(kind in _VOICE for kind, _ in (*self._waiting, *self._unsure)))

    # ---- What the call uses ----

    async def receive(self) -> dict[str, Any] | None:
        if self.gone and self._inbox.empty():
            return None
        said = await self._inbox.get()
        if said and isinstance(said.get("pcm"), bytes) and said.pop("small"):  # Here and not before, so that it counts against what a page may send.
            said["pcm"] = unfold(said["pcm"])
        return said

    async def send_audio(self, pcm: bytes) -> None:
        for start in range(0, 0 if self._no_sound else len(pcm), PIECE):
            self._send("pcm", pcm[start : start + PIECE])

    async def send_event(self, event: dict[str, Any]) -> None:
        self._send("pong" if event.get("type") == "pong" else "event", event)

    async def flush(self) -> None:
        self._drop_sound()  # He was cut off.
        await self.send_event({"type": "flush"})

    def _drop_sound(self) -> None:
        self._waiting = deque(one for one in self._waiting if one[0] not in _VOICE)

    async def close(self) -> None:
        """The call is over. The page gets the rest of it first, now or when it comes back."""
        self._closing = True
        self._moved.set()
        while not self._inbox.empty():  # Nobody reads it any more, and a message mustn't wait for that.
            self._inbox.get_nowait()
        if self.socket is not None:
            await asyncio.wait({self._writer}, timeout=SEND_SECONDS)
        if self.gone or not self._key:
            self._forget()
        else:
            asyncio.get_running_loop().call_later(AFTER_SECONDS, self._forget)

    # ---- The page comes back ----

    async def pick_up(self, socket: WebSocket, got: Any, more: bool = False) -> bool:
        """The page is here again and has had `got` messages. Runs until this connection ends too. False: it can't go on from there."""
        if self.gone or not isinstance(got, int) or not self._sent - len(self._unsure) <= got <= self._sent:
            return False
        old, self.socket, self._latest = self.socket, None, socket
        self._writer.cancel()  # It may hang on the old connection.
        if old is not None:
            _shut_soon(old)
        self._confirm(got)
        async with self._taking:  # A message that is being taken counts.
            taken = self._taken
        with contextlib.suppress(Exception):
            async with asyncio.timeout(SEND_SECONDS):
                await socket.send_json({"type": "line", "got": taken})
        if self._latest is not socket or self.gone:
            return True  # It came back once more meanwhile.
        gone_for = round(time.monotonic() - self.away_since, 1) if self.away_since else 0.0
        log.info("a page came back after %.1f s", gone_for)
        self._sent -= len(self._unsure)
        self._waiting.extendleft(reversed(self._unsure))
        self._unsure.clear()
        self.socket, self.away_since = socket, 0.0
        self._writer = asyncio.create_task(self._write(socket))
        if not self._closing:
            await self._inbox.put({"type": "came_back", "seconds": gone_for, "more": more})
        await self._read(socket)
        return True

    def _confirm(self, got: Any) -> None:
        if isinstance(got, int):
            for _ in range(min(len(self._unsure), got - (self._sent - len(self._unsure)))):
                self._unsure.popleft()
            self._moved.set()

    # ---- Reading ----

    async def _read(self, socket: WebSocket) -> None:
        while True:
            try:
                message = await socket.receive()
            except Exception:
                message = {"type": "websocket.disconnect"}
            async with self._taking:
                if socket is not self._latest:
                    return  # The page is on another connection. What this one was too late for comes there again.
                if message.get("type") == "websocket.disconnect":
                    return self._lost(socket, hung_up=message.get("code") in _HUNG_UP)
                said = self._understood(message)
                if said.get("type") == "ping":
                    self._confirm(said.get("got"))
                else:
                    self._taken += 1
                if said.get("type") == "small" and not self._small_in:
                    self._small_in = True
                    self._send("small", {"type": "small"})
                if said.get("type") == "no_sound":
                    self._no_sound = True
                    self._drop_sound()
                if not self._closing:
                    await self._inbox.put(said)

    def _understood(self, message: dict[str, Any]) -> dict[str, Any]:
        if message.get("bytes") is not None:
            return {"type": "audio", "pcm": message["bytes"], "small": self._small_in}
        text = message.get("text")
        if not text:
            return {"type": "noop"}
        try:
            payload = json.loads(text)
        except (ValueError, RecursionError):
            return {"type": "noop"}
        if not isinstance(payload, dict) or payload.get("type") == "came_back":  # That's for us to say.
            return {"type": "noop"}
        return {key: _readable(value) for key, value in payload.items()}

    # ---- Writing ----

    def _send(self, kind: str, what: Any) -> None:
        if self.gone or self._closing:
            return
        if kind == "pong":
            self._waiting.appendleft((kind, what))  # It says how long the way is, so it doesn't wait behind his voice.
        else:
            self._waiting.append((kind, what))
        self._moved.set()

    async def _write(self, socket: WebSocket) -> None:
        while self.socket is socket:
            if not self._waiting and self._closing:
                return await _shut(socket)
            if not self._waiting or self._enough_ahead():
                self._moved.clear()
                await self._moved.wait()
                continue
            kind, what = self._waiting.popleft()
            if kind == "small":
                self._small_out = True
            elif kind == "pong" and self._key:
                what = {**what, "got": self._taken}
            elif kind == "pcm":
                if self._small_out:
                    what, self._step = squeeze(what, self._step)
                kind = "sound"
            if self._key and kind != "pong":
                self._sent += 1
                self._unsure.append((kind, what))
            try:
                async with asyncio.timeout(SEND_SECONDS):
                    await (socket.send_bytes(what) if kind == "sound" else socket.send_json(what))
            except Exception:  # A call goes on only while its page takes what it is sent, or comes back for it.
                self._lost(socket)
                return await _shut(socket, NOT_NEEDED)

    def _enough_ahead(self) -> bool:
        """His voice waits while that much of it is on its way. What a page can come back for stays small by this too."""
        return self._waiting[0][0] in _VOICE and sum(kind == "sound" for kind, _ in self._unsure) >= AHEAD_PIECES

    # ---- How it ends ----

    def hang_up(self) -> None:
        if self.gone:
            return
        self.gone = True
        if self.socket is not None:
            _shut_soon(self.socket)
            self.socket = None
        _CALLS.pop(self._key, None)
        self._moved.set()
        with contextlib.suppress(asyncio.QueueFull):  # A full one is read to its end, and then `gone` counts.
            self._inbox.put_nowait(None)

    def _lost(self, socket: WebSocket, hung_up: bool = False) -> None:
        if self.socket is socket:
            self.socket, self.away_since = None, time.monotonic()
            self._moved.set()
        if hung_up or not self._key:
            self.hang_up()

    def _forget(self) -> None:
        self.hang_up()
        self._reader.cancel()
        self._writer.cancel()


async def _shut(socket: WebSocket, code: int = 1000) -> None:
    """A connection that takes nothing more may not take this either."""
    with contextlib.suppress(Exception):
        async with asyncio.timeout(SEND_SECONDS):
            await socket.close(code)


_SHUTTING: set[asyncio.Task] = set()  # Kept here, or they could be cleared away halfway.


def _shut_soon(socket: WebSocket) -> None:
    task = asyncio.create_task(_shut(socket))
    _SHUTTING.add(task)
    task.add_done_callback(_SHUTTING.discard)


async def come_back(socket: WebSocket, said: dict[str, Any]) -> None:
    """A page whose connection broke is here on a new one."""
    call = _CALLS.get(str(said.get("line") or ""))
    if call is None or not await call.pick_up(socket, said.get("got"), said.get("more") is True):
        with contextlib.suppress(Exception):
            await socket.send_json({"type": "gone"})
    await _shut(socket)


def hang_up(key: Any) -> None:
    """The call a page had before the one it begins now. Only that page knows its key."""
    if call := _CALLS.get(str(key or "")):
        call.hang_up()
