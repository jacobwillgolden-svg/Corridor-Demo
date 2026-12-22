from __future__ import annotations

import json
import threading
import time
from datetime import date, datetime, timedelta, timezone

import httpx
from fastapi.testclient import TestClient

import app.main as main_mod
from app import shown
from app.adapters.crm import MemoryCRMAdapter
from app.policy import PolicyEngine
from app.adapters.payments import MemoryPaymentsAdapter
from app.clock import FakeClock
from app.config import QUOTE_TTL_SECONDS, live_rates_enabled
from app.market import (
    COIN_IDS,
    CRYPTO_REFRESH_SECONDS,
    FIAT_CODES,
    FX_REFRESH_SECONDS,
    HISTORY_REFRESH_SECONDS,
    RATE_LIMIT_BACKOFF_SECONDS,
    MarketRates,
)
from app.seed import COINS, CORRIDORS, SWAP_FEE_BPS
from app.ticker import DEFAULT_SEED, STEP_SECONDS, Ticker


def _ts(year: int, month: int, day: int, hour: int = 12, minute: int = 0) -> float:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc).timestamp()


def _fx_payload(as_of: str = "2026-12-21", overrides: dict[str, float] | None = None, skip: set[str] | None = None) -> list[dict]:
    rows = []
    for code in FIAT_CODES:
        if skip and code in skip:
            continue
        base_rate = 3.327 if code == "ILS" else float(next(c["rate"] for c in CORRIDORS.values() if c["receive_currency"] == code))
        rate = (overrides or {}).get(code, base_rate)
        rows.append({"date": as_of, "base": "USD", "quote": code, "rate": rate})
    return rows


def _coin_payload(ts: float, overrides: dict[str, float] | None = None) -> list[dict]:
    return [
        {"id": coin_id, "symbol": code, "last_updated": datetime.fromtimestamp(ts, timezone.utc).isoformat(),
         "quotes": {"USD": {"price": (overrides or {}).get(code, COINS[code]["price_usd"])}}}
        for code, coin_id in COIN_IDS.items()
    ]


def test_live_rates_kill_switch(monkeypatch):
    for value in ("", "0", "1"):
        monkeypatch.setenv("LIVE_RATES", value)
        assert not live_rates_enabled()
        assert not MarketRates(enabled=True)._is_enabled()


def test_keyless_batch_validates_units_ids_and_timestamps():
    clock = FakeClock(_ts(2026, 12, 21))
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.host == "api.frankfurter.dev":
            rows = _fx_payload(skip={"GBP"})
            rows.extend([
                {"date": "2026-12-21", "base": "EUR", "quote": "ILS", "rate": 3.9},
                {"date": "2026-12-21", "base": "USD", "quote": "ZZZ", "rate": 9.9},
                {"date": "2026-12-21", "base": "USD", "quote": "GBP", "rate": -1},
            ])
        else:
            rows = _coin_payload(clock.now(), {"BTC": 98765.43})
            rows[1]["id"] = "wrong"
            rows[2]["last_updated"] = "2026-12-21T10:00:00Z"
            rows[3]["quotes"] = []
        return httpx.Response(200, json=rows)

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, market=market)
    snap = ticker.snapshot()
    assert snap["mode"] == "mixed"
    prices = snap["prices"]
    assert prices["ILS"]["anchor"] == 3.327
    assert prices["ILS"]["provider"] == "frankfurter"
    assert prices["GBP"]["source"] == "simulated"
    assert "ZZZ" not in prices
    assert prices["BTC"]["anchor"] == 98765.43
    assert prices["BTC"]["source"] == "live"
    assert prices["BTC"]["provider"] == "coinpaprika"
    assert prices["ETH"]["source"] == prices["USDC"]["source"] == "simulated"
    assert prices["USDT"]["source"] == "last"
    clock.advance(60)
    ticker.snapshot()
    assert [r.url.host for r in calls] == ["api.frankfurter.dev", "api.coinpaprika.com"]
    assert calls[1].url.path == "/v1/tickers"
    assert all("authorization" not in r.headers and "key" not in str(r.url) for r in calls)


def test_invalid_input_never_escapes_endpoint():
    clock = FakeClock(_ts(2026, 12, 21))
    def handler(request):
        rows = [{"quote": "ILS", "base": "USD", "date": "2026-12-21", "rate": value}
                for value in (None, True, 10**400, "NaN", "inf", 1e308, 1e-300, {}, [])]
        rows += [None, {"symbol": []}, {"quote": "ILS", "rate": 3.2, "base": "USD"}]
        return httpx.Response(200, json=rows)

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, market=market)
    for code in ("ILS", "BTC"):
        body = ticker.rate_detail(code)
        assert body["source"] == body["series_source"] == "simulated"
        json.dumps(body, allow_nan=False)


def test_partial_failure_keeps_last_good_and_marks_last():
    monday = _ts(2026, 12, 21, 12, 0)
    clock = FakeClock(monday)
    phase = {"step": 1}

    def handler(request: httpx.Request) -> httpx.Response:
        if "frankfurter.dev" in request.url.host:
            if phase["step"] == 1:
                return httpx.Response(200, json=_fx_payload("2026-12-21", {"ILS": 3.327, "EUR": 0.87}))
            if phase["step"] == 2:
                return httpx.Response(200, json=_fx_payload("2026-12-21", {"ILS": 3.34}, skip={"EUR"}))
            return httpx.Response(500, json={"error": "boom"})
        raise AssertionError(f"Unexpected request: {request.url}")

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED, market=market)

    snap1 = ticker.snapshot()
    assert snap1["prices"]["EUR"]["anchor"] == 0.87
    assert snap1["prices"]["EUR"]["source"] == "live"

    phase["step"] = 2
    clock.advance(FX_REFRESH_SECONDS + 1)
    snap2 = ticker.snapshot()
    assert snap2["prices"]["ILS"]["anchor"] == 3.34
    assert snap2["prices"]["ILS"]["source"] == "live"
    assert snap2["prices"]["EUR"]["anchor"] == 0.87
    assert snap2["prices"]["EUR"]["source"] == "last"
    assert snap2["prices"]["EUR"]["stale"] is True

    phase["step"] = 3
    clock.advance(FX_REFRESH_SECONDS + 1)
    snap3 = ticker.snapshot()
    assert snap3["prices"]["ILS"]["anchor"] == 3.34
    assert snap3["prices"]["ILS"]["source"] == "last"
    assert snap3["prices"]["ILS"]["stale"] is True


def test_network_error_throttles_on_attempt_and_never_raises():
    monday = _ts(2026, 12, 21, 12, 0)
    clock = FakeClock(monday)
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ConnectError("offline", request=request)

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED, market=market)

    snap = ticker.snapshot()
    assert attempts == 2
    assert snap["simulated"] is True
    assert snap["mode"] == "simulated"
    assert snap["prices"]["ILS"]["anchor"] == next(c["rate"] for c in CORRIDORS.values() if c["receive_currency"] == "ILS")

    # Even after failure, does not retry until interval passes.
    clock.advance(CRYPTO_REFRESH_SECONDS - 10)
    ticker.snapshot()
    assert attempts == 2


def test_429_respects_retry_after_backoff():
    clock = FakeClock(_ts(2026, 12, 21))
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 2:
            return httpx.Response(429, headers={"Retry-After": "1800"})
        return httpx.Response(200, json=_coin_payload(clock.now(), {"BTC": 95000.0}))

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, market=market)
    assert ticker.quote("BTC")["source"] == "live"
    clock.advance(CRYPTO_REFRESH_SECONDS + 1)
    assert ticker.quote("BTC")["source"] == "last"
    clock.advance(RATE_LIMIT_BACKOFF_SECONDS + 1)
    assert ticker.rate_detail("BTC")["anchor"] == 95000
    assert len(calls) == 2
    clock.advance(1000)
    assert ticker.quote("BTC")["source"] == "live"
    assert len(calls) == 3


def test_single_flight_lock_deduplicates_concurrent_refresh():
    monday = _ts(2026, 12, 21, 12, 0)
    clock = FakeClock(monday)
    fx_calls = 0
    counter_lock = threading.Lock()

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal fx_calls
        time.sleep(0.05)
        with counter_lock:
            fx_calls += 1
        return httpx.Response(200, json=_fx_payload("2026-12-21"))

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    threads = [threading.Thread(target=market.refresh_if_due) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert fx_calls == 2  # one call per provider


def test_weekend_keeps_friday_fx_rate_marked_last_with_date():
    friday = _ts(2026, 12, 18, 16, 0)
    clock = FakeClock(friday)

    def handler(request: httpx.Request) -> httpx.Response:
        if clock.now() != friday:
            return httpx.Response(200, json=_fx_payload("2026-12-19", {"ILS": 9}))
        return httpx.Response(200, json=_fx_payload("2026-12-18", {"ILS": 3.3125}))

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED, market=market)

    fri_snap = ticker.snapshot()
    assert fri_snap["prices"]["ILS"]["source"] == "live"
    assert fri_snap["prices"]["ILS"]["as_of"] == "2026-12-18"
    assert fri_snap["prices"]["ILS"]["stale"] is False

    # Advance to Saturday 19 Dec.
    clock.advance(24 * 3600)
    sat_snap = ticker.snapshot()
    assert sat_snap["prices"]["ILS"]["anchor"] == 3.3125
    assert sat_snap["prices"]["ILS"]["source"] == "last"
    assert sat_snap["prices"]["ILS"]["as_of"] == "2026-12-18"
    assert sat_snap["prices"]["ILS"]["stale"] is True

    # Advance to Sunday 20 Dec.
    clock.advance(24 * 3600)
    sun_snap = ticker.snapshot()
    assert sun_snap["prices"]["ILS"]["anchor"] == 3.3125
    assert sun_snap["prices"]["ILS"]["source"] == "last"
    assert sun_snap["prices"]["ILS"]["as_of"] == "2026-12-18"
    assert sun_snap["prices"]["ILS"]["stale"] is True


def test_walk_stays_near_real_anchor_and_desk_prices_use_fee_bps():
    monday = _ts(2026, 12, 21, 12, 0)
    clock = FakeClock(monday)

    def handler(request: httpx.Request) -> httpx.Response:
        if "frankfurter.dev" in request.url.host:
            return httpx.Response(200, json=_fx_payload("2026-12-21", {"ILS": 3.327}))
        return httpx.Response(200, json=_coin_payload(monday, {"BTC": 92000.0}))

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED, market=market)
    ticker.snapshot()

    ils_fee_bps = CORRIDORS["US-IL"]["fee_bps"]
    for _ in range(300):
        ticker.step(1)
        ils = ticker.quote("ILS")
        btc = ticker.quote("BTC")
        assert abs(ils["mid"] - 3.327) / 3.327 <= 0.0025 + 1e-6
        assert abs(btc["mid"] - 92000.0) / 92000.0 <= 0.008 + 1e-6
        for item, bps, places in ((ils, ils_fee_bps, 4), (btc, SWAP_FEE_BPS, 2)):
            assert item["fee_bps"] == bps
            assert item["desk_buy"] == round(item["mid"] * (1 - bps / 10000), places)
            assert item["desk_sell"] == round(item["mid"] * (1 + bps / 10000), places)


def test_quote_uses_real_mid_and_stays_locked_when_anchor_updates():
    monday = _ts(2026, 12, 21, 12, 0)
    clock = FakeClock(monday)
    rate = {"ILS": 3.327}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_fx_payload("2026-12-21", {"ILS": rate["ILS"]}))

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED, market=market)
    adapter = MemoryPaymentsAdapter(clock=clock, ticker=ticker)

    ticker.mid("ILS")
    clock.advance(FX_REFRESH_SECONDS - STEP_SECONDS)
    first_mid = ticker.mid("ILS")
    assert abs(first_mid - 3.327) < 0.01
    quote = adapter.create_quote("US-IL", 1000.0, QUOTE_TTL_SECONDS)
    assert quote["rate"] == first_mid
    assert quote["desk_rate"] == ticker.quote("ILS")["desk_buy"]
    assert quote["expires_at"] == clock.now() + QUOTE_TTL_SECONDS

    # Advance within TTL and force a new anchor update.
    clock.advance(STEP_SECONDS * 2)
    rate["ILS"] = 3.55
    new_mid = ticker.mid("ILS")
    assert new_mid != first_mid
    assert abs(new_mid - 3.55) / 3.55 <= 0.0025 + 1e-6

    locked = adapter.get_quote(quote["quote_id"])
    assert locked is not None
    assert locked["rate"] == first_mid
    assert locked["desk_rate"] == quote["desk_rate"]
    assert locked["rate_source"] == "live"
    assert locked["receive_amount"] == round(1000.0 * first_mid, 2)


def test_history_fetched_once_per_day_and_simulated_when_unavailable():
    monday = _ts(2026, 12, 21, 12, 0)
    clock = FakeClock(monday)
    fx_hist_calls = 0
    coin_hist_calls = 0
    base_day = date(2026, 11, 22)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal fx_hist_calls, coin_hist_calls
        if "frankfurter.dev" in request.url.host:
            if "from=" in str(request.url):
                fx_hist_calls += 1
                rows = [
                    {"date": (base_day + timedelta(days=i)).isoformat(), "base": "USD", "quote": "ILS", "rate": round(3.30 + i * 0.001, 4)}
                    for i in range(30)
                ]
                return httpx.Response(200, json=rows)
            return httpx.Response(200, json=_fx_payload("2026-12-21", {"ILS": 3.329}))
        if "coinpaprika.com" in request.url.host:
            if request.url.path == "/v1/tickers/btc-bitcoin/historical":
                coin_hist_calls += 1
                rows = [{"timestamp": (base_day + timedelta(days=i)).isoformat() + "T00:00:00Z",
                         "price": 90000.0 + i * 100} for i in range(30)]
                return httpx.Response(200, json=rows)
            return httpx.Response(200, json=_coin_payload(monday, {"BTC": 92950.0}))
        raise AssertionError(f"Unexpected request: {request.url}")

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED, market=market)

    ils1 = ticker.rate_detail("ILS")
    ils2 = ticker.rate_detail("ILS")
    assert fx_hist_calls == 1
    assert ils1["series_source"] == "live"
    assert ils1["series_provider"] == "frankfurter"
    assert len(ils1["series"]) == 30
    assert ils2["series"] == ils1["series"]

    btc1 = ticker.rate_detail("BTC")
    assert coin_hist_calls == 1
    assert btc1["series_source"] == "live"
    assert btc1["series_provider"] == "coinpaprika"
    assert len(btc1["series"]) == 30
    assert btc1["series"][0]["rate"] == 90000.0

    # Next day allows refresh.
    clock.advance(HISTORY_REFRESH_SECONDS + 1)
    ticker.rate_detail("ILS")
    assert fx_hist_calls == 2

    # When disabled, simulated history is deterministic and clearly labelled.
    offline = MarketRates(clock=clock, enabled=False)
    off_ticker = Ticker(clock=clock, seed=DEFAULT_SEED, market=offline)
    sim1 = off_ticker.rate_detail("EUR")
    sim2 = off_ticker.rate_detail("EUR")
    assert sim1["series_source"] == "simulated"
    assert sim1["series_provider"] == "simulator"
    assert len(sim1["series"]) == 30
    assert sim1["series"] == sim2["series"]


def test_rate_endpoint_shape_and_allowlist(monkeypatch):
    monday = _ts(2026, 12, 21, 12, 0)
    clock = FakeClock(monday)

    def handler(request: httpx.Request) -> httpx.Response:
        if "from=" in str(request.url):
            base_day = date(2026, 11, 22)
            rows = [
                {"date": (base_day + timedelta(days=i)).isoformat(), "base": "USD", "quote": "ILS", "rate": round(3.31 + i * 0.001, 4)}
                for i in range(30)
            ]
            return httpx.Response(200, json=rows)
        return httpx.Response(200, json=_fx_payload("2026-12-21", {"ILS": 3.327}))

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED, market=market)
    monkeypatch.setattr(main_mod, "get_ticker", lambda: ticker)

    client = TestClient(main_mod.app)
    res = client.get("/api/rates/ils")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"
    body = res.json()
    assert body["code"] == "ILS"
    assert body["source"] == "live"
    assert body["provider"] == "frankfurter"
    assert body["as_of"] == "2026-12-21"
    assert body["mid"] == 3.327
    assert body["desk_buy"] < body["mid"] < body["desk_sell"]
    assert body["series_source"] == "live"
    assert len(body["series"]) == 30

    bad = client.get("/api/rates/notacurrency")
    assert bad.status_code == 404


def test_coin_swap_locks_both_market_prices_and_shows_expiry():
    clock = FakeClock(_ts(2026, 12, 21))

    def handler(request):
        return httpx.Response(200, json=_coin_payload(clock.now(), {"BTC": 80000, "ETH": 2400}))

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, market=market)
    adapter = MemoryPaymentsAdapter(clock=clock, ticker=ticker)
    policy = PolicyEngine(MemoryCRMAdapter(), adapter, clock=clock, quote_ttl_seconds=QUOTE_TTL_SECONDS)
    policy.record_caller_turn("What's the rate for 0.05 ether into bitcoin?")
    result = policy.get_quote(kind="swap_coin", coin="BTC", from_coin="ETH", from_amount=0.05)
    assert result.allowed
    event = shown.step("get_quote", result.as_tool_payload())["result"]
    assert event["rate"] == 80000 and event["desk_rate"] == 80400
    assert event["amount_usd"] == 120 and event["coin_amount"] == 0.0015
    assert event["rate_source"] == "live" and event["from_amount"] == 0.05
    assert event["expires_at"] == clock.now() + QUOTE_TTL_SECONDS
    clock.advance(STEP_SECONDS)
    assert ticker.mid("BTC") != event["rate"]
    assert adapter.get_quote(result.data["quote_id"])["rate"] == event["rate"]
    assert not policy.get_quote(kind="sell_coin", coin="BTC", coin_amount=0.00011).allowed


def test_keyless_access_denied_simulates_only_missing_series_or_price():
    clock = FakeClock(_ts(2026, 12, 21))
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(403)

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, market=market)
    for _ in range(2):
        item = ticker.rate_detail("USDC")
        assert item["source"] == item["series_source"] == "simulated"
        assert len(item["series"]) == 30
    assert calls == ["/v1/tickers", "/v1/tickers/usdc-usd-coin/historical"]
