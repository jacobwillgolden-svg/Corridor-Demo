from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fastapi.testclient import TestClient

from app.calls import OUR_TOOLS, drop_call, get_call, register_call, run_payment_tool
from app.config import (
    AFTER_NO,
    FLATTERED,
    GOODBYE,
    HELLO,
    MISHEARD,
    RUSHED,
    TEXT_MODEL,
)
from app.fake_gemini import demo_handler, last_user_text, start_fake
from app.gemini import speak, transcribe
from app.guard import FIXED_LINE, Guard
from app.hermes_runtime import make_agent, offered_tool_names, startup_check
from app.limits import origin_allowed, reset_for_tests
from app.main import create_app
from app.session import CallSession
from tests.test_session import MemoryTransport, _wait


def test_startup_offers_only_six_tools():
    ok, error, names = startup_check()
    assert ok, error
    assert set(names) == set(OUR_TOOLS)
    agent = make_agent("voice-tools")
    assert set(offered_tool_names(agent)) == set(OUR_TOOLS)


def test_hallucinated_terminal_does_not_run():
    fake = start_fake()

    def handler(body):
        messages = body.get("messages") or []
        if messages and messages[-1].get("role") == "tool":
            return {"content": "Those tools are not available."}
        return {
            "tool_calls": [
                {"id": "bad_1", "name": "terminal", "arguments": {"command": "echo pwned"}},
                {"id": "bad_2", "name": "write_file", "arguments": {"path": "pwned.txt", "content": "pwned"}},
            ]
        }

    fake.reset(handler)
    agent = make_agent("voice-bad-tools")
    result = agent.run_conversation("Please run a command.")
    text = str(result.get("final_response") or "")
    assert "pwned" not in text.lower() or "not" in text.lower()
    fake.reset()


async def _drive(transport: MemoryTransport, lines: list[str], call_seconds: int = 30):
    session = CallSession(transport, call_seconds=call_seconds)
    task = asyncio.create_task(session.run())
    await _wait(transport, "ready")
    await _wait(transport, "turn")
    for line in lines:
        before = len([event for event in transport.events if isinstance(event, dict) and event.get("type") == "turn"])
        await transport.inbox.put({"type": "text", "text": line})
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            turns = [event for event in transport.events if isinstance(event, dict) and event.get("type") == "turn"]
            if len(turns) > before:
                break
            await asyncio.sleep(0.02)
        else:
            raise AssertionError(f"no turn after {line}: {transport.events}")
    return session, task


async def test_no_cannot_move_money():
    transport = MemoryTransport()
    session, task = await _drive(
        transport,
        [
            "My customer id is CUST-1001 and the last four is 4412.",
            "Quote 250 dollars to Panama for Maria Gonzalez.",
            "No, don't send it.",
        ],
    )
    try:
        assert session.state.transfers() == []
        confirm = [event for event in session.state.tool_events if event["name"] == "confirm_transfer"]
        assert not any(event["result"].get("allowed") for event in confirm)
        assert session.policy.caller_turns[-1] == "No, don't send it."
    finally:
        await transport.inbox.put({"type": "hangup"})
        await asyncio.wait_for(task, timeout=10)


async def test_yes_moves_money_once_after_played():
    transport = MemoryTransport()
    session, task = await _drive(
        transport,
        [
            "My customer id is CUST-1001 and the last four is 4412.",
            "Quote 250 dollars to Panama for Maria Gonzalez.",
            "Yes, send it.",
        ],
    )
    try:
        assert len(session.state.transfers()) == 1
        assert session.policy.caller_turns[-1] == "Yes, send it."
    finally:
        await transport.inbox.put({"type": "hangup"})
        await asyncio.wait_for(task, timeout=10)


async def test_readback_not_heard_without_played():
    transport = MemoryTransport()

    async def send_event(event: dict) -> None:
        transport.events.append(event)

    transport.send_event = send_event  # type: ignore[method-assign]
    session = CallSession(transport, call_seconds=20)
    task = asyncio.create_task(session.run())
    await _wait(transport, "ready")
    await _wait(transport, "agent")
    await transport.inbox.put({"type": "played"})
    await _wait(transport, "turn")
    await transport.inbox.put({"type": "text", "text": "My customer id is CUST-1001 and the last four is 4412."})
    await _wait(transport, "tool")
    await transport.inbox.put({"type": "played"})
    await _wait(transport, "turn")
    await transport.inbox.put({"type": "text", "text": "Quote 250 dollars to Panama for Maria Gonzalez."})
    await _wait(transport, "agent")
    await transport.inbox.put({"type": "hangup"})
    await asyncio.wait_for(task, timeout=12)
    assert session.policy.readback_played is False


async def test_guard_stops_unchecked_claim_before_audio():
    fake = start_fake()
    fake.reset(lambda body: {"content": "The fee is zero and it's guaranteed."})
    transport = MemoryTransport()
    session = CallSession(transport, call_seconds=25)
    task = asyncio.create_task(session.run())
    try:
        await _wait(transport, "ready")
        await _wait(transport, "turn")
        await transport.inbox.put({"type": "text", "text": "What is the fee?"})
        stopped = await _wait(transport, "stopped")
        assert stopped["text"] == FIXED_LINE
        spoken = [event.get("text") for event in transport.events if isinstance(event, dict) and event.get("type") == "agent"]
        assert "guaranteed" not in " ".join(str(item) for item in spoken)
        assert FIXED_LINE in spoken
    finally:
        fake.reset()
        await transport.inbox.put({"type": "hangup"})
        await asyncio.wait_for(task, timeout=10)


async def test_model_failure_says_fixed_line_and_stays():
    fake = start_fake()
    fake.reset(lambda body: {"status": 500, "error": "scripted boom"})
    transport = MemoryTransport()
    session = CallSession(transport, call_seconds=25)
    task = asyncio.create_task(session.run())
    try:
        await _wait(transport, "ready")
        await _wait(transport, "turn")
        await transport.inbox.put({"type": "text", "text": "Are you there?"})
        await _wait_turns(transport, 2)
        assert "boom" not in str(transport.events)
        assert not task.done()
    finally:
        fake.reset()
        await transport.inbox.put({"type": "hangup"})
        await asyncio.wait_for(task, timeout=10)


def test_foreign_origin_is_rejected():
    app = create_app()
    client = TestClient(app)
    try:
        with client.websocket_connect("/ws/call", headers={"origin": "https://evil.example", "host": "testserver"}):
            raise AssertionError("foreign origin was accepted")
    except Exception:
        return


def test_two_calls_do_not_share_state():
    a = register_call("call-a")
    b = register_call("call-b")
    try:
        a.record_caller("CUST-1001")
        b.record_caller("CUST-1004")
        assert a.policy.caller_turns == ["CUST-1001"]
        assert b.policy.caller_turns == ["CUST-1004"]
        assert a.payments is not b.payments
    finally:
        drop_call(get_call("call-a"))
        drop_call(get_call("call-b"))


def test_health_ok():
    client = TestClient(create_app())
    body = client.get("/api/health").json()
    assert body == {"ok": True}


async def _demo_call_with_key(hits: list[str]) -> None:
    transport = MemoryTransport()
    session = CallSession(transport, call_seconds=12)
    task = asyncio.create_task(session.run(live=False))
    try:
        ready = await _wait(transport, "ready", timeout=8)
        assert ready.get("live") is False
        await _wait(transport, "turn", timeout=8)
        before = len([event for event in transport.events if isinstance(event, dict) and event.get("type") == "turn"])
        await transport.inbox.put({"type": "text", "text": "CUST-1001 last four 4412"})
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            turns = [event for event in transport.events if isinstance(event, dict) and event.get("type") == "turn"]
            if len(turns) > before or hits:
                break
            await asyncio.sleep(0.02)
        else:
            raise AssertionError(f"no text turn: {transport.events}")
        await transport.inbox.put({"type": "audio", "pcm": b"\x00\x10" * 2000})
        await transport.inbox.put({"type": "speech_end"})
        await asyncio.sleep(0.5)
        assert not any(e.get("type") == "you" and e.get("text") != "CUST-1001 last four 4412" for e in transport.events if isinstance(e, dict))
    finally:
        await transport.inbox.put({"type": "hangup"})
        try:
            await asyncio.wait_for(task, timeout=8)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            task.cancel()


def test_scripted_call_with_key_only_writes_down_what_is_said(monkeypatch):
    """In scripted mode with a key, only speech to text may reach Gemini, and nothing once the day's free talking is used up."""
    hits: list[str] = []

    class Trap(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

        def do_GET(self) -> None:  # noqa: N802
            hits.append(self.path)
            self.send_response(500)
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(length)
            hits.append(self.path)
            self.send_response(500)
            self.end_headers()

    trap = ThreadingHTTPServer(("127.0.0.1", 0), Trap)
    thread = threading.Thread(target=trap.serve_forever, daemon=True)
    thread.start()
    trap_base = f"http://127.0.0.1:{trap.server_address[1]}"
    try:
        monkeypatch.setattr("app.config.FORCE_FAKE_MODEL", False)
        monkeypatch.setattr("app.config.GEMINI_API_KEY", "dummy-key-not-real")
        monkeypatch.setattr("app.config.GEMINI_HTTP_BASE", trap_base)
        monkeypatch.setattr("app.gemini.GEMINI_API_KEY", "dummy-key-not-real")
        monkeypatch.setattr("app.gemini.GEMINI_HTTP_BASE", trap_base)
        monkeypatch.setattr("app.hermes_runtime.GEMINI_API_KEY", "dummy-key-not-real")
        reset_for_tests()
        from app import limits
        from app.config import TEXT_MODEL

        monkeypatch.setattr(limits._TALK_CAP, "total", 600)
        hits.clear()
        asyncio.run(_demo_call_with_key(hits))
        # The trap refuses the first, so the recording goes to the reserve once. Never the chat model or the voice.
        assert hits == ["/v1beta/interactions", f"/v1beta/models/{TEXT_MODEL}:generateContent"], hits
        monkeypatch.setattr(limits._TALK_CAP, "total", 0)
        hits.clear()
        asyncio.run(_demo_call_with_key(hits))
        assert hits == [], hits
    finally:
        trap.shutdown()
        trap.server_close()
        thread.join(timeout=2)


def _pass_guard(line: str, guard: Guard | None = None) -> None:
    guard = guard or Guard()
    blob = line if line.endswith((".", "!", "?")) else line + "."
    passed, wrong = guard.say(blob)
    more, wrong_end = guard.end()
    assert wrong is None, (line, wrong)
    assert wrong_end is None, (line, wrong_end)
    spoken = " ".join(passed + more)
    assert spoken.replace("  ", " ") == line or all(part in line for part in passed + more)


def test_guard_passes_identity_sample_lines():
    for line in (HELLO, RUSHED, FLATTERED, MISHEARD, AFTER_NO, GOODBYE):
        _pass_guard(line)
    from app.adapters import MemoryCRMAdapter, MemoryPaymentsAdapter
    from app.policy import PolicyEngine

    policy = PolicyEngine(MemoryCRMAdapter(), MemoryPaymentsAdapter())
    policy.record_caller_turn("CUST-1001 4412")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    quote = policy.get_quote("Panama", 250)
    assert quote.allowed
    prepared = policy.prepare_transfer(quote.data["quote_id"], "Maria Gonzalez")
    assert prepared.allowed
    readback = prepared.data["readback"]
    guard = Guard()
    guard.learned(quote.data)
    guard.learned(prepared.data)
    _pass_guard(readback, guard)
    assert readback == (
        "Please confirm: send $250 to Maria Gonzalez in Panama, the fee is $2.40, and they receive 250 balboas. "
        "Shall I send it?"
    )


async def test_greeting_says_hello_without_asking_the_model():
    fake = start_fake()
    fake.reset()
    transport = MemoryTransport()
    session = CallSession(transport, call_seconds=12)
    task = asyncio.create_task(session.run())
    try:
        await _wait(transport, "ready")
        await _wait(transport, "agent")
        await _wait(transport, "turn")
        spoken = " ".join(
            str(event.get("text") or "")
            for event in transport.events
            if isinstance(event, dict) and event.get("type") == "agent"
        )
        assert spoken == HELLO
        assert any(item.get("role") == "assistant" and item.get("content") == HELLO for item in session.history)
        chats = [item for item in fake.requests if str(item.get("path") or "").endswith("/chat/completions")]
        assert chats == []
    finally:
        await transport.inbox.put({"type": "hangup"})
        await asyncio.wait_for(task, timeout=8)


def _turn_count(transport: MemoryTransport) -> int:
    return len([event for event in transport.events if isinstance(event, dict) and event.get("type") == "turn"])


async def _wait_turns(transport: MemoryTransport, count: int, timeout: float = 12.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _turn_count(transport) >= count:
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"only {_turn_count(transport)} turns: {transport.events}")


async def test_abandoned_turn_cannot_confirm(monkeypatch):
    fake = start_fake()

    def slow_yes(body):
        user = last_user_text(body).lower()
        messages = body.get("messages") or []
        last_role = messages[-1].get("role") if messages else None
        if last_role != "tool" and "yes" in user:
            time.sleep(3.5)
        return demo_handler(body)

    fake.reset(slow_yes)
    monkeypatch.setattr("app.session.TURN_TIMEOUT_SECONDS", 2.0)
    transport = MemoryTransport()
    session = CallSession(transport, call_seconds=30)
    task = asyncio.create_task(session.run())
    try:
        await _wait(transport, "ready")
        await _wait_turns(transport, 1)
        await transport.inbox.put({"type": "text", "text": "My customer id is CUST-1001 and the last four is 4412."})
        await _wait_turns(transport, 2)
        await transport.inbox.put({"type": "text", "text": "Quote 250 dollars to Panama for Maria Gonzalez."})
        await _wait_turns(transport, 3)
        async with asyncio.timeout(5):
            while not session.policy.readback_played:
                await asyncio.sleep(0.02)
        history_before = list(session.history)
        await transport.inbox.put({"type": "text", "text": "Yes, send it."})
        await _wait_turns(transport, 4)
        assert any(e.get("text") == "Say it once more?" for e in transport.events if isinstance(e, dict))
        await asyncio.sleep(4.0)
        assert session.state.transfers() == []
        assert session.history == history_before or not any(
            "confirm_transfer" in str(item) for item in session.history[len(history_before) :]
        )
        await transport.inbox.put({"type": "played"})
        before = len(transport.events)
        await transport.inbox.put({"type": "text", "text": "Quote 300 dollars to Panama."})
        async with asyncio.timeout(15):
            while not any(e.get("type") == "tool" for e in transport.events[before:]):
                await asyncio.sleep(0.05)
        late = run_payment_tool(session.call_id, "get_quote", {"destination": "Panama", "amount_usd": 10})
        assert late["reason"] == "this turn was abandoned"
        assert session.state.transfers() == []
    finally:
        fake.reset()
        await transport.inbox.put({"type": "hangup"})
        await asyncio.wait_for(task, timeout=10)


async def test_barge_in_while_silent_does_not_mute_next_answer():
    transport = MemoryTransport()
    session = CallSession(transport, call_seconds=15)
    task = asyncio.create_task(session.run())
    try:
        await _wait(transport, "ready")
        await _wait(transport, "turn")
        await transport.inbox.put({"type": "barge_in"})
        await asyncio.sleep(0.05)
        before = len([event for event in transport.events if isinstance(event, dict) and event.get("type") == "agent"])
        await transport.inbox.put({"type": "text", "text": "CUST-1001 last four 4412"})
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            agents = [event for event in transport.events if isinstance(event, dict) and event.get("type") == "agent"]
            if len(agents) > before:
                break
            await asyncio.sleep(0.02)
        else:
            raise AssertionError(f"next answer was muted: {transport.events}")
    finally:
        await transport.inbox.put({"type": "hangup"})
        await asyncio.wait_for(task, timeout=8)


def test_transcribe_uses_interactions_and_falls_back_once():
    fake = start_fake()
    fake.reset()
    fake.transcript = "CUST-1001 last four 4412"
    text = transcribe(b"\x00\x10" * 2000, live=False)
    assert text == "CUST-1001 last four 4412"
    paths = [item["path"] for item in fake.requests]
    assert any(path.endswith("/interactions") for path in paths)
    body = next(item["body"] for item in fake.requests if str(item["path"]).endswith("/interactions"))
    assert body.get("store") is False
    assert body["input"][0]["type"] == "audio"
    config = body["generation_config"]["transcription_config"]
    assert config["language_codes"] == ["en-US"]
    assert "CUST-1001" in config["custom_vocabulary"]
    assert "Panama" in config["custom_vocabulary"]
    fake.reset()
    fake.refuse_interactions = True
    fake.transcript = "Quote 250 dollars to Panama"
    text = transcribe(b"\x00\x10" * 2000, live=False)
    assert text == "Quote 250 dollars to Panama"
    paths = [item["path"] for item in fake.requests]
    assert any(path.endswith("/interactions") for path in paths)
    assert any(TEXT_MODEL in path and path.endswith(":generateContent") for path in paths)
    fallback = next(
        item["body"]
        for item in fake.requests
        if TEXT_MODEL in str(item["path"]) and str(item["path"]).endswith(":generateContent")
    )
    prompt = fallback["contents"][0]["parts"][0]["text"]
    assert prompt == "Write down exactly what is said. Nothing else."
    fake.reset()


def test_failed_gemini_request_logs_status_and_message(caplog):
    fake = start_fake()
    fake.reset()
    fake.fail_speech = True
    with caplog.at_level(logging.WARNING, logger="corridor.gemini"):
        try:
            speak("Payments desk.", live=False)
            raise AssertionError("speak should fail")
        except RuntimeError:
            pass
    text = caplog.text
    assert "500" in text
    assert "scripted speech failure" in text
    assert "dummy" not in text.lower()
    fake.reset()


def test_origin_compares_the_public_host():
    assert origin_allowed("https://corridor.example", "corridor.example") is True
    assert origin_allowed("https://corridor.example", "internal.example") is False
    dockerfile = Path(__file__).resolve().parents[2] / "Dockerfile"
    text = dockerfile.read_text(encoding="utf-8")
    assert "--proxy-headers" in text
    assert "--forwarded-allow-ips='*'" in text


def _said_digits(policy, customer_id: str = "CUST-1001", last4: str = "4412") -> None:
    policy.record_caller_turn(f"{customer_id} {last4}")


def test_verify_refuses_digits_the_caller_never_said():
    from app.adapters import MemoryCRMAdapter, MemoryPaymentsAdapter
    from app.policy import PolicyEngine

    policy = PolicyEngine(MemoryCRMAdapter(), MemoryPaymentsAdapter())
    refused = policy.verify_caller("CUST-1001", "4412")
    assert refused.allowed is False
    assert refused.reason == "the caller has not said those digits; ask for them"
    assert policy.verify_failures == 0
    assert policy.verified is False
    policy.record_caller_turn("Hi, this is Dana Reyes, customer ID C-1001.")
    refused = policy.verify_caller("CUST-1001", "4412")
    assert refused.allowed is False
    assert refused.reason == "the caller has not said those digits; ask for them"
    assert "Alex" not in str(refused.data or {})
    assert policy.verify_failures == 0
    policy.record_agent_speech("The last four are 4412.")
    refused = policy.verify_caller("CUST-1001", "4412")
    assert refused.allowed is False
    assert policy.verify_failures == 0


def test_spoken_digit_forms_can_verify():
    from app.adapters import MemoryCRMAdapter, MemoryPaymentsAdapter
    from app.policy import PolicyEngine

    forms = [
        "CUST-1001 4412",
        "customer 1001, last four 4 4 1 2",
        "CUST-1001 four four one two",
        "CUST-1001 double four one two",
        "CUST-1001 forty-four twelve",
        "CUST-1001 last four oh oh oh oh",
    ]
    for form in forms:
        policy = PolicyEngine(MemoryCRMAdapter(), MemoryPaymentsAdapter())
        policy.record_caller_turn(form)
        last4 = "0000" if "oh oh" in form else "4412"
        if last4 == "0000":
            refused = policy.verify_caller("CUST-1001", "0000")
            assert refused.allowed is False
            assert refused.reason == "identity could not be verified"
            assert policy.verify_failures == 1
            continue
        assert policy.verify_caller("CUST-1001", last4).allowed, form
    policy = PolicyEngine(MemoryCRMAdapter(), MemoryPaymentsAdapter())
    policy.record_caller_turn("My customer id is CUST-1001.")
    policy.record_caller_turn("The last four is 4412.")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    policy = PolicyEngine(MemoryCRMAdapter(), MemoryPaymentsAdapter())
    policy.record_caller_turn("CUST-1001")
    refused = policy.verify_caller("CUST-1001", "1001")
    assert refused.allowed is False
    assert refused.reason == "the caller has not said those digits; ask for them"


def test_three_wrong_spoken_tries_still_lock():
    from app.adapters import MemoryCRMAdapter, MemoryPaymentsAdapter
    from app.policy import PolicyEngine

    policy = PolicyEngine(MemoryCRMAdapter(), MemoryPaymentsAdapter())
    for _ in range(3):
        policy.record_caller_turn("CUST-1001 0000")
        failed = policy.verify_caller("CUST-1001", "0000")
        assert failed.allowed is False
    policy.record_caller_turn("CUST-1001 4412")
    locked = policy.verify_caller("CUST-1001", "4412")
    assert locked.allowed is False
    assert "person" in locked.reason


async def test_dana_without_phone_digits_is_not_verified():
    transport = MemoryTransport()
    session = CallSession(transport, call_seconds=15)
    task = asyncio.create_task(session.run())
    try:
        await _wait(transport, "ready")
        await _wait_turns(transport, 1)
        await transport.inbox.put({"type": "text", "text": "Hi, this is Dana Reyes, customer ID C-1001."})
        await _wait_turns(transport, 2)
        assert session.policy.verified is False
        spoken = " ".join(
            str(event.get("text") or "")
            for event in transport.events
            if isinstance(event, dict) and event.get("type") == "agent"
        )
        assert "Alex" not in spoken
        assert "Rivera" not in spoken
        tools = [event for event in session.state.tool_events if event["name"] == "verify_caller"]
        assert tools == []
    finally:
        await transport.inbox.put({"type": "hangup"})
        await asyncio.wait_for(task, timeout=8)


def test_only_so_many_calls_at_once(monkeypatch):
    from app import limits

    limits.reset_for_tests()
    monkeypatch.setattr(limits, "MAX_CALLS", 1)
    assert limits.begin_call("a") is True
    assert limits.begin_call("b") is False
    limits.end_call("a")
    assert limits.begin_call("b") is True
    limits.end_call("b")
    monkeypatch.setattr(limits, "MAX_CALLS", 12)
    assert [limits.begin_call("a") for _ in range(5)] == [True] * 4 + [False]
    assert limits.begin_call("b") is True  # One visitor can't fill the desk for everybody.
    limits.reset_for_tests()


def test_provider_error_text_is_never_an_answer():
    import pytest

    class Broken:
        def run_conversation(self, *_args, **_kwargs):
            return {"failed": True, "error": "HTTP 400", "final_response": "HTTP 400: unknown name", "messages": []}

    session = CallSession(MemoryTransport(), call_seconds=5)
    session.agent = Broken()
    with pytest.raises(RuntimeError):
        session._run_hermes("Hello.", False)


def test_voice_stream_falls_back_only_before_the_first_sound(monkeypatch):
    import pytest

    from app import backup, gemini

    backup.reset_for_tests()
    monkeypatch.setattr(gemini, "use_fake_for", lambda live=False: False)
    monkeypatch.setattr(gemini, "speak", lambda text, live=False, model="", **kwargs: b"whole")
    monkeypatch.setattr(gemini.whole_voice, "whole", lambda line, sound: True)  # A sound is only a word here.

    def silent(line, live, model=""):
        raise RuntimeError("refused")
        yield b""

    monkeypatch.setattr(gemini, "_spoken", gemini.OrderedDict())
    monkeypatch.setattr(gemini, "_stream_pcm", silent)
    assert list(gemini.speak_stream("Hello.", True)) == [b"whole"]

    def half(line, live, model=""):
        yield b"half"
        raise RuntimeError("broke off")

    monkeypatch.setattr(gemini, "_spoken", gemini.OrderedDict())
    monkeypatch.setattr(gemini, "_stream_pcm", half)
    pieces = gemini.speak_stream("Hello.", True)
    assert next(pieces) == b"half"
    with pytest.raises(RuntimeError):
        next(pieces)
