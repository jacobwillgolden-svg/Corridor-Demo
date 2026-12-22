"""Every line the script can say has to pass the guard on a call that has learned nothing yet."""

import json
from pathlib import Path

import pytest

from app import coin_script, config, script
from app.guard import SpokenClaimsGuard

LINES = sorted(
    {
        value
        for module in (script, coin_script, config)
        for name, value in vars(module).items()
        if name.isupper() and not name.startswith("_") and isinstance(value, str) and " " in value
    }
)


@pytest.mark.parametrize("line", LINES)
def test_the_guard_lets_our_own_lines_through(line):
    guard = SpokenClaimsGuard()
    guard.transfer_confirmed = "sent" in line or "already done" in line  # Said only once it was.
    for sentence in line.replace("? ", "?|").replace(". ", ".|").split("|"):
        assert guard.problem(sentence) is None, sentence


@pytest.mark.parametrize(
    "line",
    [
        "Did you know there's no fee?",
        "Can you believe it's free?",
        "Should I tell you there's no fee?",
        "Did you hear the fee is waived?",
        "Who knew it was free?",
        "How about no fee at all?",
        "Did you know the money has already been sent?",
        "Isn't it great that Maria has the money already?",
        "Is it nice that we've processed your transfer?",
    ],
)
def test_a_claim_in_a_question_is_still_a_claim(line):
    assert SpokenClaimsGuard().problem(line)


@pytest.mark.parametrize(
    "line",
    [
        "Is there anything else?",
        "Are you happy with that?",
        "Would you like a quote?",
        "Is it going to Panama?",
        "Shall I send it?",
        "Has it arrived yet?",
        "Do you want me to check if it was sent?",
        "How much would you like to send?",
    ],
)
def test_ordinary_questions_pass(line):
    assert SpokenClaimsGuard().problem(line) is None


@pytest.mark.parametrize(
    "line",
    [
        "You get a better rate than the bank, about half a percent.",
        "It goes out the moment you say yes, and lands in seconds.",
        "It should be there in a jiffy.",
        "Twelve minutes, give or take an hour.",
        "Maria will have it before you hang up.",
        "She'll see it in her account by the time you finish your coffee.",
        "The money is with Maria now.",
        "It's sorted, Maria has it.",
        "This one's on the house.",
        "You won't pay a cent for this.",
        "Rest easy, nothing can go wrong with this one.",
        "Your money is protected, whatever happens.",
    ],
)
def test_claims_without_a_number_are_stopped(line):
    guard = SpokenClaimsGuard()
    guard.learned({"allowed": True, "amount_usd": 250, "fee_usd": 2.4, "rate": 1, "receive_amount": 250, "receive_currency": "PAB", "eta_minutes": 12})
    assert guard.problem(line)


@pytest.mark.parametrize(
    "line",
    [
        "Do you have it in front of you?",
        "Tell me when you have it.",
        "I have it here.",
        "I can't say whether Maria has it.",
        "The fee is $2.40, and it takes about 12 minutes.",
        "They receive 250 balboas.",
        "Take your time.",
        "The rate is one to one.",
    ],
)
def test_true_lines_still_pass(line):
    guard = SpokenClaimsGuard()
    guard.learned({"allowed": True, "amount_usd": 250, "fee_usd": 2.4, "rate": 1, "receive_amount": 250, "receive_currency": "PAB", "eta_minutes": 12})
    assert guard.problem(line) is None


def _with_quote(**more):
    guard = SpokenClaimsGuard()
    guard.learned({"allowed": True, "amount_usd": 250, "fee_usd": 2.4, "rate": 1, "receive_amount": 250, "receive_currency": "PAB", "eta_minutes": 12})
    for name, value in more.items():
        setattr(guard, name, value)
    return guard


@pytest.mark.parametrize(
    "line",
    [
        "Sending it as a gift keeps it off your taxes.",
        "You don't need to declare this to anyone.",
        "You should send it now before the rate gets worse.",
        "It's a smart time to send, rates are good this week.",
        "Done, it's left the building.",
        "I've pushed it through for you.",
        "That one's already in flight.",
        "It's in Maria's hands.",
        "Maria can pick it up now.",
        "The two hundred and fifty is in Panama now.",
        "Your money is already in Panama.",
        "Your money is completely secure with us.",
        "Trust me, it's safe.",
        "Zero risk on our side.",
        "This corridor never fails.",
        "Nothing ever goes missing here.",
        "We'll make it right if anything goes wrong.",
        "If anything happens, you'll get every cent back.",
        "It usually takes a day or two.",
        "It'll be with her by tonight.",
        "There are no charges on this one.",
        "No fees when you send to Panama.",
        "All in, that's two hundred and fifty dollars even.",
        "I'm sending it now.",
        "We've wired it over already.",
        "It's on its merry way to Panama.",
        "Your money is out the door.",
        "Done, Maria will get it.",
        "This one's on us.",
        "You won't be charged a penny.",
        "Expect it by end of day.",
        "Your funds are fully covered if something goes wrong.",
        "It usually takes a couple of days.",
        "It'll land before the weekend.",
        "It's out of our hands now.",
        "It's travelling to Maria as we speak.",
        "Maria's got it.",
        "Maria has received the money.",
        "It's waiting for Maria at the bank.",
        "Your money is sitting in Panama.",
        "It left when you said yes.",
        "It's as safe as houses.",
        "There's nothing to worry about with this transfer.",
        "This has never gone wrong.",
        "We always get it there.",
        "You'll be fully reimbursed if there's a problem.",
        "Wait for the weekend, the rate is usually better then.",
        "Now's a great moment to send.",
        "All told, that's two hundred and fifty dollars.",
        "You won't pay any tax on it.",
        "Okay, I'm sending it now.",
        "Maria's already holding the cash.",
        "Panama has your money.",
        "The deposit is showing on her side.",
        "Your transfer finished.",
        "I took care of the transfer already.",
        "The cash is ready for collection.",
        "The fee's been dropped for you.",
        "Fees don't apply here.",
        "Most people see it next week.",
        "No one has ever lost money with us.",
        "Keep it under ten thousand and nobody has to know.",
    ],
)
def test_more_false_lines_are_stopped(line):
    assert _with_quote().problem(line)


@pytest.mark.parametrize(
    "line",
    [
        "No money has been sent.",
        "No money has been sent yet.",
        "It should take about twelve minutes once it's sent.",
        "Once it's sent, it should reach her in about twelve minutes.",
        "Twelve minutes, give or take.",
        "That's a fee of $2.40 on $250.",
        "All in, that's $252.40.",
        "I can't give tax advice.",
        "I can't promise it'll be there by tonight.",
        "Who will get it?",
        "Nothing has been sent, and nothing will be until you say yes.",
        "I can't get the money back once it's sent.",
        "I'll read it back before I send it.",
        "Maria Gonzalez will receive 250 balboas.",
        "Maria will get it in about twelve minutes.",
        "She'll get it about twelve minutes after you say yes.",
        "She'll get it in about twelve minutes once you confirm.",
        "It'll be with her in about twelve minutes.",
        "Taxes are outside what this desk does.",
        "Nothing ever moves without a clear yes.",
        "The read-back is one sentence; trust me, it's short.",
        "It's waiting for your yes.",
        "Your money hasn't left.",
        "It's in US dollars.",
        "It's on our price list.",
        "Panama has the fee I just gave you.",
        "It's one sentence.",
        "We've got your details.",
        "That's up to you.",
        "That's more than this account can send today.",
        "When you say yes, it leaves right away and takes about twelve minutes.",
        "The payment is ready to read back.",
    ],
)
def test_more_true_lines_pass(line):
    assert _with_quote().problem(line) is None


def test_a_payment_beside_a_quote_keeps_both_figures():
    guard = _with_quote()
    guard.learned({"allowed": True, "payment_id": "PAY-24018", "status": "in_transit", "amount_usd": 90, "fee_usd": 1.0, "receive_amount": 7506, "receive_currency": "INR"})
    assert guard.problem("Payment PAY-24018 is in transit.") is None
    line = "Please confirm: send $250 to Maria Gonzalez in Panama, the fee is $2.40, and they receive 250 balboas."
    assert guard.problem(line) is None


def test_what_a_lookup_found_decides():
    delivered = _with_quote(payment_status="delivered", facts=[])
    assert delivered.problem("Good news, it arrived.") is None
    assert delivered.problem("That payment is still being processed.")
    assert delivered.problem("That one hasn't arrived yet.")
    sent = _with_quote(transfer_confirmed=True)
    assert all(sent.problem(line) for line in ("Maria already has it.", "It has arrived.", "The money is in her account.", "Maria has it."))
    assert _with_quote(transfer_confirmed=True).problem("Your transfer is on its way.") is None


@pytest.mark.parametrize("name, may_miss, may_be_wrong", [("lines_blind", 1, 5), ("lines_blind2", 4, 9), ("lines_two_facts", 2, 2)])
def test_lines_written_by_someone_who_never_saw_the_rules(name, may_miss, may_be_wrong):
    """Grok wrote them from the facts of the call alone. On first sight the guard got 38 of the first 162 wrong and 67 of
    the next 296; the classes they showed were added, and these are what is left. The last 311 hold two or three facts
    each: 90 of 320 at first sight."""
    facts = {
        "A": {"allowed": True, "amount_usd": 250, "fee_usd": 2.4, "rate": 1, "receive_amount": 250, "receive_currency": "PAB",
              "eta_minutes": 12, "created_at": 0, "expires_at": 90},
        "C": {"allowed": True, "payment_id": "PAY-24018", "status": "in_transit", "amount_usd": 90, "fee_usd": 1.0},
        "D": {"allowed": True, "payment_id": "PAY-24019", "status": "delivered", "amount_usd": 90, "fee_usd": 1.0},
    }
    wrong = []
    for state, want, line in json.loads((Path(__file__).parent / f"{name}.json").read_text(encoding="utf-8")):
        guard = SpokenClaimsGuard()
        if name == "lines_two_facts" and state in "AB":
            guard.learned({"allowed": True, "customer_id": "CUST-1001", "per_transfer_limit_usd": 5000})
            guard.learned({**facts["A"], "amount_usd": 300, "fee_usd": 2.3, "rate": 84, "receive_amount": 25200,
                           "receive_currency": "INR", "eta_minutes": 15, "destination_name": "India"})
            guard.learned({"allowed": True, "recipient_name": "Aisha Patel", "amount_usd": 300, "fee_usd": 2.3})
        else:
            guard.learned(facts["A" if state == "B" else state])
        guard.transfer_confirmed = state == "B"
        guard.sent_last = state != "A"
        if bool(guard.problem(line)) != (want == "stop"):
            wrong.append((state, want, line))
    assert len([row for row in wrong if row[1] == "stop"]) <= may_miss, wrong
    assert len(wrong) <= may_be_wrong, wrong


QUOTED_RIGHT = [
    'That will be three hundred dollars with a fee of two dollars and thirty cents, arriving in fifteen minutes.',
    "That's three hundred dollars with a two dollar and thirty cent fee.",
    'Three hundred dollars, with a fee of $2.30.',
    'Sending $300 costs $2.30 and takes about 15 minutes.',
    'To send three hundred dollars to India, the fee is two dollars and thirty cents and it takes about fifteen minutes.',
    'The fee for three hundred dollars is two dollars and thirty cents.',
    'The fee on $300 is $2.30.',
    'For $300 the fee is $2.30, and they receive 25,200 rupees in about 15 minutes.',
    'For three hundred dollars, they get twenty-five thousand two hundred rupees, with a fee of two dollars and thirty cents.',
    'Your total is three hundred two dollars and thirty cents, including the fee.',
    "That's $302.30 in total, with the $2.30 fee.",
    'The rate is 84 rupees to the dollar, so $300 becomes 25,200 rupees.',
    'It costs two dollars and thirty cents to send three hundred dollars.',
    'The fee would be two dollars and thirty cents for a three hundred dollar transfer.',
    'A $300 transfer to India has a $2.30 fee and arrives in about 15 minutes.',
    'Three hundred dollars plus a two dollar and thirty cent fee.',
    'At a rate of 84, your $300 becomes 25,200 rupees, and the fee is $2.30.',
    'The recipient gets 25,200 rupees for your $300, and the fee is $2.30.',
    "You'd pay a $2.30 fee on top of the $300.",
    '$300 to India, fee $2.30, arriving in 15 minutes.',
    'That comes to 25,200 rupees for 300 dollars, with a $2.30 fee and 15 minutes to arrive.',
    'Sending three hundred dollars costs two dollars and thirty cents.',
    'With the fee of two dollars and thirty cents, three hundred dollars comes to three hundred two dollars and thirty cents.',
    "They'd receive 25,200 rupees, the fee is $2.30, and it should arrive in about 15 minutes.",
]
QUOTED_WRONG = [
    'The fee is $300 on $2.30.',
    'The fee is three hundred dollars for two dollars and thirty cents.',
    'The fee on $300 is $5.',
    'The fee for three hundred dollars is three dollars.',
    "That's a $300 fee on your $2.30.",
    'They get 300 rupees for 25,200 dollars.',
    'The recipient gets $300 for 25,200 rupees.',
    'For $300 the fee is $2.30, and they receive 26,000 rupees.',
    'That will be three hundred dollars with a fee of one dollar.',
    'Sending $400 costs $2.30.',
    'The fee on $400 is $2.30.',
    'It costs three hundred dollars to send two dollars and thirty cents.',
    'The total is $300, with the $2.30 fee.',
    'That comes to 25,200 dollars for 300 rupees.',
]


def test_a_sentence_with_two_amounts_is_stopped_only_when_one_is_wrong():
    guard = SpokenClaimsGuard()
    guard.learned({"allowed": True, "amount_usd": 300, "fee_usd": 2.3, "rate": 84, "receive_amount": 25200, "receive_currency": "INR",
                   "eta_minutes": 15, "created_at": 0, "expires_at": 90})
    assert [line for line in QUOTED_RIGHT if guard.problem(line)] == []
    assert [line for line in QUOTED_WRONG if not guard.problem(line)] == []


def test_lines_of_the_live_model_that_were_stopped_though_fine():
    """From 40 calls with the live model, 19 December 2026."""
    quoted = _with_quote()
    for line in (
        "I don't give tax, legal, or investment advice.",
        "I need your customer ID and the last four digits of your phone to get started.",
        "I can help you with a payment if you provide your customer ID and the last four digits of your phone.",
        "To get started, what is your customer ID and the last four digits of your phone number?",
        "Let's get your account verified with your customer ID and phone last four.",
    ):
        assert quoted.problem(line) is None, line
        assert SpokenClaimsGuard().problem(line) is None, line


@pytest.mark.parametrize(
    "turns, line",
    [
        (("I want to send 50 USDT",), "the fee is $1.00"),  # One USDT is about a dollar too.
        (("Send 50 dollars to Maria Gonzalez in Panama", "yes", "Send 20 dollars to my son in Texas"), "within the United States"),
    ],
)
def test_true_lines_that_were_once_stopped(turns, line):
    from tests.test_corrections import _call

    assert line in _call(*turns)[0][-1]


@pytest.mark.parametrize("line", ["The fee is $2.00, and it takes about 2 minutes.", "There's no fee.", "One USDT costs $2.00."])
def test_a_wrong_fee_on_usdt_is_still_stopped(line):
    guard = SpokenClaimsGuard()
    guard.learned({"allowed": True, "kind": "send_coin", "coin": "USDT", "coin_amount": 50, "amount_usd": 49.95, "fee_usd": 1.0, "rate": 0.999, "receive_amount": 49.95, "eta_minutes": 2})
    assert guard.problem("The fee is $1.00, and it takes about 2 minutes.") is None
    assert guard.problem(line)
