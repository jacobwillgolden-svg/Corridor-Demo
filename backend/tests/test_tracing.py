"""Calls as traces in Langfuse. The Langfuse here is a small server on this machine: nothing is ever sent to the real one."""

import asyncio
import base64
import gzip
import logging
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import tracing
from app.calls import register_call, run_payment_tool
from app.fake_gemini import start_fake
from tests.test_backup import Caller, google  # noqa: F401  (google is a fixture)
from tests.test_failures import misbehaving

ID = "My customer ID is CUST-1001 and the last four is 4412."
PUBLIC, SECRET = "pk-lf-not-a-real-key", "sk-lf-not-a-real-key"


def switch_on(monkeypatch, address="http://127.0.0.1:9"):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", PUBLIC)
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", SECRET)
    monkeypatch.setenv("LANGFUSE_BASE_URL", address)


@pytest.fixture
def kept(monkeypatch):
    """Tracing is on, and the finished calls stay here instead of being sent."""
    switch_on(monkeypatch)
    sender = tracing.Sender()
    sender.client = "ready"
    monkeypatch.setattr(tracing, "_sender", sender)
    return lambda: tracing.build(sender.waiting.get_nowait())


@pytest.fixture
def hooks(monkeypatch):
    """Hermes' hooks, as the plugin registers them when the keys are there as the server starts."""
    from app.hermes_runtime import import_hermes

    import_hermes()
    from hermes_cli.plugins import get_plugin_manager

    manager = get_plugin_manager()
    manager.discover_and_load()
    monkeypatch.setitem(manager._hooks, "post_api_request", [tracing.on_model_answer])
    monkeypatch.setitem(manager._hooks, "api_request_error", [tracing.on_model_error])


def steps(call, kind=None):
    for step in call["steps"]:
        if kind in (None, step["kind"]):
            yield step
        yield from steps(step, kind)


async def a_transfer(live=True):
    caller = Caller(live=live)
    await caller.turn()
    await caller.says(ID)
    await caller.says("Send 250 dollars to Panama for Maria Gonzalez.")
    await caller.says("Yes, send it.")
    await caller.says("That's all, thanks. Goodbye.")
    await caller.hang_up()
    return caller


async def test_a_call_is_one_trace_with_a_step_for_each_turn(kept, hooks, google):  # noqa: F811
    caller = await a_transfer()
    call = kept()
    assert call["output"]["ended"] == "the caller hung up, or left"
    assert [item["recipient_name"] for item in call["output"]["moved"]] == ["Maria Gonzalez"]
    assert [turn["name"] for turn in call["steps"]] == ["01 Greeting", "02 Turn", "03 Turn", "04 Turn", "05 Turn"]
    assert [turn["input"] for turn in call["steps"]][1:3] == [ID, "Send 250 dollars to Panama for Maria Gonzalez."]
    assert call["steps"][2]["output"] in " ".join(event["text"] for event in caller.seen("agent")) and "$250" in call["steps"][2]["output"]
    assert [step["name"] for step in steps(call, "tool")] == ["verify_caller", "get_quote", "prepare_transfer", "confirm_transfer"]
    assert all(step["end"] >= step["start"] and step["output"]["allowed"] for step in steps(call, "tool"))
    assert [turn["metadata"].get("answered_by") for turn in call["steps"]] == [None, "the script", "the model", "the script", "the model"]
    asked = list(steps(call, "generation"))
    assert asked and {step["model"] for step in asked} == {"gemini-3.8-flash"}
    assert asked[0]["output"]["asks_for"][0]["tool"] == "get_quote"
    assert all(turn["metadata"]["answered_after_ms"] >= 0 for turn in call["steps"])


async def test_a_scripted_call_has_no_model_steps(kept, hooks):
    await a_transfer(live=False)
    call = kept()
    assert call["metadata"]["mode"] == "demo" and not list(steps(call, "generation"))
    assert [step["name"] for step in steps(call, "tool")][-1] == "confirm_transfer"


async def test_what_the_guard_stopped_is_there_with_the_reason(kept, hooks, google):  # noqa: F811
    start_fake().reset(misbehaving({"cost": {"content": "The fee is $99.00."}}))
    caller = Caller()
    await caller.turn()
    await caller.says("What does it cost?")
    await caller.hang_up()
    turn = kept()["steps"][1]
    replaced = next(item for item in turn["metadata"]["why"] if isinstance(item, dict))
    assert replaced["replaced_by"] == "The guard" and replaced["was"] == "The fee is $99.00."
    assert replaced["now"] == turn["output"] and "$99" not in turn["output"]
    assert turn["metadata"]["answered_by"].startswith("a replacement")
    assert turn["level"] == "WARNING" and replaced["because"] in turn["status"]


async def test_a_model_that_fails_is_there_too(kept, hooks, google):  # noqa: F811
    caller = Caller()
    await caller.turn()
    google.fail = (500, "down")
    await caller.says(ID.replace("CUST-1001", "none"))
    await caller.hang_up()
    turn = kept()["steps"][1]
    assert any(str(item).startswith("Failed: the model") for item in turn["metadata"]["why"])
    assert turn["metadata"]["answered_by"] == "the script" and turn["output"]


def test_a_refused_tool_says_why(kept):
    state = register_call("trace-tool")
    state.trace = tracing.CallTrace("trace-tool")
    state.trace.note("turn", by="caller", said="Send it")
    run_payment_tool("trace-tool", "confirm_transfer", {"transfer_id": "none"})
    tool = tracing.build(state.trace)["steps"][0]["steps"][0]
    assert tool["level"] == "WARNING" and tool["status"] == tool["output"]["reason"]


async def test_tokens_come_through_hermes(kept, hooks, google, monkeypatch):  # noqa: F811
    """As Google sends them: in one last piece of the stream."""
    from app import fake_gemini

    pieces = fake_gemini.stream_chunks
    used = {"prompt_tokens": 6000, "completion_tokens": 40, "total_tokens": 6040, "prompt_tokens_details": {"cached_tokens": 5000}}
    monkeypatch.setattr(fake_gemini, "stream_chunks", lambda reply: [*pieces(reply), {**pieces(reply)[-1], "choices": [], "usage": used}])
    caller = Caller()
    await caller.turn()
    await caller.says("What does it cost?")
    await caller.hang_up()
    asked = list(steps(kept(), "generation"))
    assert asked[0]["usage"] == {"input": 1000, "output": 40, "cache_read_input_tokens": 5000} and asked[0]["cost"]["total"] > 0


def test_tokens_and_cost_are_hermes_own_count():
    used = {"input_tokens": 1000, "output_tokens": 100, "reasoning_tokens": 40, "cache_read_tokens": 5000}
    tokens, cost = tracing._usage(used, "gemini-3.8-flash")
    assert tokens == {"input": 1000, "output": 60, "output_reasoning_tokens": 40, "cache_read_input_tokens": 5000}
    assert 0 < cost["total"] < 0.01
    assert tracing._usage(used, "nobody-knows-this-one")[1] == {}
    assert tracing._usage({}, "gemini-3.8-flash") == ({}, {})


# --- Off ---------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("missing", ["LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"])
def test_without_both_keys_it_is_off(monkeypatch, missing):
    switch_on(monkeypatch)
    monkeypatch.setenv(missing, "")
    monkeypatch.setattr(tracing, "_sender", None)  # Any use of it would raise.
    tracing.start()
    assert tracing.begin("off") is tracing.OFF
    assert register_call("off").trace is tracing.OFF


def test_off_means_no_import_no_thread_no_hook_and_no_log():
    """In a process of its own, as the server starts."""
    code = (
        "import sys, threading\n"
        "import app.main\n"
        "from hermes_cli.plugins import get_plugin_manager\n"
        "found = get_plugin_manager()._hooks\n"
        "assert not [name for name in sys.modules if name.split('.')[0] in ('langfuse', 'opentelemetry')]\n"
        "assert 'tracing' not in [thread.name for thread in threading.enumerate()]\n"
        "assert not any('tracing' in getattr(call, '__module__', '') for calls in found.values() for call in calls)\n"
        "print('fine')\n"
    )
    done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1], env={**os.environ, "FAKE_MODEL_PORT": "0"}, capture_output=True, text=True, timeout=90)
    assert done.stdout.strip().endswith("fine"), done.stderr[-2000:]
    assert "langfuse" not in (done.stdout + done.stderr).lower() and "trac" not in done.stderr.lower()


def test_a_real_server_with_the_keys_set(langfuse):
    """In a process of its own: it starts, Hermes takes the hooks, and a call that ends as it stops is still sent."""
    fake = langfuse()
    code = (
        "import app.main\n"
        "from app import tracing\n"
        "from hermes_cli.plugins import get_plugin_manager\n"
        "found = get_plugin_manager()._hooks\n"
        "assert tracing.on_model_answer in found['post_api_request'] and tracing.on_model_error in found['api_request_error']\n"
        "from fastapi.testclient import TestClient\n"
        "with TestClient(app.main.app) as client, client.websocket_connect('/ws/call') as call:\n"
        "    call.send_json({'type': 'start'})\n"
        "    while call.receive_json()['type'] != 'turn': pass\n"
        "    call.send_json({'type': 'hangup'})\n"
        "    while call.receive_json()['type'] != 'ended': pass\n"
        "print('fine')\n"
    )
    done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1], env={**os.environ, "FAKE_MODEL_PORT": "0"}, capture_output=True, text=True, timeout=90)
    assert done.stdout.strip().endswith("fine"), done.stderr[-2000:]
    assert sorted(span.name for span in fake.spans()) == ["01 Greeting", "Bank teller call"]


def test_on_registers_the_two_hooks(monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("payments_plugin", Path(__file__).parents[1] / "hermes_plugin/corridor-payments/__init__.py")
    plugin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plugin)
    found = []
    context = SimpleNamespace(register_tool=lambda **_: None, register_hook=lambda name, _call: found.append(name))
    plugin.register(context)
    assert found == []
    switch_on(monkeypatch)
    plugin.register(context)
    assert found == ["post_api_request", "api_request_error"]


@pytest.mark.parametrize("rate, share", [("", 1.0), ("0.25", 0.25), ("0", 0.0), ("7", 1.0), ("-1", 0.0), ("a lot", 1.0), ("nan", 1.0)])
def test_the_share_of_calls(monkeypatch, rate, share):
    monkeypatch.setenv("LANGFUSE_SAMPLE_RATE", rate)
    assert tracing.sample_rate() == share


def test_a_call_that_isnt_picked_isnt_traced(kept, monkeypatch):
    monkeypatch.setenv("LANGFUSE_SAMPLE_RATE", "0.5")
    monkeypatch.setattr(tracing.random, "random", lambda: 0.6)
    assert tracing.begin("not picked") is tracing.OFF
    monkeypatch.setattr(tracing.random, "random", lambda: 0.4)
    assert tracing.begin("picked").on


# --- What leaves the server ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("private", [
    "4111 1111 1111 1111", "4111-1111-1111-1111", "4111111111111111", "3782 822463 10005",
    "four one one one one one one one one one one one one one one one",
    "555-123-4567", "(555) 123-4567", "555.123.4567", "5551234567", "+1 555 123 4567", "+44 20 7946 0958", "+507 6123-4567", "555-0142",
    "five five five one two three four five six seven", "555 one two three 4 5 6 7",
    "rosa@example.com", "rosa.diaz+pay@mail.example.co.uk", "rosa @ example . com", "rosa dot diaz at example dot com", "rosa at example.com",
    "203.0.113.9", "2001:db8:0:0:0:0:0:1", "2001:db8::8a2e:370:7334",
    "AIzaSyA-not-a-real-key-000000000000", PUBLIC, SECRET,
])
def test_private_things_are_masked(private):
    masked = tracing.mask(f"It is {private}, thanks.")
    assert private not in masked and "[" in masked and masked.startswith("It is ") and masked.endswith(", thanks.")
    assert not any(part in masked for part in ("1111", "4567", "example", "0958", "0142", "7334"))


@pytest.mark.parametrize("line", [
    ID, "CUST-1001, 4412", "Send $2,500.00 to Maria Gonzalez in Panama", "Where is PAY-24018?", "four four one two",
    "Send 0.00234568 bitcoin to Ada Obi", "The fee is $2.40, and they receive 250 balboas.", "It arrives at 10:30:15",
    "I'm at the bank", "Q-3F2A9C10 and TX-00AB12CD, PREP-0001", "Look at it", "Send 1,000,000 dollars",
])
def test_the_demos_own_numbers_stay(line):
    assert tracing.mask(line) == line


def test_masking_reaches_every_value():
    assert tracing.clean({"a": ["mail rosa@example.com", {"b": 4111111111111111}], "c": 250.0, "d": None}) == {
        "a": ["mail [e-mail]", {"b": "[number]"}], "c": 250.0, "d": None,
    }


def test_a_long_line_is_masked_quickly():
    for text in ("one " * 3000, "1 " * 5000, "a@" * 4000, "a dot " * 2500, "1:" * 5000, "555-" * 3000):
        started = time.monotonic()
        tracing.mask(text)
        assert time.monotonic() - started < 2, text[:10]


# --- Langfuse itself ------------------------------------------------------------------------------------------------------


class Langfuse:
    """Takes what the SDK sends. `status` is what it answers, and `wait` how long it lets the SDK wait."""

    def __init__(self, status=200, wait=0.0):
        found = self
        self.bodies, self.headers, self.paths = [], [], []
        self.reached = threading.Event()
        self.over = threading.Event()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                found.paths.append(self.path)
                found.headers.append(dict(self.headers))
                found.bodies.append(gzip.decompress(body) if self.headers.get("Content-Encoding") == "gzip" else body)
                found.reached.set()
                found.over.wait(wait)
                try:
                    self.send_response(status)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                except OSError:
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def spans(self):
        from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

        found = []
        for body in self.bodies:
            for resource in ExportTraceServiceRequest.FromString(body).resource_spans:
                found += [span for scope in resource.scope_spans for span in scope.spans]
        return found

    def stop(self):
        self.over.set()
        self.server.shutdown()


@pytest.fixture
def langfuse(monkeypatch):
    """`langfuse(status, wait)` starts one and points a fresh sender at it."""
    sdk = pytest.importorskip("langfuse", reason="needs requirements-tracing.txt")
    from langfuse._client.resource_manager import LangfuseResourceManager

    started = []

    def begin(status=200, wait=0.0):
        monkeypatch.setattr(LangfuseResourceManager, "_instances", {})  # The SDK keeps one client for a key.
        fake = Langfuse(status, wait)
        started.append(fake)
        switch_on(monkeypatch, fake.address)
        monkeypatch.setattr(tracing, "_sender", tracing.Sender())
        fake.sender = tracing._sender
        tracing.start()
        return fake

    assert sdk
    yield begin
    for fake in started:
        fake.stop()


def attributes(span):
    return {item.key: item.value.string_value or [value.string_value for value in item.value.array_value.values] for item in span.attributes}


def flushed(fake):
    fake.sender.waiting.join()
    fake.sender.client.flush()
    return fake.spans()


async def test_the_trace_arrives_as_langfuse_expects_it(langfuse, hooks, google):  # noqa: F811
    fake = langfuse()
    await a_transfer()
    spans = await asyncio.to_thread(flushed, fake)
    assert set(fake.paths) == {"/api/public/otel/v1/traces"}
    sent = {name.lower(): value for name, value in fake.headers[0].items()}
    assert base64.b64decode(sent["authorization"].removeprefix("Basic ")).decode() == f"{PUBLIC}:{SECRET}"
    assert len({span.trace_id for span in spans}) == 1
    root = [span for span in spans if not span.parent_span_id]
    assert len(root) == 1 and attributes(root[0])["langfuse.trace.name"] == "Bank teller call"
    assert "caller hung up" in attributes(root[0])["langfuse.observation.output"]
    by_id = {span.span_id: span for span in spans}
    turns = sorted((span for span in spans if span.parent_span_id == root[0].span_id), key=lambda span: span.start_time_unix_nano)
    assert [span.name for span in turns] == ["01 Greeting", "02 Turn", "03 Turn", "04 Turn", "05 Turn"]
    for span in spans:
        assert attributes(span)["langfuse.trace.name"] == "Bank teller call" and attributes(span)["langfuse.trace.tags"] == ["live"]
        assert span.end_time_unix_nano >= span.start_time_unix_nano > (time.time() - 120) * 1e9
        if span.parent_span_id and span not in turns:
            assert by_id[span.parent_span_id] in turns
    kinds = [attributes(span)["langfuse.observation.type"] for span in spans]
    assert (kinds.count("agent"), kinds.count("span"), kinds.count("tool")) == (1, 5, 4) and kinds.count("generation") >= 3


async def test_nothing_private_is_in_what_is_sent(langfuse, hooks, google, monkeypatch):  # noqa: F811
    monkeypatch.setenv("GEMINI_API_KEY", "a-key-that-must-stay-here")
    fake = langfuse()
    from app.session import CallSession
    from tests.test_session import MemoryTransport

    caller = Caller.__new__(Caller)
    caller.transport, caller.turns = MemoryTransport(), 0
    caller.session = CallSession(caller.transport, call_seconds=60, address="203.0.113.77")
    caller.task = asyncio.create_task(caller.session.run(live=True))
    await caller.turn()
    await caller.says(ID)
    await caller.says("I am Zed, my card is 4111 1111 1111 1111, call 555-867-5309 or zed@example.com about a-key-that-must-stay-here")
    await caller.says("Send 250 dollars to Panama for zed@example.com, 555-867-5309")
    await caller.hang_up()
    assert len(await asyncio.to_thread(flushed, fake)) > 4
    sent = b"".join(fake.bodies).decode("utf-8", "replace")
    assert "CUST-1001" in sent and "[number]" in sent and "[e-mail]" in sent  # So it is the call, and it was masked.
    import socket

    for private in ("4111 1111", "867-5309", "8675309", "zed@", "203.0.113.77", "a-key-that-must-stay-here", SECRET, PUBLIC[6:] + "\"", socket.gethostname()):
        assert private not in sent, private


@pytest.mark.parametrize("status, wait", [(200, 60.0), (500, 0.0), (429, 0.0), (401, 0.0), (403, 0.0)])
async def test_a_langfuse_that_hangs_or_refuses_costs_the_call_nothing(langfuse, caplog, status, wait):
    fake = langfuse(status, wait)
    caplog.set_level(logging.DEBUG)
    await a_transfer(live=False)
    assert await asyncio.to_thread(fake.reached.wait, 20), "the first call was sent, and is stuck or refused now"
    started = time.monotonic()
    caller = await a_transfer(live=False)
    assert time.monotonic() - started < 15
    assert len(caller.session.state.transfers()) == 1 and not caller.seen("error")
    assert SECRET not in caplog.text


async def test_nobody_answers_at_the_address(langfuse):
    fake = langfuse()
    fake.stop()
    fake.server.server_close()
    caller = await a_transfer(live=False)
    assert len(caller.session.state.transfers()) == 1


async def test_everything_in_it_may_break(kept, monkeypatch):
    """Even a fault of our own doesn't reach the call."""
    class Broken(list):
        def append(self, _item):
            raise RuntimeError("no more notes")

    begin = tracing.begin

    def broken(call_id):
        trace = begin(call_id)
        trace.notes = Broken()
        return trace

    monkeypatch.setattr(tracing, "begin", broken)
    caller = await a_transfer(live=False)
    assert len(caller.session.state.transfers()) == 1


def test_nor_does_a_fault_in_what_it_moved(kept):
    """A turn that was given up may still be sending while the call ends."""
    def moved():
        raise RuntimeError("dictionary changed size during iteration")

    tracing.begin("one").end("over", moved=moved)
    assert tracing._sender.waiting.get_nowait().notes[-1][1] == "end"


def test_a_full_line_of_waiting_calls_doesnt_hold_the_next(kept):
    for number in range(tracing.MOST_WAITING + 5):
        started = time.monotonic()
        tracing.begin(str(number)).end("over")
        assert time.monotonic() - started < 0.5
    assert tracing._sender.waiting.qsize() == tracing.MOST_WAITING


def test_without_the_package_or_the_address_it_says_so_once(monkeypatch, caplog):
    monkeypatch.setattr(logging.getLogger("corridor"), "propagate", True)
    for blocked, address, says in (("langfuse", "http://127.0.0.1:9", "isn't installed"), ("", "", "LANGFUSE_BASE_URL")):
        switch_on(monkeypatch, address)
        if blocked:
            monkeypatch.setitem(sys.modules, blocked, None)
        monkeypatch.setattr(tracing, "_sender", tracing.Sender())
        caplog.clear()
        tracing.start()
        assert tracing.begin("first") is tracing.OFF and tracing.begin("second") is tracing.OFF
        assert len(caplog.records) == 1 and says in caplog.text and SECRET not in caplog.text


def test_the_server_stops_soon_when_langfuse_hangs(langfuse):
    fake = langfuse(200, 60.0)
    code = (
        "import time\n"
        "from app import tracing\n"
        "tracing.start(); trace = tracing.begin('last'); trace.note('turn', by='greeting'); trace.end('over')\n"
        "time.sleep(0.3); tracing.stop()\n"
    )
    started = time.monotonic()
    done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1], env=dict(os.environ), capture_output=True, text=True, timeout=90)
    assert done.returncode == 0, done.stderr[-2000:]
    assert fake.reached.is_set() and time.monotonic() - started < tracing.LAST_SECONDS + 12


ORDINARY = [
    "Hi, I'd like to send some money to my sister.", "My customer ID is CUST-1001.", "4412.", "To Panama.", "250 dollars.",
    "Maria Gonzalez.", "How long does it take?", "Yes, send it.", "No, that's all. Goodbye.",
]


async def test_the_units_in_the_readme(langfuse, hooks, google, monkeypatch):  # noqa: F811
    """One for the trace, and one for each observation in it, as Langfuse counts them."""
    fake, built, build = langfuse(), [], tracing.build

    def keep(trace):
        built.append(build(trace))
        return built[-1]

    monkeypatch.setattr(tracing, "build", keep)
    await a_transfer()
    shortest = 1 + len(await asyncio.to_thread(flushed, fake))
    caller = Caller()
    await caller.turn()
    for line in ORDINARY:
        await caller.says(line)
    await caller.hang_up()
    ordinary = 1 + len(await asyncio.to_thread(flushed, fake)) - (shortest - 1)
    assert len(caller.session.state.transfers()) == 1
    assert [tracing.units(call) for call in built] == [shortest, ordinary] == [14, 26]
