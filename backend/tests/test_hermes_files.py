"""What Hermes leaves on the server's disk. It quoted callers in its log, and saved whole requests that failed."""

import os
from pathlib import Path

import pytest

from app.fake_gemini import demo_handler, start_fake
from tests.test_backup import Caller, google  # noqa: F401  (google is a fixture)
from tests.test_failures import misbehaving

ASKED = "I want to send 250 dollars to Panama for Xanthe Quillfeather"
ANSWER = "Marmalade sandwiches are not something this desk sells."


@pytest.mark.parametrize("fail", [None, (400, "bad request"), (500, "it broke")], ids=["answers", "refuses", "breaks"])
async def test_nothing_anybody_said_is_in_its_files(google, fail):  # noqa: F811
    import hermes_logging  # On the path only once Hermes has been loaded.

    home = Path(os.environ["HERMES_HOME"])
    start_fake().reset(misbehaving({"Quillfeather": {"content": ANSWER}}))
    google.fail = fail
    caller = Caller()
    await caller.turn()
    try:
        await caller.says(ASKED)
    finally:
        google.fail = None
        start_fake().reset(demo_handler)
        await caller.hang_up()
    assert google.hits
    hermes_logging.flush_log_queue()
    files = [path for path in home.rglob("*") if path.is_file()]
    found = {path.name for path in files for word in (b"Quillfeather", b"Marmalade") if word in path.read_bytes()}
    assert not found
    assert not list(home.glob("sessions/request_dump_*"))
    assert "agent.turn_context: line " in (home / "logs" / "agent.log").read_text(encoding="utf-8")  # When and where is still there.
