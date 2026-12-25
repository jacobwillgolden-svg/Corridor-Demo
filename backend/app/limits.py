"""Public-call limits: origin, concurrency and daily minutes."""

from __future__ import annotations

import threading
from collections import defaultdict
from urllib.parse import urlparse

from app import config
from app.backup import gemini_out
from app.config import DAILY_CAPS_FILE, FREE_TALK_SECONDS_EACH, FREE_TALK_SECONDS_PER_DAY, LIVE_MINUTES_PER_DAY, MAX_CALLS, MAX_CALLS_EACH, MAX_LIVE_CALLS
from app.daily import DailyCap, Store, VoiceBudget

_LOCK = threading.Lock()
_LIVE: dict[str, object] = {}  # Who is on a live call: address and call. One each.
_CALLS: dict[str, int] = defaultdict(int)
_STORE = Store(DAILY_CAPS_FILE)
tts = VoiceBudget(_STORE)
_LIVE_CAP = DailyCap("live", LIVE_MINUTES_PER_DAY * 60, float("inf"), _STORE)
_TALK_CAP = DailyCap("free_talk", FREE_TALK_SECONDS_PER_DAY, FREE_TALK_SECONDS_EACH, _STORE)


def talk_refused(address: str) -> str:
    """Why a call without Gemini's answers can't have the microphone: "site" or "visitor" (used up today), "off", or ""."""
    if config.use_fake_model() or gemini_out():
        return "off"
    return _TALK_CAP.refusal(address)


def talked(address: str, seconds: float) -> None:
    _TALK_CAP.use(seconds, address)


def origin_allowed(origin: str | None, host: str | None) -> bool:
    if not host:
        return False
    if not origin:
        # Same-process tests and health probes may omit Origin. Browsers send it.
        return host.split(":")[0] in {"127.0.0.1", "localhost", "testserver"}
    parsed = urlparse(origin)
    origin_host = parsed.netloc or parsed.path
    return origin_host.lower() == host.lower()


def live_allowed() -> tuple[bool, str]:
    with _LOCK:
        if len(_LIVE) >= MAX_LIVE_CALLS:
            return False, "The line is full. Try again in a moment."
    return (False, "Live minutes for today are used up.") if _LIVE_CAP.refusal() else (True, "")


def begin_call(address: str) -> bool:
    """Demo calls cost no model money, but each one holds an agent: take only so many at once."""
    with _LOCK:
        if sum(_CALLS.values()) >= MAX_CALLS or _CALLS[address] >= MAX_CALLS_EACH:
            return False
        _CALLS[address] += 1
        return True


def end_call(address: str) -> None:
    with _LOCK:
        _CALLS[address] -= 1
        if _CALLS[address] <= 0:
            del _CALLS[address]


def live_call(address: str) -> object | None:
    with _LOCK:
        return _LIVE.get(address)


def begin_live(address: str, call: object) -> None:
    with _LOCK:
        _LIVE[address] = call


def free_live(address: str, call: object) -> None:
    """The visitor's next call may have the place by now, and keeps it."""
    with _LOCK:
        if _LIVE.get(address) is call:
            del _LIVE[address]


def end_live(address: str, call: object, seconds: float) -> None:
    free_live(address, call)
    _LIVE_CAP.use(seconds)


def reset_for_tests() -> None:
    global tts
    tts = VoiceBudget(Store(None))
    with _LOCK:
        _CALLS.clear()
        _LIVE.clear()
    for cap in (_LIVE_CAP, _TALK_CAP):
        cap.store, cap._day, cap._used, cap._by = Store(None), "", 0.0, {}
