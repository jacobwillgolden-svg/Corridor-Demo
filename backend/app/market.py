"""Keyless reference rates and daily history, shared by calls and the rate API."""

from __future__ import annotations

import random
import threading
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

import httpx

from app.clock import Clock, SystemClock
from app.config import live_rates_enabled
from app.seed import COINS, CORRIDORS

RATES_URL = "https://api.frankfurter.dev/v2/rates"
FIAT_CODES = tuple(sorted({c["receive_currency"] for c in CORRIDORS.values()}))
COIN_CODES = ("BTC", "ETH")  # USDT and USDC have one source there, for non-commercial use only. So they stay made up, near a dollar.
RATED_CODES = frozenset(FIAT_CODES + COIN_CODES)
_STABLECOINS = COINS.keys() - COIN_CODES

REFRESH_SECONDS = 3600
HISTORY_REFRESH_SECONDS = 21600  # Asked for once a day, a value that came out a little later would be missing until the next.
RETRY_SECONDS = 900  # When no answer came.
RATE_LIMIT_BACKOFF_SECONDS = 900
# How far back the graph goes, in days before today.
MONTH_DAYS = 30
YEAR_DAYS = 364


@dataclass(frozen=True)
class RateRecord:
    rate: float
    as_of: str
    missed: bool = False


def _price(code: str, value: Any) -> float | None:
    """A currency's units for a dollar. For a coin the source says how much of it a dollar buys, and we want the dollars for one."""
    if isinstance(value, bool):
        return None
    try:
        rate = round(1 / float(value), 2) if code in COIN_CODES else float(value)
    except (ArithmeticError, TypeError, ValueError):
        return None
    # Reject underflow at ticker precision and implausible magnitudes for these pairs.
    return rate if 0.1 <= rate <= 1e9 else None


def _read(row: dict) -> tuple[str, date, float] | None:
    code = row.get("quote")
    if row.get("base") != "USD" or not isinstance(code, str) or code not in RATED_CODES:
        return None
    try:
        day = date.fromisoformat(row.get("date"))
    except (TypeError, ValueError):
        return None
    rate = _price(code, row.get("rate"))
    return (code, day, rate) if rate else None


def _series_decimals(value: float) -> int:
    return 2 if value >= 1000.0 else 4


def simulated_history(code: str, anchor: float, today: date) -> dict[str, Any]:
    """A made-up month that ends on the current anchor rate, the same all day. There is no made-up year."""
    key = code.upper()
    decimals = _series_decimals(anchor)
    if key == "PAB" or key in _STABLECOINS:
        step_pct, max_pct = 0.00025, 0.0009
    elif key in COIN_CODES:
        step_pct, max_pct = 0.012, 0.045
    else:
        step_pct, max_pct = 0.0035, 0.014

    rng = random.Random(f"corridor-series:{key}:{today.isoformat()}")
    # Walk backwards from the anchor so the series ends cleanly at today's rate.
    values = [anchor]
    current = anchor
    low = anchor * (1.0 - max_pct)
    high = anchor * (1.0 + max_pct)
    for _ in range(MONTH_DAYS):
        shock = rng.uniform(-step_pct, step_pct) * anchor
        pull = 0.12 * (anchor - current)
        current = min(high, max(low, current + shock + pull))
        values.append(current)
    values.reverse()

    start = today - timedelta(days=MONTH_DAYS)
    return {
        "series": [
            {"date": (start + timedelta(days=idx)).isoformat(), "rate": round(val, decimals)}
            for idx, val in enumerate(values)
        ],
        "series_source": "simulated", "series_provider": "simulator", "series_as_of": today.isoformat(),
        "history_days": 0,
    }


class MarketRates:
    """Reserve a refresh before I/O. Concurrent readers can still use cached rates."""

    def __init__(self, clock: Clock | None = None, transport: httpx.MockTransport | None = None,
                 enabled: bool | None = None) -> None:
        self._clock = clock or SystemClock()
        self._transport = transport
        self._enabled = enabled
        self._lock = threading.Lock()
        self._rates: dict[str, RateRecord] = {}
        self._series: dict[str, dict[date, float]] = {}
        self._due: dict[str, float] = {}
        self._busy: set[str] = set()
        self._backoff = 0.0

    def _is_enabled(self) -> bool:
        if self._enabled is False:
            return False
        return live_rates_enabled() or (self._enabled is True and isinstance(self._transport, httpx.MockTransport))

    def _fetch(self, key: str, interval: int, params: dict, consume: Callable[[list[dict]], None]) -> None:
        now = self._clock.now()
        with self._lock:
            if key in self._busy or now < max(self._due.get(key, 0), self._backoff):
                return
            self._busy.add(key)
            self._due[key] = now + interval

        status = 0
        try:
            with httpx.Client(timeout=4, transport=self._transport, trust_env=False) as client:
                response = client.get(RATES_URL, params={"base": "USD", **params})
            status = response.status_code
            if status == 429:
                try:
                    wait = float(response.headers.get("Retry-After", "0"))
                except ValueError:
                    wait = 0
                wait = max(RATE_LIMIT_BACKOFF_SECONDS, min(wait, 21600))
                with self._lock:
                    self._backoff = self._clock.now() + wait
            payload = response.json() if status == 200 else []
            consume([row for row in payload if isinstance(row, dict)] if isinstance(payload, list) else [])
        except Exception:
            # Client, decoding and schema errors all count as a missed update.
            # Never log exceptions, headers or provider payloads.
            status = 0
            consume([])
        finally:
            with self._lock:
                self._busy.remove(key)
                if status in (0, 429) or status >= 500:  # No answer, so it's worth asking again soon. A refusal is an answer.
                    self._due[key] = now + min(interval, RETRY_SECONDS)

    def refresh_if_due(self, code: str | None = None) -> None:
        if not self._is_enabled():
            return
        today = datetime.fromtimestamp(self._clock.now(), timezone.utc).date()
        if code is None or code in FIAT_CODES:
            day = today - timedelta(days=max(0, today.weekday() - 4))  # Friday's at a weekend, when no bank sets any.
            params = {"quotes": ",".join(FIAT_CODES), **({"date": day.isoformat()} if day < today else {})}
            self._fetch("currencies", REFRESH_SECONDS, params, lambda rows: self._newest(FIAT_CODES, rows, day))
        if code is None or code in COIN_CODES:
            self._fetch("coins", REFRESH_SECONDS, {"quotes": ",".join(COIN_CODES)}, lambda rows: self._newest(COIN_CODES, rows, today))

    def _newest(self, codes: tuple[str, ...], rows: list[dict], until: date) -> None:
        fresh = {}
        for row in rows:
            code, day, rate = _read(row) or ("", until, 0.0)
            if code not in codes or day > until or (code in FIAT_CODES and day.weekday() >= 5):
                continue
            if code not in fresh or day.isoformat() >= fresh[code].as_of:
                fresh[code] = RateRecord(rate, day.isoformat())
        self._update(codes, fresh)

    def _update(self, codes: tuple[str, ...], fresh: dict[str, RateRecord]) -> None:
        with self._lock:
            for code in codes:
                old = self._rates.get(code)
                if code in fresh and (not old or fresh[code].as_of >= old.as_of):
                    self._rates[code] = fresh[code]
                elif old:
                    self._rates[code] = replace(old, missed=True)

    def all_rate_metas(self) -> dict[str, dict[str, Any]]:
        if not self._is_enabled():
            return {}
        today = datetime.fromtimestamp(self._clock.now(), timezone.utc).date().isoformat()
        with self._lock:
            records = self._rates.copy()
        result = {}
        for code, record in records.items():
            stale = record.missed or record.as_of != today  # Mostly so for a coin: a day's price comes out in the night after it.
            result[code] = {
                "rate": record.rate, "source": "last" if stale else "live", "provider": "frankfurter", "as_of": record.as_of, "stale": stale,
            }
        return result

    def _history(self, key: str, start: date, today: date, rows: list[dict]) -> None:
        read = (_read(row) for row in rows)
        points = {day: rate for code, day, rate in filter(None, read) if code == key and start <= day <= today}
        with self._lock:
            if len(points) >= 2:  # One that is missed leaves what there was.
                self._series[key] = points

    def get_history(self, key: str, anchor: float, year: bool = False) -> dict[str, Any]:
        """The daily values of the last month, or year. `history_days`: how far back the real ones go. `history_coming`: this one is made
        up, and the real one is on its way to somebody who asked first."""
        today = datetime.fromtimestamp(self._clock.now(), timezone.utc).date()
        coming = False
        if self._is_enabled() and key in RATED_CODES:
            start = today - timedelta(days=YEAR_DAYS)
            params = {"quotes": key, "from": start.isoformat(), "to": today.isoformat()}
            self._fetch(key, HISTORY_REFRESH_SECONDS, params, lambda rows: self._history(key, start, today, rows))
            with self._lock:
                points = self._series.get(key, {})
                coming = key in self._busy
            real = sorted(day for day in points if start <= day <= today)
            days = real if year else [day for day in real if day >= today - timedelta(days=MONTH_DAYS)]
            if len(days) >= 2:
                return {
                    "series": [{"date": day.isoformat(), "rate": points[day]} for day in days],
                    "series_source": "live", "series_provider": "frankfurter",
                    "series_as_of": days[-1].isoformat(), "history_days": (today - real[0]).days,
                }
        return {**simulated_history(key, anchor, today), "history_coming": coming}
