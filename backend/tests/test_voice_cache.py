"""Test speech caching and call admission with a local stream."""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from app import backup, gemini, limits
from app.config import HELLO, TTS_MODEL
from app.session import CallSession
from tests.test_session import MemoryTransport


@pytest.fixture
def desk(monkeypatch):
    backup.reset_for_tests()
    monkeypatch.setattr(gemini, "use_fake_for", lambda live: False)
    monkeypatch.setattr(gemini, "_spoken", OrderedDict())
    monkeypatch.setattr(gemini, "_resting", {})
    monkeypatch.setattr(gemini, "_post", lambda *args: pytest.fail("unexpected HTTP request"))
    monkeypatch.setattr(gemini, "_stream_pcm", lambda line, live, model: iter([model.encode()]))
    monkeypatch.setattr(gemini.whole_voice, "whole", lambda line, sound: True)  # A sound is only a word here.
    call = CallSession(MemoryTransport())
    call.live = True
    call.log.start_call(call.call_id, "gemini", "test")
    yield call
    call.log.close()
    backup.reset_for_tests()

@pytest.mark.parametrize("cached", [True, False])
async def test_new_greeting_or_probe_cannot_use_an_active_calls_last_slot(desk, cached):
    assert limits.tts.admit(TTS_MODEL, "active")
    for _ in range(limits.tts.MINUTE - 2):
        assert limits.tts.take(TTS_MODEL)
    if cached:
        gemini._spoken[HELLO] = b"cached"
    await desk._choose_voice()
    assert desk.google_voice is cached, "a greeting made before takes no slot"
    assert limits.tts.take(TTS_MODEL) and limits.tts.take(TTS_MODEL)
    assert not limits.tts.take(TTS_MODEL)


def test_warmup_retry_preserves_daily_headroom(desk, monkeypatch):
    monkeypatch.setattr(limits.tts, "DAILY", limits.tts.HEADROOM + 1)
    asked = []

    def stream(line, live, model):
        asked.append(model)
        raise RuntimeError("connection closed")

    monkeypatch.setattr(gemini, "_stream_pcm", stream)
    gemini.warm_up()
    gemini.warm_up()
    assert asked == [TTS_MODEL]
    assert limits.tts.admit(TTS_MODEL, "call")
    assert all(limits.tts.take(TTS_MODEL) for _ in range(limits.tts.HEADROOM))
    assert not limits.tts.take(TTS_MODEL)


@pytest.mark.parametrize("cut", [False, True])
def test_identical_lines_share_only_complete_audio(desk, monkeypatch, cut):
    asked = []
    started = Event()

    def stream(line, live, model):
        asked.append(model)
        yield b"one"
        yield b"two"

    def second():
        started.set()
        return b"".join(gemini.speak_stream("Same line.", True))

    monkeypatch.setattr(gemini, "_stream_pcm", stream)
    first = gemini.speak_stream("Same  line.", True)
    assert next(first) == b"one"
    with ThreadPoolExecutor(1) as pool:
        result = pool.submit(second)
        assert started.wait(2)
        if cut:
            first.close()
        else:
            assert list(first) == [b"two"]
        assert result.result(timeout=2) == b"onetwo"
    assert asked == ([TTS_MODEL, TTS_MODEL] if cut else [TTS_MODEL])
    assert "Same line." not in gemini._lines
