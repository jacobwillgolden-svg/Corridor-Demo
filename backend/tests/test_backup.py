"""Gemini running out of money, or going down, in the middle of a call. The caller must never see a failure."""

import asyncio
from collections import OrderedDict
import json
import re
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

import app.main  # noqa: F401  Loaded before any test, or it asks the stand-in for the greeting in the middle of one.
from app import backup, shown
from app.config import CANT_HEAR, FAKE_MODEL_PORT, MISHEARD
from app.fake_gemini import start_fake
from app.gemini import speak
from app.limits import reset_for_tests
from app.session import CallSession
from tests.test_session import MemoryTransport

BROKE = (429, "Your prepayment credits are depleted. Please go to AI Studio to manage your project and billing.")
UGLY = re.compile(r"credit|billing|quota|AI Studio|http|429|500|error|gemini|hermes|traceback|_|\{", re.IGNORECASE)


@pytest.fixture
def google(monkeypatch):
    """A Google that passes requests on to our stand-in until `fail` is set."""

    class Google(BaseHTTPRequestHandler):
        fail = None
        hits = 0

        def log_message(self, *_args):
            return

        def do_GET(self):
            self._send(404, b"{}")

        def do_POST(self):
            Google.hits += 1
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if Google.fail:
                status, message = Google.fail
                self._send(status, json.dumps({"error": {"code": status, "message": message}}).encode())
                return
            path = self.path.replace("/v1beta/openai", "/v1").replace("streamGenerateContent?alt=sse", "generateContent")
            request = urllib.request.Request(f"http://127.0.0.1:{FAKE_MODEL_PORT}{path}", body)
            try:
                with urllib.request.urlopen(request) as found:
                    data, kind = found.read(), found.headers.get("Content-Type")
            except urllib.error.HTTPError as exc:
                self._send(exc.code, exc.read())
                return
            if "streamGenerate" in self.path:
                data, kind = b"data: " + data + b"\n\n", "text/event-stream"
            self._send(200, data, kind)

        def _send(self, status, data, kind="application/json"):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    start_fake().reset()
    monkeypatch.setattr("app.gemini._spoken", OrderedDict())
    monkeypatch.setattr("app.gemini._resting", {})
    monkeypatch.setattr("app.gemini._worked_at", float("-inf"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), Google)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setattr("app.config.FORCE_FAKE_MODEL", False)
    for place in ("app.config", "app.gemini", "app.hermes_runtime"):
        monkeypatch.setattr(f"{place}.GEMINI_API_KEY", "dummy-key-not-real")
    for place in ("app.config", "app.gemini"):
        monkeypatch.setattr(f"{place}.GEMINI_HTTP_BASE", base)
    backup.reset_for_tests()
    reset_for_tests()
    yield Google
    backup.reset_for_tests()
    reset_for_tests()
    start_fake().reset()
    server.shutdown()


class Caller:
    def __init__(self, live=True):
        self.transport = MemoryTransport()
        self.session = CallSession(self.transport, call_seconds=60)
        self.task = asyncio.create_task(self.session.run(live=live))
        self.turns = 0

    def seen(self, kind):
        return [e for e in self.transport.events if isinstance(e, dict) and e.get("type") == kind]

    async def turn(self, *messages):
        for message in messages:
            await self.transport.inbox.put(message)
        self.turns += 1
        until = time.monotonic() + 25
        while len(self.seen("turn")) < self.turns:
            assert time.monotonic() < until, self.transport.events
            await asyncio.sleep(0.02)
        await self.transport.inbox.put({"type": "played"})
        await asyncio.sleep(0.05)

    async def says(self, text):
        await self.turn({"type": "text", "text": text})

    async def hang_up(self):
        await self.transport.inbox.put({"type": "hangup"})
        await asyncio.wait_for(self.task, timeout=10)
        shown_text = [e for e in self.transport.events if isinstance(e, dict) and e.get("type") in {"agent", "voice", "stopped", "you"}]
        for event in shown_text:
            assert not UGLY.search(event["text"]), event
        assert not self.seen("error")


async def test_money_runs_out_and_the_transfer_still_goes_through(google):
    caller = Caller()
    await caller.turn()
    assert caller.seen("ready")[0]["live"] is True
    await caller.says("My customer id is CUST-1001 and the last four is 4412.")
    google.fail = BROKE
    started = time.monotonic()
    await caller.says("Quote 250 dollars to Panama for Maria Gonzalez.")
    assert time.monotonic() - started < 8
    assert caller.seen("mode") == [{"type": "mode", "mode": "backup"}]
    assert "$250" in caller.seen("voice")[-1]["text"]
    hits = google.hits
    await caller.says("Yes, send it.")
    assert google.hits == hits, "the backup must not go on asking Google"
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


async def test_money_runs_out_while_he_listens(google):
    caller = Caller()
    await caller.turn()
    google.fail = BROKE
    await caller.turn({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end"})
    assert caller.seen("agent")[-2]["text"] + " " + caller.seen("agent")[-1]["text"] == CANT_HEAR or (
        caller.seen("agent")[-1]["text"] == CANT_HEAR
    )
    assert caller.seen("mode")
    await caller.hang_up()


async def test_money_runs_out_before_he_speaks(google):
    google.fail = BROKE
    caller = Caller()
    await caller.turn()
    await caller.says("My customer id is CUST-1001 and the last four is 4412.")
    assert caller.seen("agent")[-2]["text"] == "Thank you."
    assert caller.seen("mode"), "found out before his first word, so one voice says all of it"
    hits = google.hits
    await caller.says("Quote 250 dollars to Panama for Maria Gonzalez.")
    assert caller.seen("agent")[-1]["text"] == "Shall I send it?" and google.hits == hits
    await caller.hang_up()


async def test_silence_is_misheard_and_stays_live(google):
    start_fake().transcript = ""
    caller = Caller()
    await caller.turn()
    await caller.turn({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end"})
    assert caller.seen("agent")[-1]["text"] == MISHEARD
    assert not caller.seen("mode")
    await caller.hang_up()


async def test_voice_that_breaks_off_is_shown_in_full(google, monkeypatch):
    def half(text, live=False, preferred="", **kwargs):
        yield speak(text, live)
        if "Please confirm" in text:
            raise RuntimeError("broke off")

    monkeypatch.setattr("app.session.speak_stream", half)
    caller = Caller()
    await caller.turn()
    await caller.says("My customer id is CUST-1001 and the last four is 4412.")
    await caller.says("Quote 250 dollars to Panama for Maria Gonzalez.")
    assert [e["text"] for e in caller.seen("voice")] == [
        "I compared three ways to do this, and picked the most reliable. "
        "Please confirm: send $250 to Maria Gonzalez in Panama, the fee is $2.40, and they receive 250 balboas. "
        "Shall I send it?",
    ]
    await caller.hang_up()


def test_a_call_still_starts_when_the_money_is_gone(google, monkeypatch):
    from app.main import create_app

    backup.failed("429 quota")
    with TestClient(create_app()).websocket_connect("/ws/call") as socket:
        socket.send_json({"type": "start"})
        while (event := socket.receive_json())["type"] != "ready":
            pass
        assert event["mode"] == "backup" and event["live"] is False
        socket.send_json({"type": "hangup"})
    assert google.hits == 0


def test_steps_and_stops_never_show_their_raw_reason():
    event = shown.step("verify_caller", {"allowed": False, "reason": "sanctions hold", "kyc_status": "x", "stage": "y"})
    assert event["reason"] == "Our code refused this step."
    assert set(event["result"]) == {"allowed", "needs_person", "idempotent"}
    assert shown.stop("said 400, which does not match the send amount on this call") == dict(shown._STOPS)["send amount"]
    assert shown.stop("KeyError: 'x'") == shown._STOPPED


def test_only_the_built_page_is_served(tmp_path, monkeypatch):
    from app import main

    (tmp_path / "dist" / "assets").mkdir(parents=True)
    (tmp_path / "dist" / "index.html").write_text("<p>page</p>")
    (tmp_path / "dist" / "assets" / "a.js").write_text("1")
    (tmp_path / "secret.txt").write_text("secret")
    monkeypatch.setattr(main, "FRONTEND_DIST", tmp_path / "dist")
    client = TestClient(main.create_app())
    assert client.get("/").text == "<p>page</p>"
    assert client.get("/assets/a.js").status_code == 200
    outside = (tmp_path / "secret.txt").as_posix()
    for path in ("/%2e%2e/secret.txt", "/..%2fsecret.txt", "/..%5csecret.txt", f"/{outside}", f"//{outside}", "/openapi.json"):
        found = client.get(path)
        assert found.status_code == 404 and found.text == "Nothing here.\n", path
    assert client.get("/").headers["content-security-policy"]
    assert client.post("/").text == "Nothing here.\n"


def test_models_go_out_small_and_whole(tmp_path, monkeypatch):
    from app import main

    (tmp_path / "dist" / "assets").mkdir(parents=True)
    (tmp_path / "dist" / "index.html").write_text("page")
    (tmp_path / "dist" / "assets" / "globe.glb").write_bytes(b"glTF" * 5000)
    monkeypatch.setattr(main, "FRONTEND_DIST", tmp_path / "dist")
    client = TestClient(main.create_app())
    for _ in range(100):  # The squeezing runs beside the start.
        small = client.get("/assets/globe.glb", headers={"Accept-Encoding": "gzip"})
        assert small.content == b"glTF" * 5000, "whole, squeezed or not"
        if "content-encoding" in small.headers:
            break
        time.sleep(0.05)
    assert small.headers["content-encoding"] == "gzip" and int(small.headers["content-length"]) < 1000
    assert small.content == b"glTF" * 5000 and small.headers["content-type"] == "model/gltf-binary"
    assert "immutable" in small.headers["cache-control"]
    plain = client.get("/assets/globe.glb", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.content == small.content
    assert client.get("/any/page", headers={"Accept-Encoding": "gzip"}).text == "page"
    assert "'wasm-unsafe-eval'" in small.headers["content-security-policy"], "the models' decoder is WebAssembly"


async def test_one_slow_answer_does_not_end_live(google, monkeypatch):
    caller = Caller()
    await caller.turn()
    google.fail = (503, "The model is overloaded. Please try again later.")
    started = time.monotonic()
    await caller.says("Send money to Panama")
    print("gave up after", round(time.monotonic() - started, 1))
    google.fail = None
    assert "customer ID" in caller.seen("agent")[-1]["text"]
    assert not caller.seen("mode")
    hits = google.hits
    await caller.says("Quote 250 dollars to Panama for Maria Gonzalez.")
    assert google.hits > hits, "the model is asked again on the next turn"
    await caller.hang_up()


async def test_google_down_ends_live_after_a_few_misses(google):
    caller = Caller()
    await caller.turn()
    google.fail = (503, "The model is overloaded.")
    for _ in range(3):
        await caller.says("Send money to Panama")
    assert len(caller.seen("mode")) == 1
    await caller.hang_up()


async def test_a_flood_of_messages_is_dropped(google, monkeypatch):
    monkeypatch.setattr("app.session.MAX_TURNS", 3)
    caller = Caller()
    await caller.turn()
    for _ in range(50):
        await caller.transport.inbox.put({"type": "text", "text": "hello"})
    await asyncio.sleep(3)
    assert len(caller.seen("you")) <= 3
    await caller.hang_up()


async def test_cutting_him_off_never_leaves_silence(google, monkeypatch):
    """The browser doesn't send "played" for an answer the caller cut off, so nothing may wait for it."""

    def slow(text, live=False, preferred="", **kwargs):
        for _ in range(20):
            time.sleep(0.05)
            yield b"\x00\x10" * 400

    monkeypatch.setattr("app.session.speak_stream", slow)
    transport = MemoryTransport()
    transport.send_event = _without_played(transport)
    session = CallSession(transport, call_seconds=60)
    task = asyncio.create_task(session.run(live=True))
    while not transport.audio:
        await asyncio.sleep(0.02)
    started = time.monotonic()
    await transport.inbox.put({"type": "barge_in"})
    await transport.inbox.put({"type": "text", "text": "hello"})
    while not any(e.get("type") == "you" for e in transport.events):
        await asyncio.sleep(0.02)
        assert time.monotonic() - started < 5
    await transport.inbox.put({"type": "hangup"})
    await asyncio.wait_for(task, timeout=10)


def _without_played(transport):
    async def send_event(event):
        transport.events.append(event)

    return send_event


async def test_a_turn_that_breaks_is_still_answered(google, monkeypatch):
    caller = Caller(live=False)
    await caller.turn()
    monkeypatch.setattr(caller.session.state, "record_caller", lambda text: 1 / 0)
    await caller.says("hello")
    assert caller.seen("agent")[-1]["text"] == MISHEARD
    await caller.hang_up()


def test_odd_characters_from_a_browser_are_dropped():
    from app.transport.browser import _readable

    assert _readable("\ud800 hi\x00\u202e there") == " hi   there"
    assert _readable("José 250 \u2019") == "José 250 \u2019"
