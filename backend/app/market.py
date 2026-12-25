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
from app.seed import CORRIDORS

FX_URL = "https://api.frankfurter.dev/v2/rates"
COIN_URL = "https://api.coinpaprika.com/v1/tickers"
FIAT_CODES = tuple(sorted({c["receive_currency"] for c in CORRIDORS.values()}))
COIN_IDS = {"BTC": "btc-bitcoin", "ETH": "eth-ethereum", "USDT": "usdt-tether", "USDC": "usdc-usd-coin"}
ALL_CODES = frozenset(FIAT_CODES) | COIN_IDS.keys()
_STABLECOINS = {"USDT", "USDC"}
_VOLATILE_COINS = {"BTC", "ETH"}

FX_REFRESH_SECONDS = 3600
CRYPTO_REFRESH_SECONDS = 480
HISTORY_REFRESH_SECONDS = 21600  # Asked for once a day, a value that came out a little later would be missing until the next.
RETRY_SECONDS = 900  # When no answer came.
CRYPTO_STALE_SECONDS = 1800
RATE_LIMIT_BACKOFF_SECONDS = 900
# How far back the graph goes, in days before today.
MONTH_DAYS = 30
YEAR_DAYS = 364  # CoinPaprika gives a rolling year for free, and refuses a start that is even a little older (docs.coinpaprika.com).


@dataclass(frozen=True)
class RateRecord:
    rate: float
    as_of: str
    missed: bool = False


def _price(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        rate = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    # Reject underflow at ticker precision and implausible magnitudes for these pairs.
    return rate if 0.1 <= rate <= 1e9 else None


def _utc(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp.astimezone(timezone.utc) if stamp.tzinfo else None
    except (OverflowError, ValueError):
        return None


def _fx_row(row: dict) -> tuple[str, date, float] | None:
    code = row.get("quote")
    if row.get("base") != "USD" or code not in FIAT_CODES:
        return None
    try:
        day = date.fromisoformat(row.get("date"))
    except (TypeError, ValueError):
        return None
    rate = _price(row.get("rate"))
    return (code, day, rate) if rate else None


def _series_decimals(value: float) -> int:
    return 2 if value >= 1000.0 else 4


def _didnt_come(status: int) -> bool:
    """No answer, so it's worth asking again soon. A refusal is an answer."""
    return status in (0, 429) or status >= 500


def simulated_history(code: str, anchor: float, today: date) -> dict[str, Any]:
    """A made-up month that ends on the current anchor rate, the same all day. There is no made-up year."""
    key = code.upper()
    decimals = _series_decimals(anchor)
    if key == "PAB" or key in _STABLECOINS:
        step_pct, max_pct = 0.00025, 0.0009
    elif key in _VOLATILE_COINS:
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
        self._missed_history: set[str] = set()
        self._due: dict[str, float] = {}
        self._busy: set[str] = set()
        self._backoff: dict[str, float] = {}

    def _is_enabled(self) -> bool:
        if self._enabled is False:
            return False
        return live_rates_enabled() or (self._enabled is True and isinstance(self._transport, httpx.MockTransport))

    def _fetch(self, key: str, provider: str, interval: int, url: str, params: dict,
               consume: Callable[[list[dict]], None]) -> int:
        """The status of the answer. 0 when nothing was due, or none came."""
        now = self._clock.now()
        with self._lock:
            if key in self._busy or now < max(self._due.get(key, 0), self._backoff.get(provider, 0)):
                return 0
            self._busy.add(key)
            self._due[key] = now + interval

        status = 0
        try:
            with httpx.Client(timeout=4, transport=self._transport, trust_env=False) as client:
                response = client.get(url, params=params)
            status = response.status_code
            if status == 429:
                try:
                    wait = float(response.headers.get("Retry-After", "0"))
                except ValueError:
                    wait = 0
                wait = max(RATE_LIMIT_BACKOFF_SECONDS, min(wait, 21600))
                with self._lock:
                    self._backoff[provider] = self._clock.now() + wait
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
                if _didnt_come(status):
                    self._due[key] = now + min(interval, RETRY_SECONDS)
        return status

    def refresh_if_due(self, code: str | None = None) -> None:
        if not self._is_enabled():
            return
        now = datetime.fromtimestamp(self._clock.now(), timezone.utc)
        if code is None or code in FIAT_CODES:
            day = now.date()
            params = {"base": "USD", "quotes": ",".join(FIAT_CODES)}
            if day.weekday() >= 5:
                day -= timedelta(days=day.weekday() - 4)
                params["date"] = day.isoformat()
            self._fetch("fx", "frankfurter", FX_REFRESH_SECONDS, FX_URL, params,
                        lambda rows: self._fx(rows, day))
        if code is None or code in COIN_IDS:
            self._fetch("crypto", "coinpaprika", CRYPTO_REFRESH_SECONDS, COIN_URL, {"quotes": "USD"},
                        lambda rows: self._crypto(rows, now))

    def _fx(self, rows: list[dict], day: date) -> None:
        fresh = {}
        for row in rows:
            fx = _fx_row(row)
            if not fx or fx[1] > day or fx[1].weekday() >= 5:
                continue
            code, published, rate = fx
            if code not in fresh or published.isoformat() >= fresh[code].as_of:
                fresh[code] = RateRecord(rate, published.isoformat())
        self._update(FIAT_CODES, fresh)

    def _crypto(self, rows: list[dict], now: datetime) -> None:
        fresh = {}
        for row in rows:
            code = row.get("symbol")
            if not isinstance(code, str) or code not in COIN_IDS or row.get("id") != COIN_IDS[code]:
                continue
            quotes = row.get("quotes")
            usd = quotes.get("USD") if isinstance(quotes, dict) else None
            rate = _price(usd.get("price")) if isinstance(usd, dict) else None
            stamp = _utc(row.get("last_updated"))
            if rate and stamp and stamp <= now:
                fresh[code] = RateRecord(rate, stamp.isoformat())
        self._update(tuple(COIN_IDS), fresh)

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
        now = datetime.fromtimestamp(self._clock.now(), timezone.utc)
        with self._lock:
            records = self._rates.copy()
        result = {}
        for code, record in records.items():
            if code in COIN_IDS:
                age = (now - datetime.fromisoformat(record.as_of)).total_seconds()
                stale = record.missed or age > CRYPTO_STALE_SECONDS
            else:
                stale = record.missed or now.weekday() >= 5 or record.as_of != now.date().isoformat()
            result[code] = {
                "rate": record.rate, "source": "last" if stale else "live",
                "provider": "coinpaprika" if code in COIN_IDS else "frankfurter",
                "as_of": record.as_of, "stale": stale,
            }
        return result

    def _history(self, key: str, start: date, today: date, rows: list[dict]) -> None:
        points = {}
        for row in rows:
            if key in COIN_IDS:
                stamp = _utc(row.get("timestamp"))
                rate = _price(row.get("price"))
                if not stamp or not rate:
                    continue
                day = stamp.date()
            else:
                fx = _fx_row(row)
                if not fx or fx[0] != key:
                    continue
                _, day, rate = fx
            if start <= day <= today:
                points[day] = rate
        with self._lock:
            if len(points) >= 2:
                self._series[key] = points
                self._missed_history.discard(key)
            else:
                self._missed_history.add(key)

    def _ask_history(self, key: str, today: date, days: int, interval: int) -> int:
        start = today - timedelta(days=days)
        if key in COIN_IDS:
            url, provider = f"{COIN_URL}/{COIN_IDS[key]}/historical", "coinpaprika"
            params = {"start": start.isoformat(), "interval": "1d", "quote": "usd"}
        else:
            url, provider = FX_URL, "frankfurter"
            params = {"base": "USD", "quotes": key, "from": start.isoformat(), "to": today.isoformat()}
        return self._fetch(f"{key} {days}", provider, interval, url, params,
                           lambda rows: self._history(key, start, today, rows))

    def get_history(self, key: str, anchor: float, year: bool = False) -> dict[str, Any]:
        """The daily values of the last month, or year. `history_days`: how far back the real ones go. `history_coming`: this one is made
        up, and the real one is on its way to somebody who asked first."""
        if key not in ALL_CODES:
            raise KeyError(key)
        today = datetime.fromtimestamp(self._clock.now(), timezone.utc).date()
        coming = False
        if self._is_enabled():
            status = self._ask_history(key, today, YEAR_DAYS, HISTORY_REFRESH_SECONDS)
            if status != 200 and not _didnt_come(status):  # Refused, so not that far back.
                if _didnt_come(self._ask_history(key, today, MONTH_DAYS, 0)):
                    with self._lock:  # Both again soon. Two calls a time, so half as often: a month of that stays in the free plan.
                        self._due[f"{key} {YEAR_DAYS}"] = self._clock.now() + 2 * RETRY_SECONDS
            with self._lock:
                points = self._series.get(key, {})
                missed = key in self._missed_history
                coming = any(f"{key} {days}" in self._busy for days in (YEAR_DAYS, MONTH_DAYS))
            real = sorted(day for day in points if today - timedelta(days=YEAR_DAYS) <= day <= today)
            days = real if year else [day for day in real if day >= today - timedelta(days=MONTH_DAYS)]
            if len(days) >= 2:
                stale = missed or days[-1] < today - timedelta(days=1) or (key in FIAT_CODES and today.weekday() >= 5)
                return {
                    "series": [{"date": day.isoformat(), "rate": points[day]} for day in days],
                    "series_source": "last" if stale else "live",
                    "series_provider": "coinpaprika" if key in COIN_IDS else "frankfurter",
                    "series_as_of": days[-1].isoformat(), "history_days": (today - real[0]).days,
                }
        return {**simulated_history(key, anchor, today), "history_coming": coming}
