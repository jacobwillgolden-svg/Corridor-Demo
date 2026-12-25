import asyncio
from unittest.mock import AsyncMock

import pytest

from app.config import GOODBYE

from app.db import EventLog
from app.session import CallSession


class MemoryTransport:
    def __init__(self) -> None:
        self.inbox: asyncio.Queue = asyncio.Queue()
        self.events: list = []
        self.audio: list[bytes] = []
        self.flushed = 0

    async def receive(self):
        return await self.inbox.get()

    async def send_audio(self, pcm: bytes) -> None:
        self.audio.append(pcm)

    async def send_event(self, event: dict) -> None:
        self.events.append(event)
        if event.get("type") == "turn":
            await self.inbox.put({"type": "played"})

    async def flush(self) -> None:
        self.flushed += 1
        self.events.append({"type": "flush"})

    async def close(self) -> None:
        return None


async def _wait(transport: MemoryTransport, kind: str, timeout: float = 20.0):
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        for event in transport.events:
            if isinstance(event, dict) and event.get("type") == kind:
                return event
            if kind == "speaking" and isinstance(event, dict) and event.get("type") == "state" and event.get("state") == "speaking":
                return event
        await asyncio.sleep(0.02)
    raise AssertionError(f"missing {kind}: {transport.events}")


@pytest.mark.parametrize("caller, previous, expected", [
    ("Actually, can I send", "Anything else?", "What would you like to do?"),
    ("No, can I send", "Anything else?", "What would you like to do?"),
    ("No.", "Shall I send it?", "What would you like to do?"),
    ("No.", "Anything else?", GOODBYE),
    ("No thanks.", "Anything else?", GOODBYE),
    ("Thanks, goodbye!", "How much?", GOODBYE),
])
async def test_goodbye_requires_a_signoff(tmp_path, caller, previous, expected):
    session = CallSession(MemoryTransport(), log=EventLog(tmp_path / "c.db"))
    session.line = previous
    session.history = [{"role": "assistant", "content": GOODBYE}]
    session._answer = AsyncMock(return_value=GOODBYE)
    session._speak_checked = AsyncMock()
    session._finish_turn = AsyncMock()
    await session._agent_turn(caller, record=True)
    session._speak_checked.assert_awaited_once_with(expected)
    assert session.history[-1]["content"] == expected


async def test_slow_audio_turn_logs_stage_times_only_on_the_server(tmp_path, monkeypatch):
    now = 10.0
    session = CallSession(MemoryTransport(), log=EventLog(tmp_path / "c.db"), clock=lambda: now)

    async def words(**kwargs):
        nonlocal now
        now += 0.5
        return "Hello"

    async def answer(text):
        nonlocal now
        now += 2.5
        return "Who's calling?"

    def speak(text, live=False, **kwargs):
        nonlocal now
        now += 0.25
        yield b"\1\0" * 2400

    monkeypatch.setattr(session.ears, "words", words)
    monkeypatch.setattr(session, "_answer", answer)
    monkeypatch.setattr("app.session.speak_stream", speak)
    session.live = session.google_voice = True
    session._finish_turn = AsyncMock()
    session.pcm_buf.extend(bytes(4000))
    await session._speech_ended_audio()
    await session._caller_text("Hello")
    timings = [e["payload"] for e in session.log.events(session.call_id) if e["kind"] == "timing"]
    assert timings == [{"turn": 1, "transcription_ms": 500, "agent_ms": 2500, "first_audio_ms": 250}]
    assert not any(e["type"] == "timing" for e in session.transport.events)


async def test_text_call_records_latency_and_transcript(tmp_path):
    transport = MemoryTransport()
    session = CallSession(
        transport,
        log=EventLog(tmp_path / "c.db"),
        call_seconds=25,
    )
    task = asyncio.create_task(session.run())
    await _wait(transport, "ready")
    await _wait(transport, "turn")
    await transport.inbox.put({"type": "text", "text": "CUST-1001 last four 4412"})
    await _wait(transport, "tool")
    assert not any(event["type"] == "latency" for event in transport.events)
    await transport.inbox.put({"type": "hangup"})
    await asyncio.wait_for(task, timeout=20)
    kinds = [event["kind"] for event in session.log.events(session.call_id)]
    assert "latency" in kinds
    assert "turn" in kinds


async def test_barge_in_flushes_playback(tmp_path):
    transport = MemoryTransport()
    session = CallSession(
        transport,
        log=EventLog(tmp_path / "c.db"),
        call_seconds=25,
    )
    task = asyncio.create_task(session.run())
    await _wait(transport, "ready")
    await _wait(transport, "speaking")
    session.speaking = True
    await transport.inbox.put({"type": "barge_in"})
    deadline = asyncio.get_event_loop().time() + 2
    while asyncio.get_event_loop().time() < deadline and transport.flushed < 1:
        await asyncio.sleep(0.02)
    assert transport.flushed >= 1
    await transport.inbox.put({"type": "hangup"})
    await asyncio.wait_for(task, timeout=20)


async def test_a_page_that_went_quiet_hears_that_the_line_dropped(tmp_path, monkeypatch):
    """A phone that was locked for a minute: the call was gone, and the page came back without a word about it."""
    monkeypatch.setattr("app.session.QUIET_SECONDS", 0.5)
    transport = MemoryTransport()
    session = CallSession(transport, log=EventLog(tmp_path / "c.db"), call_seconds=25)
    await asyncio.wait_for(session.run(), timeout=20)
    assert transport.events[-1] == {"type": "ended", "why": "line"}
