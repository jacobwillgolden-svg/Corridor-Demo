from __future__ import annotations

from datetime import datetime

from fastapi.testclient import TestClient

from app.adapters.payments import MemoryPaymentsAdapter
from app.clock import FakeClock
from app.config import QUOTE_TTL_SECONDS
from app.main import app, create_app
from app.policy import PolicyEngine
from app.seed import COINS, CORRIDORS, SWAP_FEE_BPS
from app.ticker import DEFAULT_SEED, SPECS, STEP_SECONDS, Ticker


def test_covers_all_payout_currencies_and_coins():
    clock = FakeClock()
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED)
    snap = ticker.snapshot()
    prices = snap["prices"]

    expected_fiat = {c["receive_currency"] for c in CORRIDORS.values()}
    expected_coins = set(COINS.keys())
    assert set(prices.keys()) == expected_fiat | expected_coins

    for corridor in CORRIDORS.values():
        code = corridor["receive_currency"]
        assert prices[code]["mid"] == corridor["rate"]
        assert prices[code]["kind"] == "currency"
        assert prices[code]["unit"] == f"{code}/USD"

    for code, coin in COINS.items():
        assert prices[code]["mid"] == coin["price_usd"]
        assert prices[code]["kind"] == "coin"
        assert prices[code]["unit"] == f"USD/{code}"


def test_repeatable_for_same_seed():
    clock_a = FakeClock()
    clock_b = FakeClock()
    a = Ticker(clock=clock_a, seed=12345)
    b = Ticker(clock=clock_b, seed=12345)
    clock_a.advance(STEP_SECONDS * 25)
    clock_b.advance(STEP_SECONDS * 25)
    assert a.snapshot() == b.snapshot()


def test_walk_bounds_and_movement():
    clock = FakeClock()
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED)
    seen_different: set[str] = set()
    max_dev: dict[str, float] = {code: 0.0 for code in SPECS}

    for _ in range(2000):
        ticker.step()
        prices = ticker.snapshot()["prices"]
        for code, spec in SPECS.items():
            mid = prices[code]["mid"]
            dev = abs(mid - spec.seed) / spec.seed
            max_dev[code] = max(max_dev[code], dev)
            if mid != spec.seed:
                seen_different.add(code)
            if code in {"USDT", "USDC", "PAB"}:
                assert dev <= 0.001 + 1e-9, f"{code} drifted {dev:.6f}"
            elif code in {"BTC", "ETH"}:
                assert dev <= 0.035 + 1e-9, f"{code} drifted {dev:.6f}"
            else:
                assert dev <= 0.01 + 1e-9, f"{code} drifted {dev:.6f}"

    assert seen_different == set(SPECS.keys())
    assert all(max_dev[code] > 0 for code in SPECS)


def test_fixed_spread_and_ordering():
    clock = FakeClock()
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED)

    for step_idx in range(201):
        prices = ticker.snapshot()["prices"]
        for code, spec in SPECS.items():
            entry = prices[code]
            bid, mid, ask = entry["bid"], entry["mid"], entry["ask"]
            assert bid < mid < ask, f"{code} step {step_idx}: {entry}"
            assert abs((ask - bid) - spec.spread) < 1e-9, f"{code} spread mismatch: {ask - bid} != {spec.spread}"
            assert abs(((bid + ask) / 2.0) - mid) < 1e-9, f"{code} mid mismatch: {entry}"
        ticker.step()


def test_advances_every_interval_not_before():
    clock = FakeClock()
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED)
    initial = ticker.snapshot()["prices"]

    clock.advance(STEP_SECONDS - 0.1)
    assert ticker.snapshot()["prices"] == initial

    clock.advance(0.1)
    after_one = ticker.snapshot()["prices"]
    assert after_one != initial

    ref = Ticker(clock=FakeClock(), seed=DEFAULT_SEED)
    ref.step(1)
    assert after_one == ref.snapshot()["prices"]

    clock.advance(STEP_SECONDS)
    after_two = ticker.snapshot()["prices"]
    ref.step(1)
    assert after_two == ref.snapshot()["prices"]


def test_endpoint_shape_and_simulated_flag():
    expected_codes = {c["receive_currency"] for c in CORRIDORS.values()} | set(COINS.keys())
    for application in (app, create_app()):
        client = TestClient(application)
        response = client.get("/api/ticker")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        body = response.json()
        assert body["simulated"] is True
        assert body["interval_seconds"] == STEP_SECONDS
        parsed = datetime.fromisoformat(body["timestamp"])
        assert parsed.tzinfo is not None
        prices = body["prices"]
        assert set(prices.keys()) == expected_codes
        for code, entry in prices.items():
            assert set(entry.keys()) >= {"bid", "ask", "mid"}
            assert isinstance(entry["bid"], (int, float))
            assert isinstance(entry["ask"], (int, float))
            assert isinstance(entry["mid"], (int, float))
            assert entry["bid"] < entry["mid"] < entry["ask"], f"{code}: {entry}"


def test_quote_uses_live_mid_and_stays_locked_while_ticker_moves():
    clock = FakeClock()
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED)
    adapter = MemoryPaymentsAdapter(clock=clock, ticker=ticker)

    # Advance until COP, BTC, and ETH have all moved away from seed rates.
    clock.advance(STEP_SECONDS * 5)
    cop_at_quote = ticker.mid("COP")
    btc_at_quote = ticker.mid("BTC")
    eth_at_quote = ticker.mid("ETH")
    assert cop_at_quote != CORRIDORS["US-CO"]["rate"]
    assert btc_at_quote != COINS["BTC"]["price_usd"]
    assert eth_at_quote != COINS["ETH"]["price_usd"]

    corridor = CORRIDORS["US-CO"]
    expected_fee = round(250.0 * corridor["fee_bps"] / 10_000 + corridor["fee_flat_usd"], 2)
    fiat_quote = adapter.create_quote("US-CO", 250.0, QUOTE_TTL_SECONDS)
    assert fiat_quote["rate"] == cop_at_quote
    assert fiat_quote["receive_amount"] == round(250.0 * cop_at_quote, 2)
    assert fiat_quote["fee_usd"] == expected_fee
    assert fiat_quote["expires_at"] == fiat_quote["created_at"] + QUOTE_TTL_SECONDS

    buy_quote = adapter.create_coin_quote("buy_coin", "BTC", 1000.0, None, QUOTE_TTL_SECONDS)
    assert buy_quote["rate"] == btc_at_quote
    assert buy_quote["fee_usd"] == round(1000.0 * SWAP_FEE_BPS / 10_000, 2)
    assert buy_quote["expires_at"] == buy_quote["created_at"] + QUOTE_TTL_SECONDS

    swap_quote = adapter.create_coin_quote("swap_coin", "BTC", 1000.0, None, QUOTE_TTL_SECONDS, from_coin="ETH")
    assert swap_quote["rate"] == btc_at_quote
    assert swap_quote["from_amount"] == round(1000.0 / eth_at_quote, COINS["ETH"]["places"])
    assert swap_quote["fee_usd"] == round(1000.0 * SWAP_FEE_BPS / 10_000, 2)

    # Move ticker forward while still inside QUOTE_TTL_SECONDS.
    clock.advance(STEP_SECONDS * 3)
    assert clock.now() < fiat_quote["expires_at"]
    assert ticker.mid("COP") != cop_at_quote
    assert ticker.mid("BTC") != btc_at_quote
    assert ticker.mid("ETH") != eth_at_quote

    locked_fiat = adapter.get_quote(fiat_quote["quote_id"])
    assert locked_fiat is not None
    assert locked_fiat["rate"] == cop_at_quote
    assert locked_fiat["receive_amount"] == fiat_quote["receive_amount"]

    locked_buy = adapter.get_quote(buy_quote["quote_id"])
    assert locked_buy is not None
    assert locked_buy["rate"] == btc_at_quote
    assert locked_buy["coin_amount"] == buy_quote["coin_amount"]

    locked_swap = adapter.get_quote(swap_quote["quote_id"])
    assert locked_swap is not None
    assert locked_swap["rate"] == btc_at_quote
    assert locked_swap["from_amount"] == swap_quote["from_amount"]


def test_policy_keeps_locked_quote_rate_until_ttl():
    from app.adapters.crm import MemoryCRMAdapter

    clock = FakeClock()
    ticker = Ticker(clock=clock, seed=DEFAULT_SEED)
    adapter = MemoryPaymentsAdapter(clock=clock, ticker=ticker)
    policy = PolicyEngine(crm=MemoryCRMAdapter(), payments=adapter, clock=clock, quote_ttl_seconds=QUOTE_TTL_SECONDS)

    clock.advance(STEP_SECONDS * 4)
    policy.record_caller_turn("CUST-1001 4412")
    assert policy.verify_caller("CUST-1001", "4412").allowed

    expected_rate = ticker.mid("COP")
    policy.record_caller_turn("Send 250 dollars to Elena Torres in Colombia")
    quoted = policy.get_quote("Colombia", 250.0)
    assert quoted.allowed
    assert quoted.data["rate"] == expected_rate
    quote_id = quoted.data["quote_id"]

    # Ticker moves inside TTL; preparing the transfer uses the locked quote rate.
    clock.advance(STEP_SECONDS * 2)
    assert ticker.mid("COP") != expected_rate
    prepared = policy.prepare_transfer(quote_id, "Elena Torres", "1234", 250.0)
    assert prepared.allowed
    locked = adapter.get_quote(quote_id)
    assert locked is not None and locked["rate"] == expected_rate

    # Past TTL, the quote expires.
    clock.advance(QUOTE_TTL_SECONDS)
    expired = policy.prepare_transfer(quote_id, "Elena Torres", "1234", 250.0)
    assert not expired.allowed
    assert expired.reason == "expired quote"
