from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app import shown
from app.adapters.crm import MemoryCRMAdapter
from app.policy import PolicyEngine
from app.adapters.payments import MemoryPaymentsAdapter
from app.clock import FakeClock
from app.config import QUOTE_TTL_SECONDS, live_rates_enabled
from app.market import (
    COIN_CODES,
    FIAT_CODES,
    HISTORY_REFRESH_SECONDS,
    MONTH_DAYS,
    RATE_LIMIT_BACKOFF_SECONDS,
    REFRESH_SECONDS,
    RETRY_SECONDS,
    YEAR_DAYS,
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


def _coin_payload(as_of: str = "2026-12-20", overrides: dict[str, float] | None = None) -> list[dict]:
    """How much of each coin a dollar buys, with five digits, as the source writes it. A day's price comes out in the night after it."""
    return [{"date": as_of, "base": "USD", "quote": code, "rate": float(f"{1 / (overrides or {}).get(code, COINS[code]['price_usd']):.5g}")} for code in COIN_CODES]


def _asks_coins(request: httpx.Request) -> bool:
    return request.url.params["quotes"].split(",")[0] in COIN_CODES


def test_live_rates_kill_switch(monkeypatch):
    for value in ("", "0", "1"):
        monkeypatch.setenv("LIVE_RATES", value)
        assert not live_rates_enabled()
        assert not MarketRates(enabled=True)._is_enabled()


def test_only_what_was_asked_for_and_makes_sense_is_taken():
    clock = FakeClock(_ts(2026, 12, 21))
    calls = []

    def handler(request):
        calls.append(request)
        if _asks_coins(request):
            rows = _coin_payload(overrides={"BTC": 98765.43})
            rows[1]["rate"] = 0
            rows.append({"date": "2026-12-20", "base": "USD", "quote": "USDT", "rate": 1.0})
            return httpx.Response(200, json=rows)
        rows = _fx_payload(skip={"GBP"})
        rows.extend([
            {"date": "2026-12-21", "base": "EUR", "quote": "ILS", "rate": 3.9},
            {"date": "2026-12-21", "base": "USD", "quote": "ZZZ", "rate": 9.9},
            {"date": "2026-12-21", "base": "USD", "quote": "GBP", "rate": -1},
            {"date": "2026-12-22", "base": "USD", "quote": "ILS", "rate": 9.9},
        ])
        return httpx.Response(200, json=rows)

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, market=market)
    snap = ticker.snapshot()
    assert snap["mode"] == "mixed"
    prices = snap["prices"]
    assert prices["ILS"]["anchor"] == 3.327 and prices["ILS"]["source"] == "live"
    assert prices["GBP"]["source"] == "simulated"
    assert "ZZZ" not in prices
    assert prices["BTC"]["anchor"] == pytest.approx(98765.43, rel=5e-5)
    assert prices["BTC"]["provider"] == prices["ILS"]["provider"] == "frankfurter"
    assert prices["ETH"]["source"] == prices["USDT"]["source"] == "simulated"
    clock.advance(60)
    ticker.snapshot()
    assert [(r.url.host, r.url.path) for r in calls] == 2 * [("api.frankfurter.dev", "/v2/rates")]
    assert all("authorization" not in r.headers and "key" not in str(r.url) for r in calls)


def test_a_coin_has_a_price_every_day_and_the_newest_is_yesterdays():
    clock = FakeClock(_ts(2026, 12, 19))  # A Saturday.
    closed = {"2026-12-18": 60000, "2026-12-19": 62000, "2026-12-20": 61000}

    def handler(request):
        if not _asks_coins(request):
            return httpx.Response(200, json=_fx_payload("2026-12-18"))
        assert "date" not in request.url.params
        yesterday = (datetime.fromtimestamp(clock.now(), timezone.utc).date() - timedelta(days=1)).isoformat()
        return httpx.Response(200, json=_coin_payload(yesterday, {"BTC": closed[yesterday]}))

    ticker = Ticker(clock=clock, market=MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True))
    for day, price in closed.items():
        entry = ticker.snapshot()["prices"]["BTC"]
        assert entry["anchor"] == pytest.approx(price, rel=5e-5)
        assert (entry["source"], entry["as_of"], entry["stale"]) == ("last", day, True), "the page writes the day beside it"
        clock.advance(24 * 3600)


@pytest.mark.parametrize("code", ["USDT", "USDC"])
def test_a_coin_without_a_source_is_made_up_and_says_so(code):
    """Nobody may be shown a price that its source doesn't let us show."""
    clock = FakeClock(_ts(2026, 12, 21))

    def handler(request):
        raise AssertionError(f"asked for {request.url}")

    ticker = Ticker(clock=clock, market=MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True))
    for year in (False, True):
        item = ticker.rate_detail(code, year=year)
        assert (item["source"], item["series_source"], item["history_days"], item["history_coming"]) == ("simulated", "simulated", 0, False)
        assert abs(item["mid"] - 1) < 0.002


def test_invalid_input_never_escapes_endpoint():
    clock = FakeClock(_ts(2026, 12, 21))
    def handler(request):
        rows = [{"quote": "ILS", "base": "USD", "date": "2026-12-21", "rate": value}
                for value in (None, True, 10**400, "NaN", "inf", 1e308, 1e-300, {}, [])]
        rows += [{**row, "quote": "BTC"} for row in rows] + [None, {"quote": []}, {"quote": "ILS", "rate": 3.2, "base": "USD"}]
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
        if not _asks_coins(request):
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
    clock.advance(REFRESH_SECONDS + 1)
    snap2 = ticker.snapshot()
    assert snap2["prices"]["ILS"]["anchor"] == 3.34
    assert snap2["prices"]["ILS"]["source"] == "live"
    assert snap2["prices"]["EUR"]["anchor"] == 0.87
    assert snap2["prices"]["EUR"]["source"] == "last"
    assert snap2["prices"]["EUR"]["stale"] is True

    phase["step"] = 3
    clock.advance(REFRESH_SECONDS + 1)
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

    # Even after a failure it isn't asked for again at once.
    clock.advance(RETRY_SECONDS - 10)
    ticker.snapshot()
    assert attempts == 2


def test_429_respects_retry_after_backoff():
    clock = FakeClock(_ts(2026, 12, 21))
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 2:
            return httpx.Response(429, headers={"Retry-After": "1800"})
        return httpx.Response(200, json=_fx_payload())

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, market=market)
    assert ticker.quote("ILS")["source"] == "live"
    clock.advance(REFRESH_SECONDS + 1)
    assert ticker.quote("ILS")["source"] == "last"
    clock.advance(RATE_LIMIT_BACKOFF_SECONDS + 1)
    assert ticker.rate_detail("ILS")["anchor"] == 3.327
    ticker.quote("BTC")
    assert len(calls) == 2, "nor for anything else"
    clock.advance(1000)
    assert ticker.quote("ILS")["source"] == "live"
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

    assert fx_calls == 2  # One for the currencies, one for the coins.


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
        return httpx.Response(200, json=_coin_payload(overrides={"BTC": 92000.0}) if _asks_coins(request) else _fx_payload())

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED, market=market)
    ticker.snapshot()

    ils_fee_bps = CORRIDORS["US-IL"]["fee_bps"]
    for _ in range(300):
        ticker.step(1)
        ils = ticker.quote("ILS")
        btc = ticker.quote("BTC")
        assert abs(ils["mid"] - 3.327) / 3.327 <= 0.0025 + 1e-6
        assert abs(btc["mid"] - 92000.0) / 92000.0 <= 0.008 + 5e-5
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
    clock.advance(REFRESH_SECONDS - STEP_SECONDS)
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


TODAY = date(2026, 12, 21)


def _day(back: int) -> str:
    return (TODAY - timedelta(days=back)).isoformat()


def _history_rows(request: httpx.Request, today: date = TODAY) -> list[dict]:
    """A value a day from the day that was asked for."""
    first = date.fromisoformat(request.url.params["from"])
    days = [first + timedelta(days=i) for i in range((today - first).days + 1)]
    value = (lambda back: 1 / (90000 + back)) if _asks_coins(request) else lambda back: 3.3 + back / 1000
    return [{"date": str(day), "base": "USD", "quote": request.url.params["quotes"], "rate": value((today - day).days)} for day in days]


def _asks_history(request: httpx.Request) -> bool:
    return "from" in request.url.params


def test_one_request_brings_a_year_of_days_and_the_month_is_its_end():
    clock = FakeClock(_ts(2026, 12, 21))
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        if not _asks_history(request):
            return httpx.Response(200, json=_coin_payload() if _asks_coins(request) else _fx_payload())
        asked.append(request.url.params["from"])
        return httpx.Response(200, json=_history_rows(request))

    ticker = Ticker(clock=clock, market=MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True))
    for code, today in (("ILS", 3.3), ("BTC", 90000)):
        month, year = ticker.rate_detail(code), ticker.rate_detail(code, year=True)
        assert asked == ["2025-12-22"]
        assert (month["series_source"], month["series_provider"]) == ("live", "frankfurter")
        assert month["series"][-1]["rate"] == pytest.approx(today) and year["series"][0]["rate"] > today
        assert month["series"][0]["date"] == _day(MONTH_DAYS) and month["series"][-1]["date"] == _day(0)
        assert year["series"][0]["date"] == _day(YEAR_DAYS) and year["series"][-len(month["series"]):] == month["series"]
        assert month["history_days"] == year["history_days"] == YEAR_DAYS
        asked.clear()

    clock.advance(HISTORY_REFRESH_SECONDS - 1)
    ticker.rate_detail("ILS")
    assert not asked
    clock.advance(1)
    ticker.rate_detail("ILS")
    assert len(asked) == 1


@pytest.mark.parametrize("missed, after", [("slow", RETRY_SECONDS), ("half", RETRY_SECONDS), (503, RETRY_SECONDS), (422, HISTORY_REFRESH_SECONDS)])
def test_history_that_didnt_come_is_asked_for_again_soon_unless_it_was_refused(missed, after):
    clock = FakeClock(_ts(2026, 12, 21))
    down = True
    asked = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal asked
        if not _asks_history(request):
            return httpx.Response(200, json=_fx_payload())
        asked += 1
        answer = missed if down else 200
        if answer == "slow":
            raise httpx.ReadTimeout("slow", request=request)
        if answer == "half":
            return httpx.Response(200, content=b'[{"date": "2026-12-')
        return httpx.Response(answer, json=_history_rows(request))

    ticker = Ticker(clock=clock, market=MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True))
    for _ in range(2):
        assert ticker.rate_detail("ILS")["series_source"] == "simulated"
    assert asked == 1, "nobody waits twice for it"
    down = False
    clock.advance(after - 1)
    assert ticker.rate_detail("ILS")["series_source"] == "simulated"
    clock.advance(1)
    assert ticker.rate_detail("ILS")["series_source"] == "live"
    assert asked == 2


def test_a_renewal_that_fails_leaves_the_real_days():
    clock = FakeClock(_ts(2026, 12, 21))
    down = False
    asked = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal asked
        if not _asks_history(request):
            return httpx.Response(200, json=_coin_payload())
        asked += 1
        return httpx.Response(503) if down else httpx.Response(200, json=_history_rows(request))

    ticker = Ticker(clock=clock, market=MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True))
    real = ticker.rate_detail("BTC", year=True)["series"]
    down = True
    clock.advance(HISTORY_REFRESH_SECONDS)
    later = ticker.rate_detail("BTC", year=True)
    assert (later["series"], later["series_source"], asked) == (real, "live", 2)
    clock.advance(RETRY_SECONDS)
    ticker.rate_detail("BTC")
    assert asked == 3


def test_the_second_to_ask_hears_that_the_real_history_is_coming():
    clock = FakeClock(_ts(2026, 12, 21))
    began, go = threading.Event(), threading.Event()

    def handler(request: httpx.Request) -> httpx.Response:
        if not _asks_history(request):
            return httpx.Response(200, json=_coin_payload())
        began.set()
        assert go.wait(5)
        return httpx.Response(200, json=_history_rows(request))

    ticker = Ticker(clock=clock, market=MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True))
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(ticker.rate_detail, "BTC")
        assert began.wait(5)
        second = ticker.rate_detail("BTC")  # Without waiting: it would take a place on the server for as long.
        go.set()
        assert first.result(5)["series_source"] == "live"
    assert second["series_source"] == "simulated" and second["history_coming"]
    assert ticker.rate_detail("BTC")["series_source"] == "live"
    assert not Ticker(clock=clock, market=MarketRates(clock=clock, enabled=False)).rate_detail("BTC")["history_coming"]


def test_made_up_history_is_a_month_the_same_all_day_and_never_a_year():
    clock = FakeClock(_ts(2026, 12, 21))
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED, market=MarketRates(clock=clock, enabled=False))
    month = ticker.rate_detail("EUR")
    assert (month["series_source"], month["series_provider"], month["history_days"]) == ("simulated", "simulator", 0)
    assert [point["date"] for point in month["series"]] == [_day(back) for back in range(MONTH_DAYS, -1, -1)]
    assert ticker.rate_detail("EUR", year=True)["series"] == month["series"] == Ticker(clock=clock).rate_detail("EUR")["series"]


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
    assert body["history_days"] == 29
    for days in ("365", "30", "0", "-1", "9999999", "x"):
        assert client.get(f"/api/rates/ILS?days={days}").json()["series"] == body["series"]

    bad = client.get("/api/rates/notacurrency")
    assert bad.status_code == 404


def test_coin_swap_locks_both_market_prices_and_shows_expiry():
    clock = FakeClock(_ts(2026, 12, 21))

    def handler(request):
        return httpx.Response(200, json=_coin_payload(overrides={"BTC": 80000, "ETH": 2400}))

    market = MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True)
    ticker = Ticker(clock=clock, market=market)
    adapter = MemoryPaymentsAdapter(clock=clock, ticker=ticker)
    policy = PolicyEngine(MemoryCRMAdapter(), adapter, clock=clock, quote_ttl_seconds=QUOTE_TTL_SECONDS)
    policy.record_caller_turn("What's the rate for 0.05 ether into bitcoin?")
    result = policy.get_quote(kind="swap_coin", coin="BTC", from_coin="ETH", from_amount=0.05)
    assert result.allowed
    event = shown.step("get_quote", result.as_tool_payload())["result"]
    assert event["rate"] == 80000 and event["desk_rate"] == 80400
    assert event["amount_usd"] == pytest.approx(120, rel=5e-5) and event["coin_amount"] == pytest.approx(0.0015, rel=5e-5)
    assert (event["rate_source"], event["rate_as_of"]) == ("last", "2026-12-20") and event["from_amount"] == 0.05
    assert event["expires_at"] == clock.now() + QUOTE_TTL_SECONDS
    clock.advance(STEP_SECONDS)
    assert ticker.mid("BTC") != event["rate"]
    assert adapter.get_quote(result.data["quote_id"])["rate"] == event["rate"]
    assert not policy.get_quote(kind="sell_coin", coin="BTC", coin_amount=0.00011).allowed


@pytest.mark.parametrize("paid_with", ["USDC", "USDT"])
def test_a_coin_paid_for_with_a_dollar_coin_keeps_the_name_of_its_source(paid_with):
    """The price of a dollar coin is made up, and it's a dollar. The card shows the one of bitcoin, which is real."""
    clock = FakeClock(_ts(2026, 12, 21))
    ticker = Ticker(clock=clock, market=MarketRates(clock=clock, transport=httpx.MockTransport(lambda _: httpx.Response(200, json=_coin_payload())), enabled=True))
    quote = MemoryPaymentsAdapter(clock=clock, ticker=ticker).create_coin_quote("swap_coin", "BTC", 250.0, None, 600, paid_with)
    assert (quote["rate_source"], quote["rate_as_of"]) == ("last", "2026-12-20")


def test_the_page_gets_the_year_only_when_it_asks(monkeypatch):
    clock = FakeClock(_ts(2026, 12, 21))
    market = MarketRates(clock=clock, transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=_history_rows(request) if _asks_history(request) else _coin_payload())), enabled=True)
    monkeypatch.setattr(main_mod, "get_ticker", lambda: Ticker(clock=clock, market=market))
    for application in (main_mod.app, main_mod.create_app()):
        client = TestClient(application)
        lengths = {days: len(client.get(f"/api/rates/btc?days={days}").json()["series"]) for days in ("", "365", "364", "x")}
        assert lengths == {"": MONTH_DAYS + 1, "365": YEAR_DAYS + 1, "364": MONTH_DAYS + 1, "x": MONTH_DAYS + 1}


def test_what_is_refused_is_made_up_and_not_asked_for_again_and_again():
    clock = FakeClock(_ts(2026, 12, 21))
    calls = []

    def handler(request):
        calls.append(request.url.params["quotes"])
        return httpx.Response(403)

    ticker = Ticker(clock=clock, market=MarketRates(clock=clock, transport=httpx.MockTransport(handler), enabled=True))
    for _ in range(2):
        item = ticker.rate_detail("BTC")
        assert item["source"] == item["series_source"] == "simulated"
        assert len(item["series"]) == MONTH_DAYS + 1
    assert calls == [",".join(COIN_CODES), "BTC"], "the price, then its year"
