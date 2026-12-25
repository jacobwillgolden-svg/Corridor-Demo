"""The server's first seconds: the page is there at once, and a call that comes too early waits for the desk behind it."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

BACKEND = Path(__file__).resolve().parents[1]


class Server:
    def __init__(self, folder: Path, **more: str):
        with socket.socket() as free, socket.socket() as other:
            free.bind(("127.0.0.1", 0))
            other.bind(("127.0.0.1", 0))
            self.port, fake = free.getsockname()[1], other.getsockname()[1]
        dist = folder / "dist"
        (dist / "assets").mkdir(parents=True)
        (dist / "index.html").write_text("<p>page</p><script>first()</script>")
        (dist / "assets" / "a-1b2c.js").write_text("second()")
        own = {"FRONTEND_DIST": dist, "DATABASE_PATH": folder / "corridor.db", "HERMES_HOME": folder / "hermes", "FAKE_MODEL_PORT": fake}
        self.log = open(folder / "log.txt", "w+")
        self.began = time.monotonic()
        self.process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.door:app", "--port", str(self.port), "--log-level", "warning"],
            cwd=BACKEND, env=os.environ | {name: str(value) for name, value in own.items()} | more, stdout=self.log, stderr=self.log,
        )

    def get(self, path: str, wait: float = 20):
        """The answer, as soon as there is somebody to give one."""
        until = time.monotonic() + wait
        while True:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=wait) as answer:
                    return answer.read().decode(), {name.lower(): value for name, value in answer.headers.items() if name.lower() != "date"}
            except ConnectionError, urllib.error.URLError:
                if time.monotonic() > until or self.process.poll() is not None:
                    raise
                time.sleep(0.02)

    def stop(self):
        self.process.send_signal(signal.SIGTERM)
        self.process.wait(20)
        self.log.close()


def test_the_page_is_there_before_the_desk_and_a_call_waits_for_it(tmp_path):
    server = Server(tmp_path)
    try:
        page, headers = server.get("/")
        script, _ = server.get("/assets/a-1b2c.js")
        there = time.monotonic() - server.began
        assert "first()" in page and script == "second()"
        with connect(f"ws://127.0.0.1:{server.port}/ws/call", open_timeout=30) as line:
            open_after = time.monotonic() - server.began
            assert there < open_after / 2, f"the page after {there:.1f} s, the desk after {open_after:.1f} s"
            line.send(json.dumps({"type": "start"}))
            for _ in range(10):
                if (said := json.loads(line.recv(timeout=10)))["type"] == "ready":
                    break
            assert said["type"] == "ready"
        assert json.loads(server.get("/api/health")[0]) == {"ok": True}
        again, later = server.get("/")
        assert (again, later) == (page, headers), "whoever sends it, it's the same page with the same headers"
        assert "'sha256-" in headers["content-security-policy"] and headers["cache-control"] == "no-cache"
    finally:
        server.stop()
    assert server.process.returncode in (0, -signal.SIGTERM)


def test_a_server_whose_desk_can_t_open_doesn_t_stay_up_and_say_nothing(tmp_path):
    with socket.create_server(("127.0.0.1", 0)) as taken:  # The port that the desk's stand-in for the model wants.
        server = Server(tmp_path, FAKE_MODEL_PORT=str(taken.getsockname()[1]))
        assert server.process.wait(30) == 1
    server.log.seek(0)
    assert "Address already in use" in server.log.read()
    server.log.close()
