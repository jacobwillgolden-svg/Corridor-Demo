from __future__ import annotations

from typing import Any, Protocol


class AudioTransport(Protocol):
    """Browser now; a phone transport can be added later without touching CallSession."""

    async def receive(self) -> dict[str, Any] | None: ...

    async def send_audio(self, pcm: bytes) -> None: ...

    async def send_event(self, event: dict[str, Any]) -> None: ...

    async def flush(self) -> None: ...

    async def close(self) -> None: ...
