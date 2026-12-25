from __future__ import annotations

import asyncio
import gzip
import ipaddress
import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.exceptions import HTTPException
from starlette.requests import HTTPConnection

from app import stock, tracing
from app.config import CALL_SECONDS, FRONTEND_DIST, STILL_THERE_SECONDS, use_fake_model
from app.backup import gemini_out
from app.fake_gemini import start_fake
from app.gemini import warm_up
from app.daily import opens_at
from app.hermes_runtime import clear_old_files, startup_check, warm_up as warm_hermes
from app.limits import (
    begin_call,
    begin_live,
    end_call,
    end_live,
    free_live,
    live_allowed,
    live_call,
    origin_allowed,
    talk_refused,
)
from app.session import CallSession
from app.ticker import get_ticker
from app.transport.browser import BrowserAudioTransport


@asynccontextmanager
async def _until_it_stops(_app: FastAPI):
    yield
    await asyncio.to_thread(tracing.stop)


app = FastAPI(title="Corridor", docs_url=None, redoc_url=None, openapi_url=None, lifespan=_until_it_stops)


def _make_his_lines() -> None:
    warm_up()
    stock.fill()


def _boot() -> None:
    tracing.start()  # First: it imports, and nothing else may be importing yet.
    old_files = clear_old_files()  # Before Hermes opens them.
    start_fake()
    startup_check()
    ours = logging.getLogger("corridor")  # Hermes turns the root logger down, and ours has to be seen in the server's log.
    if not ours.handlers:
        ours.addHandler(logging.StreamHandler())
        ours.propagate = os.getenv("PYTEST_VERSION") is not None
    ours.info(old_files)
    if not use_fake_model():
        warm_hermes()  # Before the threads below, which import as well.
        threading.Thread(target=_make_his_lines, daemon=True).start()


_boot()


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/ticker")
def ticker() -> Response:
    return JSONResponse(get_ticker().snapshot(), headers={"Cache-Control": "no-store"})


@app.get("/api/rates/{code}")
def rate(code: str, days: str = "") -> Response:
    """The rate now, with the last month of daily values, or with `days=365` the last year."""
    try:
        payload = get_ticker().rate_detail(code, year=days == "365")
    except KeyError:
        return _plain(404)
    return JSONResponse(payload, headers={"Cache-Control": "no-store"})


def _address(connection: HTTPConnection) -> str:
    address = connection.client.host if connection.client else "unknown"
    if os.getenv("RAILWAY_ENVIRONMENT_ID"):  # Railway's edge writes this header itself, over any the visitor sends.
        address = connection.headers.get("x-real-ip") or address
    try:
        found = ipaddress.ip_address(address)
    except ValueError:
        return address
    if found.version == 4:
        return address
    # A home or a phone has a whole network of these, and is one visitor.
    return str(found.ipv4_mapped or ipaddress.ip_network((int(found) >> 64 << 64, 64)))


def _next_is_live() -> bool:
    return not use_fake_model() and not gemini_out() and live_allowed()[0]


@app.get("/api/hours")
def hours(request: Request) -> Response:
    """Whether he can listen to this visitor now, so the page doesn't ask for a microphone nobody will hear."""
    closed = "" if _next_is_live() else talk_refused(_address(request))
    return JSONResponse({"mic": not closed, "why": closed, "opens": opens_at()}, headers={"Cache-Control": "no-store"})


ONE_EACH = "There's already a call from your connection, maybe in another tab. End that one, then call again."


async def _first_start(socket: WebSocket) -> dict | None:
    try:
        message = await asyncio.wait_for(socket.receive(), timeout=10)
    except (WebSocketDisconnect, asyncio.TimeoutError):
        return None
    if message.get("type") == "websocket.disconnect":
        return None
    text = message.get("text")
    if not text:
        return {}
    try:
        payload = json.loads(text)
    except (ValueError, RecursionError):
        return {}
    return payload if isinstance(payload, dict) else {}


async def _serve_call(socket: WebSocket) -> None:
    from app import hermes_runtime

    host = socket.headers.get("host")
    origin = socket.headers.get("origin")
    if not origin_allowed(origin, host):
        await socket.close(code=1008)
        return
    await socket.accept()
    start = await _first_start(socket)
    if start is None:
        return
    address = _address(socket)
    if not hermes_runtime.CALLS_ALLOWED:
        await socket.send_json({"type": "denied", "text": "The desk is closed for a moment. Try again soon."})
        await socket.close()
        return
    if not begin_call(address):
        await socket.send_json({"type": "denied", "text": "The line is full. Try again in a moment."})
        await socket.close()
        return
    try:
        await _take_call(socket, address)
    finally:
        end_call(address)


async def _still_there(address: str, call: CallSession) -> bool:
    """Whether the page of this call still reports. One that was reloaded may be about to end."""
    await asyncio.sleep(min(0.5, STILL_THERE_SECONDS / 4))
    heard, until = call.heard, time.monotonic() + STILL_THERE_SECONDS
    while live_call(address) is call and time.monotonic() < until:
        if call.heard != heard:
            return True
        await asyncio.sleep(0.05)
    return False


async def _on_another_call(address: str) -> bool:
    """A visitor has one live call at a time. One whose page is gone makes room for the next at once."""
    while call := live_call(address):
        if await _still_there(address, call):
            return True
        call.lost.set()
        free_live(address, call)
    return False


async def _take_call(socket: WebSocket, address: str) -> None:
    configured = not use_fake_model()
    transport = BrowserAudioTransport(socket)
    if configured and await _on_another_call(address):
        await transport.send_event({"type": "denied", "text": ONE_EACH})
        await transport.close()
        return
    session = CallSession(transport, call_seconds=CALL_SECONDS, address=address)
    wants_live = _next_is_live()  # Nothing is waited for from here to begin_live, so two calls can't both find it free.
    if wants_live:
        begin_live(address, session)
    started = time.monotonic()
    try:
        await session.run(live=wants_live, backup=configured and not wants_live)
    finally:
        if wants_live:
            end_live(address, session, time.monotonic() - started)


@app.websocket("/ws/call")
async def call_socket(socket: WebSocket) -> None:
    await _serve_call(socket)


_SQUEEZE = {
    ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
    ".svg": "image/svg+xml", ".glb": "model/gltf-binary",
}


def _mount_frontend(application: FastAPI) -> None:
    dist = Path(FRONTEND_DIST).resolve()
    # Only files that were in the built page when the server started. A path is looked up, never opened.
    files = {item.relative_to(dist).as_posix(): item for item in dist.rglob("*") if item.is_file()} if dist.exists() else {}
    # The globes' models are megabytes as they are. Each file goes out whole until its squeezed copy is ready.
    small: dict[str, bytes] = {}

    def squeeze() -> None:
        for path, item in files.items():
            if item.suffix in _SQUEEZE:
                small[path] = gzip.compress(item.read_bytes(), 9)

    threading.Thread(target=squeeze, daemon=True).start()

    @application.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def page(path: str, request: Request):
        if path not in files:
            if "index.html" not in files or "." in path.rsplit("/", 1)[-1] or path.startswith(("api/", "assets/")):
                return _plain(404)
            path = "index.html"
        kept = {"Cache-Control": "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"}
        kind = _SQUEEZE.get(files[path].suffix)
        if kind is None:
            return FileResponse(files[path], headers=kept)
        kept["Vary"] = "Accept-Encoding"
        if path not in small or "gzip" not in request.headers.get("accept-encoding", ""):
            return FileResponse(files[path], media_type=kind, headers=kept)
        return Response(small[path], media_type=kind, headers=kept | {"Content-Encoding": "gzip"})


def _plain(status: int) -> PlainTextResponse:
    return PlainTextResponse("Nothing here.\n" if status < 500 else "Try again in a moment.\n", status_code=status)


_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
    "Strict-Transport-Security": "max-age=31536000",
    "X-Robots-Tag": "noindex",
    # WebAssembly is for the decoder of the globes' models.
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "script-src 'self' blob: 'wasm-unsafe-eval'; worker-src 'self' blob:; connect-src 'self' ws: wss: data: blob:; font-src 'self' data:; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
}


def _harden(application: FastAPI) -> None:
    @application.exception_handler(HTTPException)
    async def refused(_request, exc: HTTPException):
        return _plain(exc.status_code)

    @application.exception_handler(Exception)
    async def broke(_request, _exc: Exception):
        return _plain(500)

    @application.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers.update(_HEADERS)
        return response


def create_app(live_model=None) -> FastAPI:
    application = FastAPI(title="Corridor", docs_url=None, redoc_url=None, openapi_url=None)
    application.state.live_model = live_model
    start_fake()
    startup_check()

    @application.get("/api/health")
    def health_inner() -> dict:
        return health()

    @application.get("/api/ticker")
    def ticker_inner() -> Response:
        return ticker()

    @application.get("/api/rates/{code}")
    def rate_inner(code: str, days: str = "") -> Response:
        return rate(code, days)

    @application.websocket("/ws/call")
    async def call_inner(socket: WebSocket) -> None:
        await _serve_call(socket)

    _harden(application)
    _mount_frontend(application)
    return application


_harden(app)
_mount_frontend(app)
