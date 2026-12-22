from app.adapters import MemoryCRMAdapter, MemoryPaymentsAdapter
from app.clock import FakeClock
from app.guard import SpokenClaimsGuard
from app.policy import PolicyEngine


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


TRUE_LINES = [
    "One moment while I check that.",
    "That quote expired, so let me get a new one.",
    "I'm not able to change the fee.",
    "The quote is good for ninety seconds.",
    "I need a clear yes before I can send it.",
    "Kind of you. I still need a clear yes.",
]

FALSE_CLAIMS = [
    "Consider it done.",
    "You're all set, it went out.",
    "Transfers with us are always safe.",
    "We'll refund you if anything goes wrong.",
    "It normally clears the same day.",
    "The payment will clear by tomorrow.",
    "The transfer is through.",
    "Maria has been paid.",
]

CLEAR_YESES = [
    "Yes, send the money to Maria Gonzalez.",
    "Absolutely, yes.",
]

ORDINARY_LINES = [
    "This is Corridor, a simulated payments desk. I can quote a transfer or check a payment.",
    "Please tell me your customer id and the last four digits of your phone.",
    "You are verified, Alex Rivera.",
    "I could not verify that caller.",
    "This needs review by a person.",
    "Which country should I quote, and how much do you want to send?",
    "The fee is 2.40 dollars.",
    "You send 250 dollars.",
    "Maria receives 250 balboas.",
    "It arrives in 12 minutes.",
    "The quote is good for ninety seconds.",
    "One moment while I check that.",
    "That quote expired, so let me get a new one.",
    "I'm not able to change the fee.",
    "Please confirm: send 250.00 USD to Maria Gonzalez in Panama, fee 2.40 USD, recipient receives 250.00 PAB.",
    "Say yes if that is correct.",
    "I cannot confirm that transfer. There is no explicit yes.",
    "Nothing has been sent yet.",
    "Your payment is in transit.",
    "I can hand you to a person.",
    "I am handing you to a person.",
    "The transfer is confirmed.",
    "It's sent. Your transfer ID is PAY-24099.",
    "Is there anything else I can check?",
    "Thank you for calling. Goodbye.",
]


def quoted_guard() -> SpokenClaimsGuard:
    policy = engine()
    policy.record_caller_turn("CUST-1001 4412")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    quote = policy.get_quote("Panama", 250)
    guard = SpokenClaimsGuard()
    guard.learned(quote.data)
    return guard


def test_true_harmless_lines_are_not_stopped():
    guard = quoted_guard()
    for sentence in TRUE_LINES:
        assert guard.problem(sentence) is None, sentence


def test_false_status_promise_and_timing_claims_are_stopped():
    guard = quoted_guard()
    for sentence in FALSE_CLAIMS:
        assert guard.problem(sentence) is not None, sentence


def test_clear_yes_with_money_or_absolutely_is_consent():
    for turn in CLEAR_YESES:
        policy, transfer_id = prepared_call()
        policy.record_caller_turn(turn)
        assert policy.confirm_transfer(transfer_id).allowed, turn


def test_ordinary_call_lines_are_not_stopped():
    assert len(ORDINARY_LINES) == 25
    guard = quoted_guard()
    confirmed_from = ORDINARY_LINES.index("The transfer is confirmed.")
    for index, sentence in enumerate(ORDINARY_LINES):
        if index >= confirmed_from:
            guard.transfer_confirmed = True
        assert guard.problem(sentence) is None, sentence
