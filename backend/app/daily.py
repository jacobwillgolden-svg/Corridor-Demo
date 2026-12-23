"""What was used today, kept in a file, so a new deploy doesn't hand everybody a fresh allowance.

The file belongs on a volume (next to the call log, unless DAILY_CAPS_FILE says otherwise). Addresses are never written: each is
hashed with a random salt kept in the same file. A broken disk must not cost a call, so nothing here raises.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

log = logging.getLogger("corridor.daily")

try:
    PACIFIC = ZoneInfo("America/Los_Angeles")
except ZoneInfoNotFoundError:
    PACIFIC = None


def pacific_day(now: float) -> str:
    if PACIFIC:
        return datetime.fromtimestamp(now, PACIFIC).date().isoformat()
    # Windows without tzdata. Since 2007 the change is at 02:00 local on
    # March's second Sunday (10 UTC) and November's first Sunday (09 UTC).
    utc = datetime.fromtimestamp(now, timezone.utc)
    march = datetime(utc.year, 3, 8, 10, tzinfo=timezone.utc)
    november = datetime(utc.year, 11, 1, 9, tzinfo=timezone.utc)
    start = march + timedelta(days=6 - march.weekday())
    end = november + timedelta(days=6 - november.weekday())
    return (utc - timedelta(hours=7 if start <= utc < end else 8)).date().isoformat()


class Store:
    def __init__(self, path: Path | None) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._data: dict[str, Any] = {}
        self.readable = True
        try:
            if path and path.exists():
                found = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(found, dict) or not isinstance(found.get("caps"), dict):
                    raise ValueError("missing limits")
                self._data = found
        except (OSError, ValueError) as exc:
            self.readable = False
            log.warning("could not read today's limits: %s", type(exc).__name__)
        if not isinstance(self._data.get("salt"), str) or not self._data["salt"]:
            self._data["salt"] = secrets.token_hex(16)
        if not isinstance(self._data.get("caps"), dict):
            self._data["caps"] = {}

    def hashed(self, who: str) -> str:
        return hmac.new(self._data["salt"].encode(), who.encode("utf-8", "replace"), hashlib.sha256).hexdigest()[:24]

    def load(self, name: str, day: str) -> tuple[float, dict[str, float]]:
        kept = self._data["caps"].get(name)
        if not isinstance(kept, dict) or kept.get("day") != day or not isinstance(kept.get("each"), dict):
            return 0.0, {}
        each = {str(who): float(used) for who, used in kept["each"].items() if isinstance(used, (int, float)) and used > 0}
        total = kept.get("total")
        return (float(total) if isinstance(total, (int, float)) and total >= 0 else sum(each.values())), each

    def save(self, name: str, day: str, total: float, each: dict[str, float]) -> None:
        with self._lock:
            rounded = {who: round(used, 2) for who, used in each.items()}
            self._data["caps"][name] = {"day": day, "total": round(total, 2), "each": rounded}
            self._write()

    def _write(self) -> bool:
        if not self.path:
            return True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            new = self.path.with_name(f"{self.path.name}.tmp")
            new.write_text(json.dumps(self._data, separators=(",", ":")), encoding="utf-8")
            os.replace(new, self.path)
            return True
        except OSError as exc:
            log.warning("could not save today's limits: %s", type(exc).__name__)
            return False


class VoiceBudget:
    """One server process. Only dispatches and refusals outlive a call."""

    DAILY = 100
    MINUTE = 10
    HEADROOM = 5

    def __init__(self, store: Store, clock=time.time) -> None:
        self.store, self.clock = store, clock
        self._calls: dict[str, str] = {}
        if not store.readable:
            # A later UTC cap write can replace a broken file. Keep the uncertain day across that restart.
            store._data["tts_unreadable_day"] = pacific_day(clock())

    def _entry(self, model: str) -> dict:
        now = self.clock()
        day = pacific_day(now)
        caps = self.store._data["caps"]
        key = f"tts/{model}"
        entry = caps.get(key)
        if key in caps and not (
            isinstance(entry, dict) and isinstance(entry.get("day"), str)
            and type(entry.get("total")) is int and entry["total"] >= 0
            and isinstance(entry.get("spent"), bool) and isinstance(entry.get("recent"), list)
            and all(isinstance(t, (int, float)) for t in entry["recent"])
        ):
            log.warning("unreadable voice budget for %s", model)
            entry = caps[key] = {"day": day, "total": 0, "spent": True, "recent": []}
        entry = entry or {}
        recent = [t for t in entry.get("recent", []) if t > now - 60]
        if entry.get("day") != day:
            uncertain = self.store._data.get("tts_unreadable_day") == day
            entry = caps[key] = {"day": day, "total": 0, "spent": uncertain}
        entry["recent"] = recent
        return entry

    def _room(self, model: str, entry: dict, new_call: bool, *, dispatch: bool = False) -> bool:
        calls = list(self._calls.values()).count(model) if new_call else 0
        reserve = (calls + 1) * self.HEADROOM if new_call else 0
        # A probe or uncached greeting must still leave room for admission after it is charged.
        extra = 1 if new_call and dispatch else 0
        return (not entry["spent"] and entry["total"] + reserve + extra <= self.DAILY
                and entry["total"] < self.DAILY and len(entry["recent"]) + calls + extra < self.MINUTE)

    def available(self, model: str, *, new_call: bool = False) -> bool:
        with self.store._lock:
            return self._room(model, self._entry(model), new_call)

    def back_at(self, model: str, *, new_call: bool = False) -> str:
        """When Google counts anew, if today's requests are used up. Empty: they aren't, and only this minute is full."""
        with self.store._lock:
            entry = self._entry(model)
            if not entry["spent"] and entry["total"] + (self.HEADROOM if new_call else 1) <= self.DAILY:
                return ""
            now = self.clock()
            today, hour = pacific_day(now), int(now // 3600) + 1
            while pacific_day(hour * 3600) == today:
                hour += 1
            return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(hour * 3600))

    def quiet(self, model: str, most: int) -> bool:
        """Nobody is on the phone, and fewer than `most` of today's requests are used."""
        with self.store._lock:
            entry = self._entry(model)
            return not self._calls and entry["total"] < most and self._room(model, entry, True, dispatch=True)

    def admit(self, model: str, call: str) -> bool:
        with self.store._lock:
            if not self._room(model, self._entry(model), True):
                return False
            self._calls[call] = model
            return True

    def release(self, call: str) -> None:
        with self.store._lock:
            self._calls.pop(call, None)

    def take(self, model: str, *, new_call: bool = False) -> bool:
        with self.store._lock:
            entry = self._entry(model)
            if not self._room(model, entry, new_call, dispatch=True):
                return False
            entry["total"] += 1
            entry["recent"].append(self.clock())
            if self.store._write():
                return True
            entry["total"] -= 1
            entry["recent"].pop()
            return False

    def exhaust(self, model: str) -> None:
        with self.store._lock:
            self._entry(model)["spent"] = True
            self.store._write()


class DailyCap:
    """Seconds used since midnight UTC: by everybody, and by each visitor."""

    def __init__(self, name: str, total: float, each: float, store: Store, clock=time.time) -> None:
        self.name, self.total, self.each, self.store, self.clock = name, total, each, store, clock
        self._lock = threading.Lock()
        self._day = ""
        self._used = 0.0
        self._by: dict[str, float] = {}

    def _today(self) -> None:
        day = time.strftime("%Y-%m-%d", time.gmtime(self.clock()))
        if day != self._day:
            self._day = day
            self._used, self._by = self.store.load(self.name, day)

    def refusal(self, who: str = "") -> str:
        """Why there is no more today: "site", "visitor", or "" while there is some."""
        with self._lock:
            self._today()
            if self._used >= self.total:
                return "site"
            return "visitor" if self._by.get(self.store.hashed(who), 0.0) >= self.each else ""

    def use(self, seconds: float, who: str = "") -> None:
        if seconds <= 0:
            return
        with self._lock:
            self._today()
            key = self.store.hashed(who)
            self._used += seconds
            self._by[key] = self._by.get(key, 0.0) + seconds
            self.store.save(self.name, self._day, self._used, self._by)


def opens_at(now: float | None = None) -> str:
    """The next midnight UTC, when everything above starts again."""
    now = time.time() if now is None else now
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime((now // 86400 + 1) * 86400))
