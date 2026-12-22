from app.guard import SpokenClaimsGuard
from app.policy import PolicyEngine
from app.redaction import redact
from tests.test_review2 import engine, prepared_call


REFUSE = [
    "yes?",
    "correct?",
    "yes, send the 2.40 dollars",
    "Okay",
]

ALLOW = [
    "Okay, yes",
    "yes, I'm sure",
    "Yes, send it now",
    "Yes, send two hundred and fifty dollars to Maria",
]


def quoted_guard() -> SpokenClaimsGuard:
    guard = SpokenClaimsGuard()
    guard.learned(
        {
            "amount_usd": 250,
            "fee_usd": 2.4,
            "rate": 1.0,
            "receive_amount": 250,
            "receive_currency": "PAB",
            "eta_minutes": 12,
        }
    )
    return guard


def test_questions_and_fee_restatements_are_not_consent():
    for turn in REFUSE:
        policy, transfer_id = prepared_call()
        policy.record_caller_turn(turn)
        assert not policy.confirm_transfer(transfer_id).allowed, turn


def test_plain_yes_forms_and_a_first_name_are_consent():
    for turn in ALLOW:
        policy, transfer_id = prepared_call()
        policy.record_caller_turn(turn)
        assert policy.confirm_transfer(transfer_id).allowed, turn


def test_minutes_are_a_time_even_beside_a_fee():
    guard = quoted_guard()
    assert guard.problem("You send $250, the fee is $2.40, and it takes about 12 minutes.") is None
    assert (
        guard.problem(
            "Your 250 dollars should arrive in about 12 minutes, and the fee is 2 dollars and 40 cents."
        )
        is None
    )


def test_panama_receive_amount_may_be_spoken_in_balboas():
    policy = engine()
    policy.record_caller_turn("CUST-1001 4412")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    quote = policy.get_quote("Panama", 250)
    assert quote.data["receive_currency"] == "PAB"
    assert quote.data["receive_amount"] == 250
    assert quoted_guard().problem("Maria receives 250 balboas.") is None


def test_receive_only_readback_is_refused_and_a_later_full_readback_recovers():
    policy = engine()
    policy.record_caller_turn("CUST-1001 4412")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    quote = policy.get_quote("Panama", 250)
    prepared = policy.prepare_transfer(quote.data["quote_id"], "Maria Gonzalez")
    policy.record_agent_speech(
        "Maria Gonzalez will get 250 dollars, and our fee is 2 dollars and 40 cents. Okay to send?"
    )
    policy.mark_readback_played()
    policy.record_caller_turn("yes")
    refused = policy.confirm_transfer(prepared.data["transfer_id"])
    assert not refused.allowed
    policy.record_agent_speech(prepared.data["readback"])
    policy.mark_readback_played()
    policy.record_caller_turn("yes")
    assert policy.confirm_transfer(prepared.data["transfer_id"]).allowed


def test_a_read_back_in_his_own_words_does_not_count():
    policy = engine()
    policy.record_caller_turn("CUST-1001 4412")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    quote = policy.get_quote("Panama", 250)
    prepared = policy.prepare_transfer(quote.data["quote_id"], "Maria Gonzalez")
    policy.record_agent_speech(
        "I'm sending two fifty dollars to Maria Gonzalez in Panama. The fee's $2.40, and it takes 12 minutes. Yes or no?"
    )
    policy.mark_readback_played()
    policy.record_caller_turn("yes")
    assert not policy.confirm_transfer(prepared.data["transfer_id"]).allowed
    policy.record_agent_speech(f"I need a clear yes. {prepared.data['readback']}")
    policy.mark_readback_played()
    policy.record_caller_turn("yes")
    assert policy.confirm_transfer(prepared.data["transfer_id"]).allowed


STOP = [
    "We won't charge you anything.",
    "It costs nothing to send.",
    "She'll have it in a few seconds.",
    "It'll be there before lunch.",
    "The payment has landed.",
    "I've just sent it.",
    "We've processed your transfer.",
    "Our fee is just over a dollar.",
]


def test_topic_claims_without_a_matching_fact_are_stopped():
    guard = quoted_guard()
    for sentence in STOP:
        assert guard.problem(sentence) is not None, sentence


def test_topic_questions_not_yet_and_offers_to_check_pass():
    guard = quoted_guard()
    assert guard.problem("What is the fee?") is None
    assert guard.problem("Nothing has been sent yet.") is None
    assert guard.problem("I can check the payment status.") is None
    assert guard.problem("The fee is $2.40.") is None
    assert guard.problem("It arrives in 12 minutes.") is None


def test_double_digit_words_and_dashed_ids_are_redacted():
    spoken = redact("The last four is double four one two.")
    assert "double" not in spoken.lower()
    assert "four one two" not in spoken
    dashed = redact("The reference is 12-345-678.")
    assert "12-345-678" not in dashed
    assert "12345678" not in dashed.replace("-", "")
