"""Many calls share one server: a long line, a burst, a slow page or a slow provider is only its own call's business."""

import asyncio
import subprocess
import sys
import time

import pytest

# In a process of its own with a time limit, because a pattern can't be stopped from inside.
_READ = """
import sys
from app import calls, script
state, talk = calls.register_call("long", ""), []
for line in sys.argv[1:]:
    state.record_caller(line)
    talk.append({"role": "user", "content": line})
    said = script.answer({"messages": talk, "tools": []}).get("content") or ""
    talk.append({"role": "assistant", "content": said})
    state.policy.record_agent_speech(said)
print("read")
"""


def _reads(code: str, *lines: str) -> bool:
    from app.config import ROOT

    try:
        done = subprocess.run([sys.executable, "-c", code, *lines], cwd=ROOT / "backend", capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired:
        return False
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout.strip() == "read"


@pytest.mark.parametrize("lines", [
    ("Send 100 dollars", "My name is " + "hundred and yes and thousand and " * 12 + "x"),
    ("swap bitcoin " + "1, " * 40 + "x ether",),
    ("Send 100 dollars to Priya Shah and to Maria Diaz" + " and Ab" * 60 + " x",),
])  # fmt: skip
def test_a_long_line_is_read_in_time(lines):
    assert _reads(_READ, *lines)


@pytest.mark.parametrize("pattern, text", [
    ("session._LISTENING.fullmatch", "mmhmm " * 40 + "what"),
    ("where._ENDS.match", " not aatoday" * 30 + " x"),
])  # fmt: skip
def test_a_long_text_is_matched_in_time(pattern, text):
    module = pattern.split(".")[0]
    assert _reads(f"import sys\nfrom app import {module}\nassert not {pattern}(sys.argv[1])\nprint('read')", text)


@pytest.mark.parametrize("said", ["mm-hmm", "Mmhmm.", "mm hmm, okay", "uh-huh", "mhm, right", "hmm", "Oh, I see. Got it."])
def test_the_sounds_of_listening_are_still_heard(said):
    from app import session

    assert session._LISTENING.fullmatch(said)


@pytest.mark.parametrize("said", ["a hundred and fifty", "yes, it's 250 dollars", "good, and make it 20", "two hundred and five, thank you"])
def test_a_number_with_and_in_it_is_still_only_a_number(said):
    from app import script

    assert script._ONLY_A_NUMBER.fullmatch(said)


class Browser:
    """A page that sends what it is given, one message right after the other."""

    def __init__(self, messages) -> None:
        self.messages, self.sent = list(messages), []

    async def receive(self):
        if self.messages:
            return self.messages.pop(0)
        await asyncio.Event().wait()

    async def send_event(self, event) -> None:
        self.sent.append(event)

    async def send_audio(self, pcm) -> None:
        pass

    async def flush(self) -> None:
        await self.send_event({"type": "flush"})

    async def close(self) -> None:
        pass


def _session(tmp_path, browser, seconds=5):
    from app.db import EventLog
    from app.session import CallSession

    return CallSession(browser, log=EventLog(tmp_path / "calls.db"), call_seconds=seconds)


async def test_a_burst_leaves_the_other_calls_their_turn(tmp_path):
    call = _session(tmp_path, Browser([{"type": "barge_in"}] * 3000))
    longest, last, running = 0.0, time.monotonic(), True

    async def neighbour() -> None:
        nonlocal longest, last
        while running:
            await asyncio.sleep(0)
            longest, last = max(longest, time.monotonic() - last), time.monotonic()

    watching = asyncio.create_task(neighbour())
    await asyncio.sleep(0)
    await asyncio.wait_for(call._from_browser(), 10)  # It ends: no page sends that much.
    running = False
    await watching
    assert longest < 0.5
    assert sum(row["kind"] == "barge_in" for row in call.log.events(call.call_id)) < 5


async def test_a_page_that_catches_up_is_not_cut_off(tmp_path):
    """After half a minute without a line, all the sound of that time comes at once: 40 ms in each message."""
    browser = Browser([{"type": "audio", "pcm": b""}] * 750 + [{"type": "ping"}, {"type": "hangup"}])
    await asyncio.wait_for(_session(tmp_path, browser)._from_browser(), 5)
    assert {"type": "pong"} in browser.sent


class Stuck:
    """A connection whose other end is open and takes nothing more."""

    def __init__(self) -> None:
        self.gone = asyncio.Event()

    async def send_json(self, _event=None) -> None:
        await self.gone.wait()

    send_bytes = close = send_json

    async def receive(self):
        await self.gone.wait()
        return {"type": "websocket.disconnect"}


async def test_a_call_ends_when_its_page_stops_listening(tmp_path, monkeypatch):
    from app.transport import browser

    monkeypatch.setattr(browser, "SEND_SECONDS", 0.2, raising=False)
    line = Stuck()
    running = asyncio.create_task(_session(tmp_path, browser.BrowserAudioTransport(line), seconds=1).run())
    done, _ = await asyncio.wait([running], timeout=5)
    line.gone.set()  # Or the test itself would wait for good.
    await running
    assert done


async def test_the_script_keeps_only_the_latest_requests(_fake_gemini):
    import httpx

    async with httpx.AsyncClient() as client:
        for _ in range(230):
            await client.get(f"http://{_fake_gemini.host}:{_fake_gemini.port}/v1/models")
            await client.post(f"http://{_fake_gemini.host}:{_fake_gemini.port}/nowhere", json={})
    assert len(_fake_gemini.requests) <= 200


async def test_a_slow_rate_provider_holds_up_only_its_own_call(monkeypatch):
    import httpx

    from app import calls, ticker
    from app.market import MarketRates

    def slow(_request):
        time.sleep(1.5)
        return httpx.Response(200, json=[])

    rates = ticker.Ticker(market=MarketRates(transport=httpx.MockTransport(slow), enabled=True))
    monkeypatch.setattr(ticker, "_DEFAULT_TICKER", rates)
    state = calls.register_call("slow", "")
    state.record_caller("Quote 250 dollars to Panama.")
    quoting = asyncio.create_task(asyncio.to_thread(calls.run_payment_tool, "slow", "get_quote", {"destination": "Panama", "amount_usd": 250}))
    await asyncio.sleep(0.3)
    began = time.monotonic()
    calls.replace_agent(state, "slow-over")  # What the end of a call does, on the thread that all calls share.
    waited = time.monotonic() - began
    await quoting
    assert waited < 0.5
