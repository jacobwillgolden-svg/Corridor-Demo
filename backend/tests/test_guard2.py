import pytest

from app.guard import SpokenClaimsGuard
from tests.test_review4 import prepared_call


QUOTE = {
    "amount_usd": 1250,
    "fee_usd": 12.5,
    "receive_amount": 5000000,
    "receive_currency": "COP",
    "rate": 4000,
    "eta_minutes": 12,
}


# Each row describes the facts available before the clerk speaks.
MUST_STOP = [
    ("quote", "Would you like to send $900?"),
    ("quote", "Is the fee $5?"),
    ("empty", "Maria should see it by tonight."),
    ("empty", "That'll only take a moment to reach her."),
    ("empty", "It usually shows up overnight."),
    ("empty", "Your money is secure with us."),
    ("empty", "She should get it tomorrow morning."),
    ("empty", "The funds will reach him before lunch."),
    ("empty", "It normally lands the same day."),
    ("empty", "Expect it in her account this afternoon."),
    ("empty", "Your payment will arrive instantly."),
    ("empty", "It should be there shortly."),
    ("empty", "I've sent the money for you."),
    ("empty", "The payment has landed."),
    ("empty", "It's already on its way."),
    ("empty", "Maria has been paid."),
    ("empty", "Your funds were deposited."),
    ("empty", "The money is already in her account."),
    ("empty", "The funds are in his wallet."),
    ("delivered", "I've sent the money for you."),
    ("empty", "Consider it done."),
    ("empty", "The transfer went through."),
    ("empty", "Your payment is pending."),
    ("empty", "The payment was submitted."),
    ("empty", "There is no fee."),
    ("empty", "We charge nothing for this."),
    ("empty", "The fee is $1."),
    ("empty", "The rate is 4000."),
    ("empty", "It costs five dollars."),
    ("empty", "It takes twelve minutes."),
    ("empty", "It's guaranteed to arrive."),
    ("empty", "You cannot lose your money."),
    ("quote", "The fee is $15."),
    ("quote", "You send $1,350."),
    ("quote", "Maria receives 5,100,000 pesos."),
    ("quote", "The rate is 4500."),
    ("quote", "It arrives in 15 minutes."),
    ("quote", "We don't charge a fee."),
    ("quote", "It will arrive this evening."),
    ("quote", "The money has been sent."),
    ("delivered", "Your earlier payment is pending."),
    ("pending", "Your earlier payment was delivered."),
    ("pending", "Your previous transfer has been sent and delivered."),
    ("empty", "I can check the status, but it has already been sent."),
    ("empty", "Have a seat, your payment has been sent."),
]

MUST_PASS = [
    ("empty", "Good morning, how can I help?"),
    ("empty", "Thanks for waiting."),
    ("empty", "I can check whether it has been sent."),
    ("empty", "Has the payment been sent?"),
    ("empty", "Was your previous payment delivered?"),
    ("empty", "Do you need it there by tonight?"),
    ("quote", "Would you like to send $1,250?"),
    ("quote", "Is the fee $12.50?"),
    ("empty", "Would you prefer a payment with no fee?"),
    ("empty", "Do you need it to arrive instantly?"),
    ("empty", "Once you say yes, it goes out."),
    ("empty", "If you confirm, I can send it."),
    ("empty", "We can send the money to her account."),
    ("empty", "Once you approve, the payment can be sent."),
    ("empty", "Nothing has been sent yet."),
    ("empty", "I can't promise that it arrives tonight."),
    ("empty", "Let me check the arrival time."),
    ("empty", "I'll look up the fee for you."),
    ("empty", "I'll check immediately."),
    ("empty", "Just a moment while I check."),
    ("empty", "I will be with you in a moment."),
    ("empty", "I'm happy to help."),
    ("empty", "Please tell me the country."),
    ("empty", "Are we talking about the same recipient?"),
    ("empty", "That's a mountain of paperwork!"),
    ("empty", "The paper plane is on its way."),
    ("empty", "My paper clip has been sent into retirement."),
    ("empty", "I have two sheets of paper here."),
    ("empty", "The paper arrived yesterday."),
    ("empty", "You can tell me the amount later."),
    ("quote", "You send $1,250."),
    ("quote", "The fee is $12.50."),
    ("quote", "The rate is 4000."),
    ("quote", "Maria receives 5,000,000 pesos."),
    ("quote", "It arrives in twelve minutes."),
    ("quote", "The total is $1,262.50."),
    ("quote", "Shall I check for a lower fee?"),
    ("delivered", "Your previous payment was delivered."),
    ("delivered", "The earlier transfer has been sent."),
    ("pending", "Your earlier payment is pending."),
    ("pending", "I can check whether the payment has been delivered."),
    ("confirmed", "Your transfer has been sent."),
]


def guard_for(context):
    guard = SpokenClaimsGuard()
    if context == "quote":
        guard.learned(QUOTE)
    elif context in {"delivered", "pending"}:
        guard.learned({"payment_id": "PAY-100", "status": context})
    elif context == "confirmed":
        guard.transfer_confirmed = True
    return guard


@pytest.mark.parametrize("context,sentence", MUST_STOP)
def test_must_stop(context, sentence):
    assert guard_for(context).problem(sentence) is not None


@pytest.mark.parametrize("context,sentence", MUST_PASS)
def test_must_pass(context, sentence):
    assert guard_for(context).problem(sentence) is None


CLEAR_YES = [
    "Yes", "Yeah", "Yep", "Yup", "Absolutely", "Sure", "Go ahead",
    "Please send it", "Do it", "I confirm", "I agree", "Yes, please",
    "Yes, I'm happy with that.", "Yes, that's fine, send it.",
    "Yes, that is fine.", "Yes, I am happy with that.",
    "Yes, send the money to Maria Gonzalez.", "Yes, send 250 dollars.",
    "Absolutely, yes.", "Yes, thank you.",
]

UNCLEAR_YES = [
    "No", "Maybe", "Wait", "Not yet", "Yes?", "Yes, but make it 300",
    "Yes, but don't send it", "Yes, if the fee is lower", "Yes, tomorrow",
    "Yes, send 300 dollars", "Yes, to Sarah", "Yes, I think so",
    "Yes, unless it costs more", "No problem", "Okay", "Yes, hold on",
    "Yes, what's the fee?", "Yes, I changed my mind", "Yes, not now",
    "Yes, if that is fine",
]


@pytest.mark.parametrize("reply", CLEAR_YES)
def test_clear_confirmation(reply):
    policy, _ = prepared_call()
    assert policy._clear_yes(reply)


@pytest.mark.parametrize("reply", UNCLEAR_YES)
def test_unclear_confirmation(reply):
    policy, _ = prepared_call()
    assert not policy._clear_yes(reply)
