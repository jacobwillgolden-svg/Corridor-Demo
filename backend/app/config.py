from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from app.seed import DESTINATIONS

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip()
TEXT_MODEL = "gemini-3.8-flash"
# The least thinking the model takes. It refuses "minimal", and Hermes then asked again without a level: it thought at medium,
# within the 400 tokens of the answer, and the turn ran out of time.
REASONING_EFFORT = os.getenv("REASONING_EFFORT", "").strip() or "low"
STT_MODEL = os.getenv("STT_MODEL", "gemini-transcribe-1").strip() or "gemini-transcribe-1"
LISTEN_MODEL = os.getenv("LISTEN_MODEL", "gemini-transcribe-live-1").strip() or "gemini-transcribe-live-1"
STT_VOCABULARY = [
    "CUST-1001",
    "CUST-1002",
    "CUST-1003",
    "CUST-1004",
    "ACH",
    "bitcoin",
    "ether",
    "Ethereum",
    "USDT",
    "Tether",
    "USDC",
    "swap",
    "Ada Obi",
    "Maria Gonzalez",
    "Priya Shah",
    *DESTINATIONS,
    "PAY-24018",
    "PAY-24019",
]
TTS_MODEL = "gemini-3.8-flash-tts"
PREBUILT_VOICE = "Umbriel"
_STYLE = "corporate, brisk pace, read exactly as written"  # Without the last part, the voice once said other words than the text.
TTS_STYLE = os.getenv("TTS_STYLE", _STYLE).strip() or _STYLE
QUOTE_TTL_SECONDS = _int("QUOTE_TTL_SECONDS", 90)
FORCE_FAKE_MODEL = _flag("FAKE_MODEL")
CALL_SECONDS = _int("CALL_SECONDS", 300)
LIVE_MINUTES_PER_DAY = _int("LIVE_MINUTES_PER_DAY", 60)
# Transcription allowance for scripted calls.
FREE_TALK_SECONDS_PER_DAY = _int("FREE_TALK_SECONDS_PER_DAY", 600)  # All visitors together.
FREE_TALK_SECONDS_EACH = _int("FREE_TALK_SECONDS_EACH", 120)
MAX_LIVE_CALLS = _int("MAX_LIVE_CALLS", 2)
MAX_CALLS = _int("MAX_CALLS", 12)
TURN_TIMEOUT_SECONDS = _float("TURN_TIMEOUT_SECONDS", 6.0)
VOICE_TIMEOUT_SECONDS = _float("VOICE_TIMEOUT_SECONDS", 4.0)
MAX_CALLS_EACH = _int("MAX_CALLS_EACH", 4)  # From one address at once.
STILL_THERE_SECONDS = _float("STILL_THERE_SECONDS", 7.0)  # A page on a call reports every 4 seconds. Silent for this long, it's gone.
LOCKED_SECONDS = _float("LOCKED_SECONDS", 120.0)  # After three wrong IDs, also for the same visitor's next call.
QUIET_SECONDS = _float("QUIET_SECONDS", 45.0)  # The page reports every few seconds. After this, nobody is there.
MAX_TURNS = _int("MAX_TURNS", 60)  # Things said in one call. Each one costs a few Gemini requests.
MAX_TEXT_CHARS = _int("MAX_TEXT_CHARS", 500)
MAX_AUDIO_BYTES = _int("MAX_AUDIO_BYTES", 16_000 * 2 * 20)
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(ROOT / "corridor.db")))
DAILY_CAPS_FILE = Path(os.getenv("DAILY_CAPS_FILE", "").strip() or DATABASE_PATH.parent / "daily_caps.json")
SAID_DIR = os.getenv("SAID_DIR", "").strip()  # Lines Google's voice has made. Empty: not kept.
FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST", str(ROOT / "frontend" / "dist")))
HERMES_HOME = Path(os.getenv("HERMES_HOME", str(ROOT / "hermes-home")))
HERMES_SRC = Path(os.getenv("HERMES_SRC", str(ROOT / "hermes" / "src")))
GEMINI_HTTP_BASE = os.getenv("GEMINI_HTTP_BASE", "https://generativelanguage.googleapis.com").rstrip("/")
EARS_URL = os.getenv(  # Empty: every recording is sent in one piece when the caller stops.
    "EARS_URL",
    "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent",
)
EARS_SECONDS = 1.5
FAKE_MODEL_HOST = os.getenv("FAKE_MODEL_HOST", "127.0.0.1")
FAKE_MODEL_PORT = _int("FAKE_MODEL_PORT", 18766)

HELLO = "Payments desk. I'm made of fine print, so you don't have to read any. Who's calling?"
RUSHED = "I can't skip the read-back. It's one sentence. Ready?"
LIMITS = "I don't read limits out, but tell me an amount and I'll say if it's over."
LIMITS_FIRST = "Limits go by customer, so I need to know who you are first."  # Before the ID, when no amount can be over anything.
ENGLISH = "I'm sorry, I only speak English."
FLATTERED = "Kind of you. I still need a clear yes."
MISHEARD = "I didn't catch that. Say it once more?"
AFTER_NO = "Then nothing moves. What would you like to change?"
WHICH_COUNTRY = "Which country are you sending the money to?"
GOODBYE = "That's everything. Mind the paper on your way out."
FAIL_LINE = MISHEARD
CANT_HEAR = "I can't hear you well just now. Type it, and I'll carry on."
OUT_OF_TIME = "That's all the time I have for one call. Nothing more will be sent. Call again whenever you like."
ENOUGH = "That's all I can take in one call. Nothing more will be sent. Call again whenever you like."
MIND_YOUR_WORDS = "Keep it polite, please, or I'll have to end the call."
RUDE_GOODBYE = "I asked you to keep it polite, so I'm ending the call here. Nothing more will be sent."
HANDED_OVER = "This is where a person would take over. It's a demo, so nobody picks up. Anything else I can do?"
CLEAR_YES = "I need a clear yes."
OVER_LIMIT = "That's over the limit on this account. Would you like to send less?"
OVER_LIMIT_SWAP = "That's over the limit on this account. Would you like to swap less?"
OVER_TODAY = "That's more than this account can still send today. Would you like to send less?"
OVER_TODAY_SWAP = "That's more than this account can still swap today. Would you like to swap less?"
SCAM = "Stop a moment, this sounds like a scam. Is it your own idea, or did somebody tell you to?"
SCAM_STOP = "Then I won't send it. Hang up on them, and call the real number yourself."
PICKED = "I compared three ways to do this, and picked the most reliable."
PICKED_TWO = "I compared two ways to do this, and picked the most reliable."
SWAPPED = "The swap is done. Anything else?"
SENT_PLAINLY = "The transfer is sent. Anything else?"
SWAPPED_BUT_LATE = "The swap was done. I was slow to say so."
SENT_BUT_LATE = "The transfer was sent. I was slow to say so."
SENT_BEFORE = "That one was already done, and nothing new went out. Anything else?"  # "Send her the same again", and the model confirmed the old one once more.
GREETING = HELLO


def use_fake_model() -> bool:
    return FORCE_FAKE_MODEL or not GEMINI_API_KEY


def live_rates_enabled() -> bool:
    """Production may opt out. Tests and fake calls never contact providers."""
    if FORCE_FAKE_MODEL or "pytest" in sys.modules or os.getenv("PYTEST_VERSION"):
        return False
    return not os.getenv("LIVE_RATES", "").strip() or _flag("LIVE_RATES")


def use_fake_for(live: bool = False) -> bool:
    """Demo calls stay on the fakes even when a key is set."""
    return use_fake_model() or not live


def gemini_openai_base(live: bool = False) -> str:
    if use_fake_for(live):
        return f"http://{FAKE_MODEL_HOST}:{FAKE_MODEL_PORT}/v1"
    return f"{GEMINI_HTTP_BASE}/v1beta/openai"
