"""The built page as it goes out: small, kept for as long as it's true, and nothing that wasn't built. It needs next to nothing itself, since
app/door.py sends it while the rest of the server is still being loaded."""

from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path

from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

_KINDS = {
    ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".txt": "text/plain",
    ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp", ".avif": "image/avif",
    ".glb": "model/gltf-binary", ".woff2": "font/woff2",
}
_SMALLER = (("br", ".br"), ("gzip", ".gz"))  # The build writes these beside each file that gets smaller. The smallest first.

_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
    "Strict-Transport-Security": "max-age=31536000",
    "X-Robots-Tag": "noindex",
    # WebAssembly is for 3D models that are packed with meshopt. The page has none just now.
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "script-src 'self' blob: 'wasm-unsafe-eval'; worker-src 'self' blob:; connect-src 'self' ws: wss: data: blob:; font-src 'self' data:; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
}


def plain(status: int) -> PlainTextResponse:
    return PlainTextResponse("Nothing here.\n" if status < 500 else "Try again in a moment.\n", status_code=status)


def _taken(accepts: str) -> set[str]:
    """The ways of packing that a browser takes. With q=0 it says that it doesn't."""
    ways = (part.replace(" ", "").lower().partition(";") for part in accepts.split(","))
    return {way for way, _, much in ways if not re.fullmatch(r"q=0(\.0*)?", much)}


class BuiltPage:
    """Only files that were in the built page when the server started. A path is looked up, never opened."""

    def __init__(self, folder: str | Path) -> None:
        dist = Path(folder).resolve()
        self.files = {item.relative_to(dist).as_posix(): item.read_bytes() for item in dist.rglob("*") if item.is_file()} if dist.exists() else {}
        self.small = {path: self.files.pop(path) for path in [*self.files] if path.endswith((".br", ".gz"))}
        self.marks = {path: f'W/"{hashlib.sha256(body).hexdigest()[:20]}"' for path, body in self.files.items()}
        self.headers = _HEADERS | {"Content-Security-Policy": self._policy()}  # For every answer of the server.

    def _policy(self) -> str:
        """The page's first lines of script stand in the page itself, so that a tap is heard before the rest is here. They are let in by their hash."""
        own = re.findall(rb"<script(?![^>]*\ssrc=)[^>]*>(.+?)</script>", self.files.get("index.html", b""), re.DOTALL)
        marks = "".join(f" 'sha256-{base64.b64encode(hashlib.sha256(code).digest()).decode()}'" for code in own)
        return _HEADERS["Content-Security-Policy"].replace("script-src 'self'", f"script-src 'self'{marks}")

    def answer(self, path: str, request: Request) -> Response:
        path = path.removeprefix("/")
        if path not in self.files:
            if "index.html" not in self.files or "." in path.rsplit("/", 1)[-1] or path.startswith(("api/", "assets/")):
                return plain(404)
            path = "index.html"
        # A name in assets/ has a hash of the file in it. Anything else is asked for again each time, and mostly hasn't changed.
        kept = {"Cache-Control": "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache", "ETag": self.marks[path]}
        if any(path + end in self.small for _, end in _SMALLER):
            kept["Vary"] = "Accept-Encoding"
        if self.marks[path] in request.headers.get("if-none-match", ""):
            return Response(status_code=304, headers=kept)
        takes = _taken(request.headers.get("accept-encoding", ""))
        way, end = next(((way, end) for way, end in _SMALLER if way in takes and path + end in self.small), ("", ""))
        if way:
            kept["Content-Encoding"] = way
        body = self.small[path + end] if way else self.files[path]
        return Response(body, media_type=_KINDS.get(Path(path).suffix, "application/octet-stream"), headers=kept)
