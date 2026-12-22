from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest

from app.daily import DailyCap, Store, VoiceBudget


@pytest.mark.parametrize("reset", ["2026-03-09T07:00:00Z", "2026-11-02T08:00:00Z"])
def test_pacific_midnight_and_restart(tmp_path, reset):
    path = tmp_path / "caps.json"
    now = datetime.fromisoformat(reset).timestamp() - 120
    store = Store(path)
    budget = VoiceBudget(store, lambda: now)
    assert budget.take("lite")
    budget.exhaust("lite")
    DailyCap("live", 30, 30, store, lambda: now).use(30)
    restarted = Store(path)
    budget = VoiceBudget(restarted, lambda: now)
    now += 119
    assert not budget.take("lite") and budget.take("flash")
    now += 1
    assert budget.take("lite")
    assert DailyCap("live", 30, 30, restarted, lambda: now).refusal() == "site"


def test_last_request_is_atomic_and_counts_survive_restart(tmp_path):
    path = tmp_path / "caps.json"
    now = 1800000000
    budget = VoiceBudget(Store(path), lambda: now)
    for _ in range(9):
        assert all(budget.take("lite") for _ in range(10))
        assert not VoiceBudget(Store(path), lambda: now).take("lite")
        now += 60
    assert budget.admit("lite", "first")
    assert budget.take("lite")
    assert not budget.admit("lite", "second")
    budget.release("first")
    assert budget.admit("lite", "second")
    assert all(budget.take("lite") for _ in range(8))
    now += 60
    budget = VoiceBudget(Store(path), lambda: now)
    assert not budget.available("lite", new_call=True)
    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(budget.take, ["lite"] * 4)) == 1
    assert not VoiceBudget(Store(path), lambda: now).take("lite")
    assert budget.take("flash")


@pytest.mark.parametrize("broken", ["{", '{"caps":{"tts/lite":null}}', '{"caps":{"tts/lite":{"recent":[null]}}}'])
def test_unreliable_count_blocks_only_until_pacific_midnight(tmp_path, broken):
    path = tmp_path / "caps.json"
    path.write_text(broken)
    now = datetime.fromisoformat("2026-12-21T07:59:59Z").timestamp()
    store = Store(path)
    budget = VoiceBudget(store, lambda: now)
    assert not budget.available("lite", new_call=True)
    assert budget.available("flash") == store.readable
    DailyCap("live", 30, 30, store, lambda: now).use(1)
    restarted = VoiceBudget(Store(path), lambda: now)
    assert not restarted.take("lite")
    now += 1
    assert budget.available("lite") and restarted.take("lite")
