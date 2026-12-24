from __future__ import annotations

import math
import random
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.clock import Clock, SystemClock
from app.market import SERIES_DAYS, MarketRates, simulated_series
from app.seed import COINS, CORRIDORS, SWAP_FEE_BPS

STEP_SECONDS = 20.0
DEFAULT_SEED = 20261221
MAX_CATCHUP_STEPS = 5000

_STABLECOINS = frozenset({"USDT", "USDC"})
_VOLATILE_COINS = frozenset({"BTC", "ETH"})


@dataclass(frozen=True)
class TickerSpec:
    code: str
    kind: str  # "currency" or "coin"
    unit: str
    seed: float
    decimals: int
    fee_bps: int
    max_move: float
    step_move: float
    reversion: float
    half_spread: float
    spread: float
    low: float
    high: float


def _decimals(rate: float) -> int:
    if rate >= 1000:
        return 2
    return 4


def _make_spec(
    code: str,
    kind: str,
    unit: str,
    anchor: float,
    fee_bps: int,
    max_move: float,
    step_move: float,
    reversion: float,
) -> TickerSpec:
    decimals = _decimals(anchor)
    scale = 10**decimals
    min_tick = 1.0 / scale
    half_spread = max(round(anchor * fee_bps / 10_000.0, decimals), min_tick)
    spread = round(half_spread * 2.0, decimals)
    low = math.ceil((anchor * (1.0 - max_move) - 1e-12) * scale) / scale
    high = math.floor((anchor * (1.0 + max_move) + 1e-12) * scale) / scale
    return TickerSpec(
        code=code,
        kind=kind,
        unit=unit,
        seed=anchor,
        decimals=decimals,
        fee_bps=fee_bps,
        max_move=max_move,
        step_move=step_move,
        reversion=reversion,
        half_spread=half_spread,
        spread=spread,
        low=low,
        high=high,
    )


def _live_bounds(spec: TickerSpec) -> tuple[float, float, float]:
    """Tighter walk bounds when orbiting a real reference rate."""
    if spec.code == "PAB" or spec.code in _STABLECOINS:
        return 0.0005, 0.0001, 0.2
    if spec.code in _VOLATILE_COINS:
        return 0.008, 0.0012, 0.1
    return 0.0025, 0.0004, 0.12


def _build_specs() -> dict[str, TickerSpec]:
    specs: dict[str, TickerSpec] = {}
    for corridor in CORRIDORS.values():
        code = str(corridor["receive_currency"])
        if code in specs:
            continue
        seed_rate = float(corridor["rate"])
        fee_bps = int(corridor["fee_bps"])
        if code == "PAB":
            max_move, step_move, reversion = 0.001, 0.0002, 0.15
        else:
            max_move, step_move, reversion = 0.01, 0.0015, 0.08
        specs[code] = _make_spec(code, "currency", f"{code}/USD", seed_rate, fee_bps, max_move, step_move, reversion)

    for code, coin in COINS.items():
        seed_rate = float(coin["price_usd"])
        if code in _STABLECOINS:
            max_move, step_move, reversion = 0.001, 0.0002, 0.15
        else:
            max_move, step_move, reversion = 0.035, 0.0045, 0.06
        specs[code] = _make_spec(code, "coin", f"USD/{code}", seed_rate, SWAP_FEE_BPS, max_move, step_move, reversion)
    return specs


SPECS: dict[str, TickerSpec] = _build_specs()


class Ticker:
    """Bounded random-walk prices orbiting the latest real reference rate (or seed when unavailable)."""

    def __init__(
        self,
        clock: Clock | None = None,
        seed: int = DEFAULT_SEED,
        interval_seconds: float = STEP_SECONDS,
        market: MarketRates | None = None,
    ) -> None:
        self._clock = clock or SystemClock()
        self._seed = seed
        self._market = market
        self.interval_seconds = float(interval_seconds)
        self._lock = threading.Lock()
        self._started = self._clock.now()
        self._clock_steps = 0
        self._rng = random.Random(seed)
        self._mids: dict[str, float] = {code: spec.seed for code, spec in SPECS.items()}
        self._active_specs: dict[str, TickerSpec] = dict(SPECS)
        self._meta: dict[str, dict[str, Any]] = {}

    def reset(self, seed: int | None = None) -> None:
        with self._lock:
            if seed is not None:
                self._seed = seed
            self._started = self._clock.now()
            self._clock_steps = 0
            self._rng = random.Random(self._seed)
            self._mids = {code: spec.seed for code, spec in SPECS.items()}
            self._active_specs = dict(SPECS)
            self._meta = {}

    def _apply_market_anchors(self) -> None:
        if self._market is None:
            return
        metas = self._market.all_rate_metas()
        for code, base_spec in SPECS.items():
            meta = metas.get(code)
            if meta is None:
                if self._meta.pop(code, None):
                    self._active_specs[code] = base_spec
                    self._mids[code] = base_spec.seed
                continue
            anchor = float(meta["rate"])
            prev = self._active_specs[code]
            first = code not in self._meta
            self._meta[code] = meta
            if first or anchor != prev.seed:
                max_move, step_move, reversion = _live_bounds(base_spec)
                updated = _make_spec(
                    base_spec.code,
                    base_spec.kind,
                    base_spec.unit,
                    anchor,
                    base_spec.fee_bps,
                    max_move,
                    step_move,
                    reversion,
                )
                self._active_specs[code] = updated
                self._mids[code] = min(updated.high, max(updated.low, anchor))

    def _step_once(self) -> None:
        for code, spec in self._active_specs.items():
            current = self._mids[code]
            shock = self._rng.uniform(-spec.step_move, spec.step_move) * spec.seed
            pull = spec.reversion * (spec.seed - current)
            next_mid = min(spec.high, max(spec.low, current + shock + pull))
            self._mids[code] = next_mid

    def _sync_locked(self) -> None:
        self._apply_market_anchors()
        elapsed = max(0.0, self._clock.now() - self._started)
        target = int(elapsed // self.interval_seconds)
        if target > self._clock_steps:
            delta = min(target - self._clock_steps, MAX_CATCHUP_STEPS)
            for _ in range(delta):
                self._step_once()
            self._clock_steps = target

    def _format_entry(self, spec: TickerSpec) -> dict[str, Any]:
        mid = min(spec.high, max(spec.low, round(self._mids[spec.code], spec.decimals)))
        adjustment = spec.fee_bps / 10_000
        meta = self._meta.get(spec.code)
        source = str(meta["source"]) if meta else "simulated"
        provider = str(meta["provider"]) if meta else "simulator"
        as_of = (
            str(meta["as_of"])
            if meta
            else datetime.fromtimestamp(self._started, tz=timezone.utc).isoformat()
        )
        stale = bool(meta["stale"]) if meta else False
        return {
            # Keep the ticker's fixed spread separate from the desk's percentage fee.
            "bid": round(mid - spec.half_spread, spec.decimals),
            "ask": round(mid + spec.half_spread, spec.decimals),
            "desk_buy": round(mid * (1 - adjustment), spec.decimals),
            "desk_sell": round(mid * (1 + adjustment), spec.decimals),
            "mid": mid,
            "anchor": spec.seed,
            "fee_bps": spec.fee_bps,
            "kind": spec.kind,
            "unit": spec.unit,
            "source": source,
            "provider": provider,
            "as_of": as_of,
            "stale": stale,
        }

    def refresh(self) -> None:
        """Fetch what is due now, so that a quote made right after this asks nobody."""
        if self._market is not None:
            self._market.refresh_if_due()

    def step(self, count: int = 1) -> None:
        if count < 0:
            raise ValueError("count must be non-negative")
        with self._lock:
            self._apply_market_anchors()
            for _ in range(count):
                self._step_once()

    def mid(self, code: str) -> float:
        return self.quote(code)["mid"]

    def quote(self, code: str) -> dict[str, Any]:
        return self.quotes(code)[code.upper()]

    def quotes(self, *codes: str) -> dict[str, dict[str, Any]]:
        """Read both legs of a swap at the same tick."""
        keys = [code.upper() for code in codes]
        for key in keys:
            if key not in SPECS:
                raise KeyError(key)
            if self._market is not None:
                self._market.refresh_if_due(key)
        with self._lock:
            self._sync_locked()
            return {key: self._format_entry(self._active_specs[key]) for key in keys}

    def rate_detail(self, code: str) -> dict[str, Any]:
        key = code.upper()
        if key not in SPECS:
            raise KeyError(key)
        entry = self.quote(key)
        now_dt = datetime.fromtimestamp(self._clock.now(), tz=timezone.utc)
        if self._market is not None:
            history = self._market.get_history(key, float(entry["anchor"]))
        else:
            history = {
                "series": simulated_series(key, float(entry["anchor"]), now_dt.date(), SERIES_DAYS),
                "series_source": "simulated",
                "series_provider": "simulator",
                "series_as_of": now_dt.date().isoformat(),
            }
        return {
            "code": key,
            **entry,
            "simulated": entry["source"] == "simulated",
            "timestamp": now_dt.isoformat(),
            "interval_seconds": self.interval_seconds,
            **history,
        }

    def snapshot(self) -> dict[str, Any]:
        if self._market is not None:
            self._market.refresh_if_due()
        with self._lock:
            self._sync_locked()
            timestamp = datetime.fromtimestamp(self._clock.now(), tz=timezone.utc).isoformat()
            prices = {code: self._format_entry(spec) for code, spec in self._active_specs.items()}
            statuses = {entry["source"] for entry in prices.values()}
            mode = next(iter(statuses)) if len(statuses) == 1 else "mixed"
        return {
            "mode": mode,
            "simulated": mode == "simulated",
            "timestamp": timestamp,
            "interval_seconds": self.interval_seconds,
            "prices": prices,
        }


_DEFAULT_TICKER = Ticker(market=MarketRates())


def get_ticker() -> Ticker:
    return _DEFAULT_TICKER
