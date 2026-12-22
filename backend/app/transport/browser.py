from __future__ import annotations

import json
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect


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
    """

    def __init__(self, socket: WebSocket) -> None:
        self.socket = socket

    async def receive(self) -> dict[str, Any] | None:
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

    async def send_audio(self, pcm: bytes) -> None:
        try:
            await self.socket.send_bytes(pcm)
        except Exception:
            pass

    async def send_event(self, event: dict[str, Any]) -> None:
        try:
            await self.socket.send_json(event)
        except Exception:
            pass

    async def flush(self) -> None:
        await self.send_event({"type": "flush"})

    async def close(self) -> None:
        try:
            await self.socket.close()
        except Exception:
            pass
