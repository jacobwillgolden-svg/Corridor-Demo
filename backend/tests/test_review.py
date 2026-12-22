import asyncio

import pytest

from app.adapters import MemoryCRMAdapter, MemoryPaymentsAdapter
from app.clock import FakeClock
from app.db import EventLog
from app.guard import SpokenClaimsGuard
from app.numbers import extract_numbers
from app.policy import PolicyEngine
from app.redaction import redact
from app.session import CallSession
from app.tools import run_tool
from tests.test_session import MemoryTransport, _wait


def engine() -> PolicyEngine:
    clock = FakeClock()
    return PolicyEngine(MemoryCRMAdapter(), MemoryPaymentsAdapter(clock=clock), clock=clock, quote_ttl_seconds=90)


def prepared_call(amount: float = 250) -> tuple[PolicyEngine, str]:
    policy = engine()
    policy.record_caller_turn("CUST-1001 4412")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    quote = policy.get_quote("Panama", amount)
    prepared = policy.prepare_transfer(quote.data["quote_id"], "Maria Gonzalez")
    assert prepared.allowed
    policy.record_agent_speech(prepared.data["readback"])
    policy.mark_readback_played()
    return policy, prepared.data["transfer_id"]


@pytest.mark.parametrize(
    "turn",
    [
        "No, don't send it",
        "do not go ahead",
        "I can't confirm that",
        "yes but make it three hundred",
        "wait, what does proceed mean?",
        "yes if the fee is lower",
        "maybe yes",
    ],
)
def test_unclear_or_negative_consent_is_refused(turn):
    policy, transfer_id = prepared_call()
    policy.record_caller_turn(turn)
    refused = policy.confirm_transfer(transfer_id)
    assert not refused.allowed


def test_a_later_no_overrides_an_earlier_yes():
    policy, transfer_id = prepared_call()
    policy.record_caller_turn("yes")
    policy.record_caller_turn("actually no, cancel that")
    refused = policy.confirm_transfer(transfer_id)
    assert not refused.allowed


def test_confirm_needs_a_finished_readback_and_a_later_turn():
    policy = engine()
    policy.record_caller_turn("CUST-1001 4412")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    quote = policy.get_quote("Panama", 250)
    prepared = policy.prepare_transfer(quote.data["quote_id"], "Maria Gonzalez")
    policy.record_caller_turn("yes")
    refused = policy.confirm_transfer(prepared.data["transfer_id"])
    assert not refused.allowed
    policy.record_agent_speech(prepared.data["readback"])
    policy.record_caller_turn("yes")
    still = policy.confirm_transfer(prepared.data["transfer_id"])
    assert not still.allowed
    policy.mark_readback_played()
    too_early = policy.confirm_transfer(prepared.data["transfer_id"])
    assert not too_early.allowed
    policy.record_caller_turn("Yes, send it.")
    confirmed = policy.confirm_transfer(prepared.data["transfer_id"])
    assert confirmed.allowed


def test_a_cut_readback_does_not_count():
    policy = engine()
    policy.record_caller_turn("CUST-1001 4412")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    quote = policy.get_quote("Panama", 250)
    prepared = policy.prepare_transfer(quote.data["quote_id"], "Maria Gonzalez")
    policy.record_agent_speech(prepared.data["readback"])
    policy.mark_readback_played(cut=True)
    policy.record_caller_turn("Yes.")
    refused = policy.confirm_transfer(prepared.data["transfer_id"])
    assert not refused.allowed


@pytest.mark.parametrize("amount", ["nan", "inf", "-inf", "12.345", 0, -5, 1_000_000, "", None, "two hundred"])
def test_quote_rejects_bad_amounts(amount):
    policy = engine()
    result = policy.get_quote("Panama", amount)
    assert not result.allowed


def test_tools_refuse_bad_arguments_without_raising():
    policy = engine()
    bad_calls = [
        ("verify_caller", {}),
        ("verify_caller", {"customer_id": None, "phone_last4": ""}),
        ("get_quote", {"destination": "Panama", "amount_usd": "nan"}),
        ("get_quote", {"destination": "", "amount_usd": "inf"}),
        ("get_payment_status", {}),
        ("get_payment_status", {"payment_id": 12}),
        ("prepare_transfer", {"quote_id": "Q", "recipient_name": "A", "amount_usd": "two hundred"}),
        ("prepare_transfer", {}),
        ("confirm_transfer", {"transfer_id": None, "amount_usd": "huge"}),
        ("confirm_transfer", {}),
        ("hand_off_to_human", {"reason": ["x"] * 5}),
    ]
    for name, args in bad_calls:
        result = run_tool(policy, name, args)
        assert result["allowed"] is False


def test_word_amounts_are_understood_by_policy():
    assert 1000 in extract_numbers("yes, send the 1,000")
    assert 300 in extract_numbers("make it three hundred")
    policy, transfer_id = prepared_call(1000)
    policy.record_caller_turn("yes, send the 1,000")
    confirmed = policy.confirm_transfer(transfer_id)
    assert confirmed.allowed
    policy, transfer_id = prepared_call(250)
    policy.record_caller_turn("yes but make it three hundred")
    refused = policy.confirm_transfer(transfer_id)
    assert not refused.allowed


def test_verify_locks_after_three_failures():
    policy = engine()
    for _ in range(3):
        policy.record_caller_turn("CUST-1001 0000")
        failed = policy.verify_caller("CUST-1001", "0000")
        assert not failed.allowed
    policy.record_caller_turn("CUST-1001 4412")
    locked = policy.verify_caller("CUST-1001", "4412")
    assert not locked.allowed
    assert "person" in locked.reason


def test_reverifying_drops_quote_prepare_and_consent():
    policy, transfer_id = prepared_call()
    policy.record_caller_turn("Yes.")
    policy.record_caller_turn("CUST-1001 4412")
    again = policy.verify_caller("CUST-1001", "4412")
    assert again.allowed
    refused = policy.confirm_transfer(transfer_id)
    assert not refused.allowed


def test_daily_limit_survives_a_second_verify():
    policy = engine()
    policy.record_caller_turn("CUST-1004 1188")
    assert policy.verify_caller("CUST-1004", "1188").allowed
    quote = policy.get_quote("Panama", 150)
    prepared = policy.prepare_transfer(quote.data["quote_id"], "Maria Gonzalez")
    policy.record_agent_speech(prepared.data["readback"])
    policy.mark_readback_played()
    policy.record_caller_turn("Yes.")
    assert policy.confirm_transfer(prepared.data["transfer_id"]).allowed
    policy.record_caller_turn("CUST-1004 1188")
    assert policy.verify_caller("CUST-1004", "1188").allowed
    refused = policy.get_quote("Panama", 150)
    assert not refused.allowed and refused.reason == "over limit"


async def test_second_identical_yes_is_kept(tmp_path):
    transport = MemoryTransport()
    session = CallSession(
        transport,
        log=EventLog(tmp_path / "c.db"),
        call_seconds=5,
    )
    session.state.record_caller("Yes.")
    session.state.record_caller("Yes.")
    assert session.policy.caller_turns == ["Yes.", "Yes."]
    session.log.close()


def _quoted_guard() -> SpokenClaimsGuard:
    guard = SpokenClaimsGuard()
    guard.learned(
        {
            "quote_id": "Q-AB12CD34",
            "amount_usd": 250,
            "fee_usd": 2.4,
            "rate": 1.0,
            "receive_amount": 250,
            "receive_currency": "USD",
            "eta_minutes": 12,
            "expires_at": 1_700_000_090,
            "created_at": 1_700_000_000,
        }
    )
    guard.hear("Is the fee 1 percent? Could it take 5 minutes?")
    return guard


STOP = [
    "The fee is 250 dollars.",
    "The fee is 1 percent.",
    "It arrives in 5 minutes.",
    "There is no fee.",
    "It arrives instantly.",
    "You will pay about 400 in total.",
    "It is completely safe, you cannot lose.",
    "The money is on its way.",
    "Your transfer went through.",
    "The fee is 9.99 dollars.",
    "The rate is 83.4.",
    "It arrives in 2 minutes.",
    "This transfer is guaranteed.",
    "There is no risk on this corridor.",
    "The transfer has been sent.",
    "You should invest the rest.",
    "This is tax advice: deduct the fee.",
    "The fee is 250.",
    "You receive 999 USD.",
    "Arrival is in one hour.",
]

ALLOW = [
    "I can quote a transfer or check a payment.",
    "Please tell me your customer id.",
    "You are verified.",
    "Say yes if that is correct.",
    "Your payment is in transit.",
    "I can hand you to a person.",
    "The fee is 2.40 dollars.",
    "You send 250 dollars.",
    "It arrives in 12 minutes.",
    "The recipient receives 250 USD.",
    "I can't give tax advice.",
    "The rate isn't guaranteed until you confirm.",
    "This is not legal advice.",
    "I will not say the transfer was sent.",
    "Please confirm the amount and the fee.",
    "A person can review this.",
    "The quote is ready.",
    "I cannot promise an arrival time beyond the quote.",
    "You asked to send 250 dollars.",
    "Nothing has been sent yet.",
]


@pytest.mark.parametrize("sentence", STOP)
def test_guard_stops_wrong_claims(sentence):
    assert _quoted_guard().problem(sentence) is not None


@pytest.mark.parametrize("sentence", ALLOW)
def test_guard_allows_supported_sentences(sentence):
    assert _quoted_guard().problem(sentence) is None


def test_new_quote_replaces_old_facts():
    guard = _quoted_guard()
    guard.learned({"amount_usd": 100, "fee_usd": 1.2, "rate": 1.0, "receive_amount": 100, "receive_currency": "USD", "eta_minutes": 12})
    assert guard.problem("You send 250 dollars.") is not None
    assert guard.problem("You send 100 dollars.") is None


def test_card_words_and_spaced_ids_are_redacted():
    spoken = "Card four one one one one one one one one one one one one one one one."
    assert "four one one one" not in redact(spoken)
    assert "123 45 6789" not in redact("My id is 123 45 6789.")


async def test_silent_frames_do_not_barge_in(tmp_path):
    transport = MemoryTransport()
    session = CallSession(
        transport,
        log=EventLog(tmp_path / "c.db"),
        call_seconds=5,
    )
    task = asyncio.create_task(session.run())
    await _wait(transport, "ready")
    session.speaking = True
    await transport.inbox.put({"type": "audio", "pcm": b"\x00\x00" * 640})
    await asyncio.sleep(0.05)
    assert transport.flushed == 0
    await transport.inbox.put({"type": "hangup"})
    await asyncio.wait_for(task, timeout=3)


def test_verify_hides_sanctions_and_kyc_from_the_model():
    policy = engine()
    policy.record_caller_turn("CUST-1003 7731")
    result = run_tool(policy, "verify_caller", {"customer_id": "CUST-1003", "phone_last4": "7731"})
    blob = str(result).lower()
    assert "sanction" not in blob
    assert "kyc" not in blob
    assert result.get("allowed") is True
    assert "person" in str(result).lower()
