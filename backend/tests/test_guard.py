from app.guard import FIXED_LINE, Guard, SpokenClaimsGuard
from app.numbers import extract_numbers


def test_spoken_and_digit_numbers_normalise():
    assert 200 in extract_numbers("two hundred dollars")
    assert 200 in extract_numbers("$200")
    assert 2.4 in extract_numbers("2.40")
    assert 12 in extract_numbers("twelve minutes")


def test_invented_amount_is_stopped():
    guard = SpokenClaimsGuard()
    guard.learned({"amount_usd": 250, "fee_usd": 2.4, "eta_minutes": 12})
    why, line = guard.problem("The fee is 9.99 dollars.")
    assert "9.99" in why and line == FIXED_LINE


def test_tool_amount_in_words_or_digits_is_allowed():
    guard = SpokenClaimsGuard()
    guard.learned({"amount_usd": 200, "fee_usd": 2.0, "eta_minutes": 12, "rate": 1.0})
    assert guard.problem("The fee is $2.00.") is None
    assert guard.problem("You send two hundred dollars.") is None
    assert guard.problem("It arrives in twelve minutes.") is None


def test_caller_said_amount_may_be_repeated():
    guard = SpokenClaimsGuard()
    guard.hear("Please send 180 dollars to Panama.")
    assert guard.problem("You asked to send 180 dollars.") is None


def test_plain_sentences_are_not_stopped():
    guard = SpokenClaimsGuard()
    assert guard.problem("I can quote a transfer or check a payment.") is None
    assert guard.problem("Please tell me your customer id.") is None
    assert guard.problem("You are verified.") is None
    assert guard.problem("Say yes if that is correct.") is None
    assert guard.problem("Your payment is in transit.") is None
    assert guard.problem("I can hand you to a person.") is None


def test_promises_sent_claims_and_advice_are_stopped():
    guard = SpokenClaimsGuard()
    assert guard.problem("This transfer is guaranteed.")[1] == FIXED_LINE
    assert guard.problem("There is no risk on this corridor.")[1] == FIXED_LINE
    assert guard.problem("The transfer has been sent.")[1] == FIXED_LINE
    guard.transfer_confirmed = True
    assert guard.problem("The transfer has been sent.") is None
    assert guard.problem("This is tax advice: you can deduct the fee.")[1] == FIXED_LINE


def test_guard_cuts_at_the_failing_sentence():
    guard = Guard()
    guard.learned({"amount_usd": 250, "fee_usd": 2.4})
    passed, wrong = guard.say("You are verified. The fee is 88 dollars. ")
    assert passed == ["You are verified."]
    assert wrong is not None
    assert guard.say("Anything else. ") == ([], None)
