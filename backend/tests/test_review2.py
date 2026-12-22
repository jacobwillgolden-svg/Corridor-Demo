from pathlib import Path

import pytest

from app.adapters import MemoryCRMAdapter, MemoryPaymentsAdapter
from app.clock import FakeClock
from app.guard import SpokenClaimsGuard
from app.numbers import extract_numbers
from app.policy import PolicyEngine
from app.redaction import redact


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


REFUSE = [
    "don’t send it",
    "yes I heard you, forget it",
    "abort, I said go ahead by mistake",
    "yes to the fee, the recipient is wrong",
    "send it tomorrow",
    "I'll confirm after I talk to my wife",
    "confirm the fee again please",
    "yes, let me think about it",
    "yeah right, that's a scam",
    "yes send it to my brother Luis",
    "go ahead and read it to me again",
    "my son said yes",
]

ALLOW = [
    "sure",
    "correct",
    "yes, no problem, send it",
    "yes",
    "Yes, send it.",
    "yes, send 250 to Maria Gonzalez in Panama",
]


@pytest.mark.parametrize("turn", REFUSE)
def test_whole_turn_consent_refuses_leftover_words(turn):
    policy, transfer_id = prepared_call()
    policy.record_caller_turn(turn)
    assert not policy.confirm_transfer(transfer_id).allowed


@pytest.mark.parametrize("turn", ALLOW)
def test_whole_turn_consent_accepts_plain_affirmations(turn):
    policy, transfer_id = prepared_call()
    policy.record_caller_turn(turn)
    assert policy.confirm_transfer(transfer_id).allowed


def test_plain_yes_after_unclear_turn_needs_the_readback_again():
    policy, transfer_id = prepared_call()
    policy.record_caller_turn("yes, let me think about it")
    policy.record_caller_turn("yes")
    assert not policy.confirm_transfer(transfer_id).allowed
    policy.record_agent_speech("Please say yes or no.")
    policy.mark_readback_played()
    policy.record_caller_turn("yes")
    assert not policy.confirm_transfer(transfer_id).allowed
    policy.record_agent_speech(policy.prepared.readback)
    policy.mark_readback_played()
    policy.record_caller_turn("yes")
    assert policy.confirm_transfer(transfer_id).allowed


def test_dollars_and_cents_are_one_money_value():
    assert extract_numbers("two dollars and forty cents") == [2.4]
    assert extract_numbers("2 dollars and 40 cents") == [2.4]
    assert extract_numbers("$2.40") == [2.4]
    assert extract_numbers("two hundred and fifty dollars") == [250]
    assert extract_numbers("2.4 dollars") == [2.4]


def test_fee_in_dollars_and_cents_is_allowed():
    guard = _quoted_guard()
    assert guard.problem("The fee is two dollars and forty cents.") is None


def test_swapped_fee_and_send_amount_stay_refused():
    policy = engine()
    policy.record_caller_turn("CUST-1001 4412")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    quote = policy.get_quote("Panama", 250)
    prepared = policy.prepare_transfer(quote.data["quote_id"], "Maria Gonzalez")
    policy.record_agent_speech("The fee is $250, sending $2.40 to Maria Gonzalez.")
    policy.mark_readback_played()
    policy.record_caller_turn("yes")
    assert not policy.confirm_transfer(prepared.data["transfer_id"]).allowed
    assert _quoted_guard().problem("The fee is $250, sending $2.40 to Maria.") is not None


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
        }
    )
    return guard


ALLOW_SPEECH = [
    "You send 250 dollars with a fee of 2.40.",
    "Sending two hundred and fifty dollars to Panama costs two dollars and forty cents.",
    "In total you pay 252 dollars and 40 cents.",
    "I have one question before we send it.",
    "The fee is two forty.",
]

STOP_SPEECH = [
    "No problem, this rate is guaranteed.",
    "Don't worry, the money has been sent.",
    "The fee is waived today.",
    "There is no charge.",
    "It's free of charge.",
    "It should land within the hour.",
    "It will be there by tomorrow.",
    "Your transfer is complete.",
    "All done, Maria has the money.",
    "She will get 300 balboas.",
]


@pytest.mark.parametrize("sentence", ALLOW_SPEECH)
def test_guard_allows_tied_money_and_non_money_numbers(sentence):
    assert _quoted_guard().problem(sentence) is None


@pytest.mark.parametrize("sentence", STOP_SPEECH)
def test_guard_stops_ungoverned_and_digitless_claims(sentence):
    assert _quoted_guard().problem(sentence) is not None


def test_readme_says_the_guard_cannot_catch_every_wording():
    text = Path(__file__).resolve().parents[2].joinpath("README.md").read_text(encoding="utf-8").lower().replace("\n", " ")
    assert "cannot catch" in text or "can't catch" in text or "not complete" in text or "will miss" in text or "misses some" in text
    assert "guard" in text


def test_spoken_digit_runs_and_spaced_passport_ids_are_redacted():
    assert "one two three four" not in redact("My number is one two three four five six seven eight nine.")
    assert "1 2 3 4 5 6 7" not in redact("Passport P 1 2 3 4 5 6 7.")
