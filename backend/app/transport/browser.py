from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from .small_sound import SmallSound

SEND_SECONDS = 10.0  # For one message to leave. A slow line needs a second or two.


def _readable(value: Any) -> Any:
    """Text without half characters and control codes, which a database or a screen can choke on."""
    if not isinstance(value, str):
        return value
    return "".join(ch if ch.isprintable() else " " for ch in value.encode("utf-8", "ignore").decode("utf-8"))


class BrowserAudioTransport:
    """Browser microphone and speaker over the FastAPI WebSocket.

    Binary frames are 16 kHz PCM in and 24 kHz PCM out. JSON carries start,
    text, speech_end, barge_in, and hangup, plus transcript, stage, and tools.
    Spoken over him, the page holds his voice and says in speech_end how many seconds he has left (`left`), or 60 if
    the rest of his line isn't there yet. The answer is flush (they have the floor) or carry_on (he goes on).
    `noisy` in speech_end says that it was loud around the caller. `lost` tells the page that he couldn't make it out.
    `aside` in speech_end: a sound of half a second or less, and he went on speaking over it. `record` says how a line of his came through.
    """

    def __init__(self, socket: WebSocket, small: bool = False) -> None:
        self.socket = socket
        self.gone = False  # It stopped taking messages.
        self._small = SmallSound() if small else None  # For a page that has asked for it.

    async def receive(self) -> dict[str, Any] | None:
        if self.gone:
            return None
        try:
            message = await self.socket.receive()
        except WebSocketDisconnect:
            return None
        if message.get("type") == "websocket.disconnect":
            return None
        if message.get("bytes") is not None:
            return {"type": "audio", "pcm": message["bytes"]}
        text = message.get("text")
        if not text:
            return {"type": "noop"}
        try:
            payload = json.loads(text)
        except (ValueError, RecursionError):
            return {"type": "noop"}
        if not isinstance(payload, dict):
            return {"type": "noop"}
        return {key: _readable(value) for key, value in payload.items()}

    async def _send(self, what: Awaitable[None]) -> None:
        """A call goes on only while its page takes what it is sent."""
        try:
            async with asyncio.timeout(SEND_SECONDS):
                await what
        except TimeoutError:
            self.gone = True
        except Exception:
            pass

    async def send_audio(self, pcm: bytes) -> None:
        if not self.gone:
            await self._send(self.socket.send_bytes(self._small.pack(pcm) if self._small else pcm))

    async def send_event(self, event: dict[str, Any]) -> None:
        if self._small and event.get("type") == "ready":
            event = {**event, "sound": "small"}
        if not self.gone:
            await self._send(self.socket.send_json(event))

    async def flush(self) -> None:
        await self.send_event({"type": "flush"})

    async def close(self) -> None:
        if not self.gone:
            await self._send(self.socket.close())
