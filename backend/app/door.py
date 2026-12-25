"""What the server starts with. The desk behind it (app/main.py) takes seconds to load, and a visitor who wakes the server up would look at
nothing for as long. So the built page is sent from the first moment, with its words and its button, and only a call waits for the desk."""

from __future__ import annotations

import asyncio
import importlib
import os
import traceback

from starlette.requests import Request

from app.built_page import BuiltPage
from app.config import FRONTEND_DIST

_page: BuiltPage | None = BuiltPage(FRONTEND_DIST)
_desk = None  # The whole application, once it is loaded. From then on every request is its own.
_open = asyncio.Event()


async def app(scope, receive, send) -> None:
    if scope["type"] == "lifespan":
        await _from_start_to_end(receive, send)
        return
    if _desk is None:
        if scope["type"] == "http" and scope["method"] in ("GET", "HEAD") and not scope["path"].startswith("/api/"):
            answer = _page.answer(scope["path"], Request(scope))
            answer.headers.update(_page.headers)
            await answer(scope, receive, send)
            return
        await _open.wait()
    await _desk(scope, receive, send)


async def _from_start_to_end(receive, send) -> None:
    await receive()
    closing = asyncio.Event()
    desk = asyncio.create_task(_keep_the_desk(closing))
    await send({"type": "lifespan.startup.complete"})
    await receive()
    closing.set()
    await desk
    await send({"type": "lifespan.shutdown.complete"})


async def _keep_the_desk(closing: asyncio.Event) -> None:
    global _desk, _page
    try:
        desk = (await asyncio.to_thread(importlib.import_module, "app.main")).app
    except BaseException:  # A server without its desk is no server, and whoever runs it has to see that.
        traceback.print_exc()
        os._exit(1)
    async with desk.router.lifespan_context(desk):
        _desk, _page = desk, None
        _open.set()
        await closing.wait()
