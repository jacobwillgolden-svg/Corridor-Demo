"""Local fakes of Gemini chat, speech-to-text, and text-to-speech. Bind 127.0.0.1 only."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import urlparse

from app import script
from app.config import FAKE_MODEL_HOST, FAKE_MODEL_PORT
from app.gemini import tone_pcm

HandlerFn = Callable[[dict[str, Any]], dict[str, Any]]

_CALL = {"n": 0}
KEPT_REQUESTS = 100  # For the tests. The script answers here on the server too, so only the latest are kept.


def _call(name: str, arguments: dict) -> dict:
    _CALL["n"] += 1
    return {"id": f"call_{_CALL['n']}", "name": name, "arguments": arguments}


def last_user_text(body: dict[str, Any]) -> str:
    for message in reversed(body.get("messages") or []):
        if message.get("role") == "user":
            content = message.get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return " ".join(str(part.get("text") or "") for part in content if isinstance(part, dict))
    return ""


def tool_results(body: dict[str, Any]) -> list[dict[str, Any]]:
    names_by_id: dict[str, str] = {}
    for message in body.get("messages") or []:
        if message.get("role") != "assistant":
            continue
        for call in message.get("tool_calls") or []:
            if not isinstance(call, dict):
                continue
            call_id = str(call.get("id") or "")
            fn = call.get("function") if isinstance(call.get("function"), dict) else {}
            name = call.get("name") or fn.get("name")
            if call_id and name:
                names_by_id[call_id] = str(name)
    found = []
    for message in body.get("messages") or []:
        if message.get("role") != "tool":
            continue
        raw = message.get("content")
        try:
            payload = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError:
            payload = {"raw": raw}
        call_id = str(message.get("tool_call_id") or "")
        name = message.get("name") or names_by_id.get(call_id)
        found.append({"name": name, "payload": payload})
    return found


def last_tool_payload(body: dict[str, Any], name: str | None = None) -> dict[str, Any]:
    for item in reversed(tool_results(body)):
        if name is None or item.get("name") == name:
            payload = item.get("payload")
            return payload if isinstance(payload, dict) else {}
    return {}


def demo_handler(body: dict[str, Any]) -> dict[str, Any]:
    """The clerk's script. Each tool call gets an id of its own, as a model's would."""
    reply = script.answer(body)
    for call in reply.get("tool_calls") or []:
        call.update(_call(call["name"], call["arguments"]))
    return reply


def completion_payload(reply: dict[str, Any]) -> dict[str, Any]:
    tool_calls = reply.get("tool_calls") or []
    content = reply.get("content")
    message: dict[str, Any] = {"role": "assistant", "content": content}
    finish = "stop"
    if tool_calls:
        message["tool_calls"] = [
            {
                "id": call.get("id") or f"call_{index}",
                "type": "function",
                "function": {
                    "name": call["name"],
                    "arguments": json.dumps(call.get("arguments") or {}),
                },
            }
            for index, call in enumerate(tool_calls, start=1)
        ]
        finish = "tool_calls"
        if content is None:
            message["content"] = None
    return {
        "id": "chatcmpl-fake",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": "corridor-script",
        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }


def stream_chunks(reply: dict[str, Any]) -> list[dict[str, Any]]:
    created = int(time.time())
    base = {"id": "chatcmpl-fake", "object": "chat.completion.chunk", "created": created, "model": "corridor-script"}
    chunks: list[dict[str, Any]] = []
    tool_calls = reply.get("tool_calls") or []
    content = reply.get("content") or ""
    if content:
        for index, char in enumerate(content):
            chunks.append(
                {
                    **base,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"role": "assistant", "content": char} if index == 0 else {"content": char},
                            "finish_reason": None,
                        }
                    ],
                }
            )
    if tool_calls:
        for index, call in enumerate(tool_calls):
            chunks.append(
                {
                    **base,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": index,
                                        "id": call.get("id") or f"call_{index+1}",
                                        "type": "function",
                                        "function": {
                                            "name": call["name"],
                                            "arguments": json.dumps(call.get("arguments") or {}),
                                        },
                                    }
                                ]
                            },
                            "finish_reason": None,
                        }
                    ],
                }
            )
        chunks.append({**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]})
    else:
        chunks.append({**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
    return chunks


class FakeGemini:
    def __init__(self, host: str = FAKE_MODEL_HOST, port: int = FAKE_MODEL_PORT) -> None:
        self.host = host
        self.port = port
        self.requests: list[dict[str, Any]] = []
        self.handler: HandlerFn = demo_handler
        self.transcript = "Hello."
        self.fail_speech = False
        self.refuse_interactions = False
        self._lock = threading.Lock()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._httpd is not None:
            return
        model = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
                return

            def do_GET(self) -> None:  # noqa: N802
                path = urlparse(self.path).path
                if path in {"/v1/models", "/models"}:
                    self._json(200, {"object": "list", "data": [{"id": "corridor-script", "object": "model"}]})
                    return
                self._json(404, {"error": {"message": "not found"}})

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b"{}"
                try:
                    body = json.loads(raw.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    body = {}
                path = urlparse(self.path).path
                with model._lock:
                    model.requests.append({"path": path, "body": body, "at": time.monotonic()})
                    del model.requests[:-KEPT_REQUESTS]
                    handler = model.handler
                    transcript = model.transcript
                    fail_speech = model.fail_speech
                    refuse_interactions = model.refuse_interactions
                if path.rstrip("/").endswith("/interactions"):
                    if refuse_interactions:
                        self._json(400, {"error": {"message": "scripted transcription refusal"}})
                        return
                    self._json(
                        200,
                        {
                            "status": "completed",
                            "steps": [
                                {
                                    "type": "model_output",
                                    "content": [{"type": "text", "text": transcript}],
                                }
                            ],
                        },
                    )
                    return
                if path.endswith(":generateContent") or ":generateContent" in path:
                    modalities = (body.get("generationConfig") or {}).get("responseModalities") or []
                    if fail_speech and "AUDIO" in modalities:
                        self._json(500, {"error": {"message": "scripted speech failure"}})
                        return
                    if "AUDIO" not in modalities:
                        self._json(
                            200,
                            {"candidates": [{"content": {"parts": [{"text": transcript}]}}]},
                        )
                        return
                    import base64

                    pcm = tone_pcm(0.2) * (1 + len(body["contents"][0]["parts"][0]["text"]) // 3)  # As long as a voice takes: 15 letters a second.
                    self._json(
                        200,
                        {
                            "candidates": [
                                {
                                    "content": {
                                        "parts": [
                                            {
                                                "inlineData": {
                                                    "mimeType": "audio/L16;rate=24000",
                                                    "data": base64.b64encode(pcm).decode("ascii"),
                                                }
                                            }
                                        ]
                                    }
                                }
                            ]
                        },
                    )
                    return
                if path not in {"/v1/chat/completions", "/chat/completions"}:
                    self._json(404, {"error": {"message": f"no route {path}"}})
                    return
                try:
                    reply = handler(body)
                except Exception as exc:  # pragma: no cover
                    self._json(500, {"error": {"message": str(exc)}})
                    return
                status = int(reply.get("status") or 200)
                if status != 200:
                    self._json(status, {"error": {"message": reply.get("error") or "scripted error"}})
                    return
                if body.get("stream"):
                    self._stream(reply)
                    return
                self._json(200, completion_payload(reply))

            def _json(self, status: int, payload: dict[str, Any]) -> None:
                data = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _stream(self, reply: dict[str, Any]) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                for chunk in stream_chunks(reply):
                    self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode("utf-8"))
                    self.wfile.flush()
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()

        self._httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="fake-gemini", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    def reset(self, handler: HandlerFn | None = None) -> None:
        with self._lock:
            self.requests.clear()
            self.handler = handler or demo_handler
            self.transcript = "Hello."
            self.fail_speech = False
            self.refuse_interactions = False

    def tool_lists(self) -> list[list[str]]:
        out = []
        for item in self.requests:
            tools = (item.get("body") or {}).get("tools") or []
            names = []
            for tool in tools:
                if isinstance(tool, dict):
                    fn = tool.get("function") if isinstance(tool.get("function"), dict) else tool
                    name = fn.get("name")
                    if name:
                        names.append(str(name))
            if names:
                out.append(names)
        return out


_FAKE: FakeGemini | None = None


def start_fake() -> FakeGemini:
    global _FAKE
    if _FAKE is None:
        _FAKE = FakeGemini()
        _FAKE.start()
    return _FAKE


def stop_fake() -> None:
    global _FAKE
    if _FAKE is not None:
        _FAKE.stop()
        _FAKE = None


def get_fake() -> FakeGemini | None:
    return _FAKE
