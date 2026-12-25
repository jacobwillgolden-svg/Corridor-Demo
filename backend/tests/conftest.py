import atexit
import os
import shutil
import socket
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OWN = tempfile.mkdtemp(prefix="corridor-tests-")  # Its own files and port, so two runs at once don't meet.
atexit.register(shutil.rmtree, OWN, ignore_errors=True)
with socket.socket() as _free:
    _free.bind(("127.0.0.1", 0))
    PORT = _free.getsockname()[1]
os.environ["FAKE_MODEL"] = "1"
os.environ["CALL_SECONDS"] = "40"
os.environ["DATABASE_PATH"] = str(Path(OWN) / "corridor.db")
os.environ["HERMES_HOME"] = str(Path(OWN) / "hermes")
os.environ["FAKE_MODEL_PORT"] = str(PORT)
os.environ["EARS_URL"] = ""
os.environ["SAID_DIR"] = ""
for _name in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL"):
    os.environ[_name] = ""  # Not popped, or a .env could bring them back. No test ever writes to a real project.
os.environ.pop("GEMINI_API_KEY", None)
os.environ.pop("GOOGLE_API_KEY", None)

import pytest

from app.fake_gemini import start_fake, stop_fake


@pytest.fixture(scope="session", autouse=True)
def _fake_gemini():
    fake = start_fake()
    fake.reset()
    yield fake
    stop_fake()


@pytest.fixture(autouse=True)
def _a_beep_is_a_voice(monkeypatch):
    """The stand-in for Google's voice beeps, however long the line is. test_whole_lines.py has a voice that breaks off."""
    monkeypatch.setattr("app.whole_voice.whole", lambda read, sound: True)


@pytest.fixture(autouse=True)
def _isolated_ticker(monkeypatch):
    # A longer suite must not advance the shared walk in unrelated quote tests.
    from app import ticker
    from app.clock import FakeClock
    from app.market import MarketRates

    clock = FakeClock()
    monkeypatch.setattr(ticker, "_DEFAULT_TICKER", ticker.Ticker(clock=clock, market=MarketRates(clock=clock)))


@pytest.fixture(autouse=True)
def _reset_fake(_fake_gemini, monkeypatch):
    from app import limits
    from app.daily import Store, VoiceBudget

    monkeypatch.setattr(limits, "tts", VoiceBudget(Store(None)))
    _fake_gemini.reset()
    yield
    _fake_gemini.reset()
