import pytest

from app.adapters import MemoryCRMAdapter, MemoryPaymentsAdapter
from app.clock import FakeClock
from app.policy import PolicyEngine


def engine(clock: FakeClock | None = None) -> PolicyEngine:
    clock = clock or FakeClock()
    payments = MemoryPaymentsAdapter(clock=clock)
    return PolicyEngine(MemoryCRMAdapter(), payments, clock=clock, quote_ttl_seconds=90)


def ready_quote(policy: PolicyEngine, customer_id: str = "CUST-1001", last4: str = "4412", amount: float = 250):
    policy.record_caller_turn(f"{customer_id} {last4}")
    assert policy.verify_caller(customer_id, last4).allowed
    quote = policy.get_quote("Panama", amount)
    assert quote.allowed
    return quote.data["quote_id"]


def play_readback(policy: PolicyEngine, prepared) -> None:
    policy.record_agent_speech(prepared.data["readback"])
    policy.mark_readback_played()


def test_unverified_caller_cannot_prepare_or_confirm():
    policy = engine()
    policy.record_caller_turn("What does it cost to send 100 dollars to Panama?")
    quote = policy.get_quote("Panama", 100)
    refused = policy.prepare_transfer(quote.data["quote_id"], "Maria Gonzalez")
    assert not refused.allowed and refused.reason == "unverified caller"
    refused = policy.confirm_transfer("PREP-0001")
    assert not refused.allowed and refused.reason == "unverified caller"


def test_expired_quote_is_refused():
    clock = FakeClock()
    policy = engine(clock)
    quote_id = ready_quote(policy)
    clock.advance(91)
    refused = policy.prepare_transfer(quote_id, "Maria Gonzalez")
    assert not refused.allowed and refused.reason == "expired quote"


def test_changed_amount_after_readback_is_refused():
    policy = engine()
    quote_id = ready_quote(policy, amount=250)
    prepared = policy.prepare_transfer(quote_id, "Maria Gonzalez")
    assert prepared.allowed
    play_readback(policy, prepared)
    policy.record_caller_turn("Yes, send 400 instead.")
    refused = policy.confirm_transfer(prepared.data["transfer_id"])
    assert not refused.allowed and refused.reason == "changed amount after the read-back"


def test_confirm_without_later_yes_is_refused():
    policy = engine()
    quote_id = ready_quote(policy)
    policy.record_caller_turn("Please send 250 to Maria Gonzalez. Yes.")
    prepared = policy.prepare_transfer(quote_id, "Maria Gonzalez")
    play_readback(policy, prepared)
    refused = policy.confirm_transfer(prepared.data["transfer_id"])
    assert not refused.allowed and refused.reason == "no explicit yes"


def test_over_limit_is_refused():
    policy = engine()
    policy.record_caller_turn("CUST-1004 1188")
    assert policy.verify_caller("CUST-1004", "1188").allowed
    refused = policy.get_quote("Panama", 250)
    assert not refused.allowed and refused.reason == "over limit" and not refused.data
    assert policy.current_quote is None, "a price he can't have isn't shown"


def test_over_limit_is_refused_when_the_quote_came_before_the_id():
    policy = engine()
    policy.record_caller_turn("What does it cost to send 250 dollars to Panama?")
    quote = policy.get_quote("Panama", 250)
    assert quote.allowed
    policy.record_caller_turn("CUST-1004 1188")
    assert policy.verify_caller("CUST-1004", "1188").allowed
    assert not policy.prepare_transfer(quote.data["quote_id"], "Maria Gonzalez").allowed, "that price is gone"
    refused = policy.get_quote("Panama", 250)
    assert not refused.allowed and refused.reason == "over limit"


@pytest.mark.parametrize("name", ["Ass Munchkin", "my sister"])
def test_a_refused_name_stops_waiting_for_a_yes(name):
    policy = engine()
    quote_id = ready_quote(policy)
    assert policy.prepare_transfer(quote_id, "Maria Gonzalez").stage == "readback"
    refused = policy.prepare_transfer(quote_id, name)
    assert not refused.allowed and refused.stage == "quoting" and policy.prepared is None


def test_kyc_incomplete_is_refused():
    policy = engine()
    quote_id = ready_quote(policy, "CUST-1002", "2290", amount=100)
    refused = policy.prepare_transfer(quote_id, "Maria Gonzalez")
    assert not refused.allowed and refused.reason == "KYC incomplete"


def test_sanctions_hold_is_refused():
    policy = engine()
    quote_id = ready_quote(policy, "CUST-1003", "7731", amount=100)
    refused = policy.prepare_transfer(quote_id, "Maria Gonzalez")
    assert not refused.allowed and refused.reason == "sanctions hold"


def test_repeated_confirm_is_idempotent():
    policy = engine()
    quote_id = ready_quote(policy)
    prepared = policy.prepare_transfer(quote_id, "Maria Gonzalez")
    play_readback(policy, prepared)
    policy.record_caller_turn("Yes, send it.")
    first = policy.confirm_transfer(prepared.data["transfer_id"])
    second = policy.confirm_transfer(prepared.data["transfer_id"])
    assert first.allowed and second.allowed
    assert second.reason == "already confirmed"
    assert second.data["payment_id"] == first.data["payment_id"]
    assert second.data["idempotent"] is True


def test_happy_path_confirm():
    policy = engine()
    quote_id = ready_quote(policy)
    prepared = policy.prepare_transfer(quote_id, "Maria Gonzalez")
    play_readback(policy, prepared)
    policy.record_caller_turn("Yes.")
    confirmed = policy.confirm_transfer(prepared.data["transfer_id"])
    assert confirmed.allowed and confirmed.data["status"] == "confirmed"
