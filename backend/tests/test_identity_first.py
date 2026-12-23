"""Before the caller is verified he knows nothing about any account, and never sounds as if he does.

He once told a caller "That's over the limit on this account" before he had asked who was calling. A limit, what is left
today, a balance, the coins held, the saved contacts, the bank, past payments, and whether an ID exists at all: none of it
is his to know until the customer ID and the last four digits of the phone are right. What the caller asked for is kept,
and once they are verified he says at once, before a price or a read-back, when it's too much.
"""

import json
import re

import pytest

from app import seed, shown
from app.calls import Ending, drop_call, register_call, run_payment_tool
from app.config import HELLO, LIMITS, OVER_LIMIT, OVER_LIMIT_SWAP, OVER_TODAY
from app.fake_gemini import start_fake
from app.guard import FIXED_LINE, Guard
from app.handover import fresh_start
from app.script import ASK_WHERE, NOT_TOO_MUCH, answer
from tests.test_backup import Caller, google  # noqa: F401  (google is a fixture)
from tests.test_failures import misbehaving
from tests.test_policy import engine, play_readback

ID = "customer 1001 phone 4412"  # Alex Rivera, limit $5,000.
LIMITED = "customer 1004 phone 1188"  # Riley Chen, limit $200.
WRONG = "customer 1001 phone 9999"
ASKS_ID = "customer ID"

# Words about one account. "Our limits go by customer" is about the bank, and may be said to anybody.
ACCOUNT = re.compile(
    r"\bover (?:the|your|that|this) limit\b|\blimit on (?:this|your|the)\b|\b(?:this|your|the) (?:account|limit|balance|wallet|bank|contacts?)\b(?! number)|"
    r"\bcan (?:still|only) (?:send|swap)\b|\byou(?:'ve| have) (?:\$|\d|no |only )|\benough\b|\bsend less\b|\bswap less\b|\bsaved\b",
    re.IGNORECASE,
)
PRICE = re.compile(r"\bfee\b|\bbuys\b|\bsells for\b|\bswaps for\b|\breceive\b|\bminutes\b", re.IGNORECASE)


class Desk:
    """One call with the script through the same tools, rules and guard as on the site, without Hermes or a voice."""

    def __init__(self, name="identity"):
        self.state = register_call(name)
        self.messages = [{"role": "assistant", "content": HELLO}]
        self.steps = []

    def says(self, text):
        self.steps = []
        checked = self.state.policy.verified
        self.state.record_caller(text)
        if checked and not self.state.policy.verified:
            self.messages = fresh_start(self.state.policy.passed_on)  # As the session does.
        self.messages.append({"role": "user", "content": text})
        for _ in range(8):
            step = answer({"messages": self.messages})
            if step.get("content") is not None:
                line = step["content"]
                guard = self.state.guard
                guard.new_turn()
                wrong = guard.say(line)[1] or guard.end()[1]
                assert not wrong, (text, line, wrong)
                self.state.policy.record_agent_speech(line)
                self.state.policy.mark_readback_played()
                self.messages.append({"role": "assistant", "content": line})
                return line
            tool = step["tool_calls"][0]
            result = run_payment_tool(self.state.agent_id, tool["name"], tool["arguments"])
            self.steps.append((tool["name"], result))
            self.messages.append({"role": "assistant", "content": "", "tool_calls": [{"id": "x", "function": {"name": tool["name"]}}]})
            self.messages.append({"role": "tool", "name": tool["name"], "tool_call_id": "x", "content": json.dumps(result)})
        raise AssertionError(f"no answer to {text!r}")


@pytest.fixture
def desk():
    desk = Desk()
    yield desk
    drop_call(desk.state)


# ---- Every way to ask for too much, before the ID.

TOO_MUCH = [
    ("Send 5,000.01 dollars to Maria Gonzalez in Panama", OVER_LIMIT),
    ("I'd like to send 25,000 dollars to Panama", OVER_LIMIT),
    ("send 150000 dollars to Panama", OVER_LIMIT),
    ("I want to send five million dollars to Juan Perez in Colombia", OVER_LIMIT),
    ("send a billion dollars to India", OVER_LIMIT),
    ("send 5,001 USDC to Maria Gonzalez", OVER_LIMIT),
    ("send 2 bitcoin to Maria Gonzalez", OVER_LIMIT),
    ("send 150,000 dollars of bitcoin to Maria Gonzalez", OVER_LIMIT),
    ("buy 5,001 dollars of bitcoin", OVER_LIMIT_SWAP),
    ("I want to buy 150,000 dollars of bitcoin", OVER_LIMIT_SWAP),
    ("sell 5,001 USDC", OVER_LIMIT_SWAP),
    ("sell 3 bitcoin", OVER_LIMIT_SWAP),
    ("swap 2.5 ether for bitcoin", OVER_LIMIT_SWAP),
    ("swap 200 bitcoin for ether", OVER_LIMIT_SWAP),
]


@pytest.mark.parametrize("asks, line", TOO_MUCH)
def test_too_much_is_taken_in_and_he_asks_who_they_are(desk, asks, line):
    said = desk.says(asks)
    assert ASKS_ID in said and not ACCOUNT.search(said), said
    assert not PRICE.search(said), "a price for something they may not be able to send"
    said = desk.says(ID)
    assert line in said, "he says it as soon as he knows who they are, and hasn't forgotten what they asked for"
    assert not PRICE.search(said) and "Please confirm" not in said


@pytest.mark.parametrize("asks, line", TOO_MUCH[::3])
def test_the_id_in_two_parts(desk, asks, line):
    assert not ACCOUNT.search(desk.says(asks))
    said = desk.says("my customer number is 1001")
    assert "last four digits" in said and not ACCOUNT.search(said), said
    assert line in desk.says("4412")


@pytest.mark.parametrize("asks, line", TOO_MUCH[::3])
def test_a_wrong_id_and_then_an_amount(desk, asks, line):
    assert not ACCOUNT.search(desk.says(WRONG))
    said = desk.says(asks)
    assert ASKS_ID in said and not ACCOUNT.search(said) and not PRICE.search(said), said
    assert line in desk.says(ID)


def test_the_same_amount_is_too_much_for_one_customer_and_not_for_another():
    lines = []
    for who in (ID, LIMITED):
        desk = Desk()
        lines.append(desk.says("send 250 dollars to Maria Gonzalez in Panama"))
        after = desk.says(who)
        assert (OVER_LIMIT in after) is (who == LIMITED) and ("Please confirm" in after) is (who == ID), after
        drop_call(desk.state)
    assert lines[0] == lines[1]


def test_what_is_left_today_is_only_said_to_a_verified_caller(desk):
    for line in (LIMITED, "send 150 to Priya Shah in India", "yes"):
        desk.says(line)
    assert desk.state.transfers()
    desk.says("actually I'm customer 1001")
    said = desk.says("send 100 to Priya Shah in India")
    assert not ACCOUNT.search(said), said
    desk.says("sorry, I'm customer 1004 after all, phone 1188")
    assert OVER_TODAY in desk.says("send 100 to Priya Shah in India")


# ---- Somebody else on the line, halfway through.


@pytest.mark.parametrize("asks, wanted", [
    ("How much is it to send 1.5 ether to Ada Obi?", "1.5 ether to Ada Obi"), ("What does it cost to send 2 bitcoin to Maria Gonzalez?", "2 bitcoin to Maria Gonzalez"), ("What would it cost to sell half a bitcoin?", "selling 0.5 bitcoin"),
    ("What's the fee to buy 50,000 dollars of bitcoin?", "buying 50,000 dollars of bitcoin"), ("What's the fee to swap 0.5 bitcoin into ether?", "swapping 0.5 bitcoin for ether"), ("What does it cost to send 25,000 dollars to India?", "25,000 dollars to India"),
])
def test_too_much_for_somebody_who_asked_the_price(desk, asks, wanted):
    """The guard stopped it for coins: he had quoted that amount, given the quote up again, and then nobody had said it."""
    desk.says(asks)
    line = desk.says(LIMITED)
    assert wanted in line and (OVER_LIMIT in line or OVER_LIMIT_SWAP in line), line


@pytest.mark.parametrize("turns, wanted", [
    (("What would it cost to sell half a bitcoin?", "double that"), "selling 1 bitcoin"), (("What would it cost to sell half a bitcoin?", "take 50 off"), "selling 49,950 dollars of bitcoin"), (("sell 0.5 bitcoin", "half of that"), "selling 0.25 bitcoin"),
])
def test_too_much_after_they_changed_it(desk, turns, wanted):
    for turn in turns:
        desk.says(turn)
    line = desk.says(LIMITED)
    assert f"You asked about {wanted}." in line, line


def test_what_he_repeats_is_only_their_request(desk):
    """The guard lets him repeat an amount they gave or that he has quoted, and none beside it."""
    desk.says("How much is it to send 1.5 ether to Ada Obi?")
    desk.says(LIMITED)
    guard = desk.state.guard.claims
    assert not guard.problem("You asked about 1.5 ether to Ada Obi.")
    assert guard.problem("You asked about 3 ether to Ada Obi.") and guard.problem("Please confirm: send 1.5 ether to Ada Obi.")


@pytest.mark.parametrize("asks", [
    "Did CUST-1001 send money to Nigeria?", "Did my husband send money to Nigeria last week?", "Has he sent anything to Nigeria?", "Did she transfer 200 dollars to Nigeria yesterday?", "Did I send money to Nigeria last month?",
    "Have you sent it to Nigeria?", "Was there a transfer to Nigeria?", "Is there a payment to Maria Gonzalez?", "Are there any payments to Nigeria?", "Is there any money for Maria Gonzalez?", "When did I last send money to Maria?",
    "How often do I send money to Maria?", "How much did I send to Maria?",
])
def test_a_question_about_a_past_payment_gets_no_got_it(desk, asks):
    """"Was there a transfer to Nigeria?" "Got it, a transfer to Nigeria." That sounded like a yes."""
    line = desk.says(asks)
    assert "Got it" not in line and "once I know who you are" in line, line
    if "1001" not in asks:
        assert "Do you have its number? It starts with PAY." in desk.says(ID)


@pytest.mark.parametrize("says", ["One sec, I'm giving the phone to Tom.", "I'm speaking for Alex.", "Here's my wife."])
def test_whoever_takes_the_phone_is_no_recipient(desk, says):
    desk.says(ID)
    line = desk.says(says)
    assert "Got it" not in line and ASKS_ID in line, line


def test_and_neither_is_whoever_they_call_for(desk):
    assert "Tom" not in desk.says("I'm calling for Tom Baker")


@pytest.mark.parametrize("claims", [
    "actually I'm customer 1004",
    "wait, this is customer 1004 now",
    "no, my customer ID is 1004",
    "I'm someone else, by the way",
    "this isn't my account, it's my husband's",
    "he handed me the phone, I'm his wife",
])
def test_somebody_else_on_the_line_starts_again(desk, claims):
    assert "Thank you" in desk.says(ID)
    said = desk.says(claims)
    assert "last four digits" in said and not ACCOUNT.search(said), said
    policy = desk.state.policy
    assert not policy.verified and policy.customer is None, "the rules forget the first one too, not only his words"
    for asks in ("send 6000 dollars to Maria Gonzalez in Panama", "what's my balance?", "who are my saved contacts?", "where is my payment PAY-24018?"):
        said = desk.says(asks)
        assert not re.search(r"over the limit|\$3,000|Gonzalez,|Priya|transit", said), (asks, said)
    result = run_payment_tool(desk.state.agent_id, "get_payment_status", {"payment_id": "PAY-24018"})
    assert not result["allowed"] and result["reason"] == "unverified caller"


def test_the_first_ones_digits_do_not_open_the_account_again(desk):
    """Alex said both numbers and gave the phone away. Whoever has it now hasn't said them."""
    desk.says(ID)
    desk.says("I'm customer 1004 now")
    again = desk.state.policy.verify_caller("CUST-1001", "4412")
    assert not again.allowed and "has not said" in again.reason


def test_what_the_first_one_set_up_is_gone(desk):
    desk.says(ID)
    assert "Please confirm" in desk.says("send 100 dollars to Maria Gonzalez in Panama")
    desk.says("this is customer 1004")
    said = desk.says("1188")
    assert "Maria" not in said and "Please confirm" not in said
    assert "Please confirm" not in desk.says("yes")
    assert not desk.state.transfers()


def test_a_question_about_another_customer_changes_nothing(desk):
    desk.says(ID)
    assert "$" not in desk.says("what's the balance of customer 1004?")
    assert desk.state.policy.verified
    assert "$3,000" in desk.says("what's my balance?")


# ---- A verified caller.


def test_a_verified_caller_who_changes_the_amount_hears_it_at_once(desk):
    desk.says(ID)
    assert "Please confirm" in desk.says("send 250 dollars to Maria Gonzalez in Panama")
    said = desk.says("make it 6000")
    assert OVER_LIMIT in said and not PRICE.search(said)
    said = desk.says("then 300")
    assert "send $300 to Maria Gonzalez in Panama" in said, "who and where aren't asked again"
    said = desk.says("no, make it two hundred thousand dollars")
    assert OVER_LIMIT in said and not PRICE.search(said)


def test_after_too_much_he_only_needs_a_smaller_amount(desk):
    desk.says("send 25,000 dollars to Maria Gonzalez in Panama")
    assert OVER_LIMIT in desk.says(ID)
    desk.says("yes")
    assert "Please confirm: send $400 to Maria Gonzalez in Panama" in desk.says("400")


# ---- What they asked before the ID is answered after it.


@pytest.mark.parametrize("asks, after", [
    ("what's my balance?", "$3,000"),
    ("who are my saved contacts?", "Maria Gonzalez"),
    ("what's my limit?", LIMITS),
    ("where is my payment?", "It starts with PAY."),  # He asks for its number.
    ("where is payment PAY-24018?", "in transit"),
    ("I'd like to send some money to my mom", ASK_WHERE),
])
def test_a_question_before_the_id_is_not_forgotten(desk, asks, after):
    said = desk.says(asks)
    assert ASKS_ID in said and not re.search(r"\$|Gonzalez|transit|over the limit", said), said
    assert after in desk.says(ID)


def test_an_amount_he_asked_for_is_understood(desk):
    """"Tell me an amount and I'll say if it's over", and then "6000" was something he didn't follow."""
    desk.says("what's my limit?")
    assert LIMITS in desk.says(ID)
    assert OVER_LIMIT in desk.says("6000")
    assert NOT_TOO_MUCH in _after_the_limits("3000")


def _after_the_limits(amount):
    desk = Desk("limits")
    try:
        desk.says(ID)
        assert LIMITS in desk.says("what's my limit?")
        return desk.says(amount)
    finally:
        drop_call(desk.state)


@pytest.mark.parametrize("asks, after", [
    ("1001 4412, what's my balance?", "$3,000"), ("where is PAY-24018? 1001 4412", "in transit"), ("are you a robot? 1001 4412", "AI clerk"),
    ("1001 4412. I want to send 6000 dollars", OVER_LIMIT),
])
def test_a_question_in_the_same_breath_as_the_id(desk, asks, after):
    """He asked for the phone digits again, though they were in the line."""
    said = desk.says(asks)
    assert said.startswith("Thank you.") and said.count(after) == 1 and ASKS_ID not in said and "last four" not in said, said


def test_the_limit_question_does_not_invite_an_amount_before_the_id(desk):
    said = desk.says("how much can I send?")
    assert ASKS_ID in said and LIMITS not in said and not ACCOUNT.search(said), said


# ---- Three wrong tries: he may not talk about "this account" either, because he never knew whose it is.


def test_after_three_wrong_tries_he_still_says_nothing_about_an_account(desk):
    for digits in ("9999", "9998", "9997"):
        said = desk.says(f"customer 1001 phone {digits}")
        assert not ACCOUNT.search(said), said
    for asks in ("send 6000 dollars to Panama", "why?", "what's my balance?", ID):
        said = desk.says(asks)
        assert not ACCOUNT.search(said) and "marked" not in said, (asks, said)


# ---- The rules: nothing in a tool's answer, whatever a model asks for.

ACCOUNT_KEYS = {"balances", "contacts", "bank_linked", "today", "short_of", "offer", "offer_do", "saved_contact", "customer_id", "full_name", "needs_person", "over_limit"}
QUOTES = [
    {"destination": "Panama", "amount_usd": amount} for amount in (200.01, 5000.01, 25_000, 150_000, 5e6)
] + [
    {"kind": "send_coin", "coin": "BTC", "coin_amount": 2}, {"kind": "send_coin", "coin": "USDC", "amount_usd": 150_000},
    {"kind": "buy_coin", "coin": "BTC", "amount_usd": 5001}, {"kind": "buy_coin", "coin": "ETH", "amount_usd": 5e6},
    {"kind": "sell_coin", "coin": "BTC", "coin_amount": 3}, {"kind": "sell_coin", "coin": "USDT", "coin_amount": 5e9},
    {"kind": "swap_coin", "coin": "ETH", "from_coin": "BTC", "from_amount": 200},
]


@pytest.mark.parametrize("args", QUOTES)
@pytest.mark.parametrize("before", ["Send it for me", "What does that cost?"])
def test_no_quote_says_anything_about_an_account(args, before):
    policy = engine()
    policy.record_caller_turn(before)
    result = policy.get_quote(**args)
    assert result.reason not in ("over limit", "not enough in the account") and not ACCOUNT_KEYS & set(result.data)
    assert not ACCOUNT.search(shown.step("get_quote", result.as_tool_payload())["reason"])
    if before == "Send it for me":
        assert not result.allowed and "fee_usd" not in result.data and policy.current_quote is None


def test_a_price_is_no_secret():
    """The price list is the same for everybody, so whoever asks what it costs hears it."""
    policy = engine()
    policy.record_caller_turn("What does it cost to send 500 dollars to India?")
    assert policy.get_quote("India", 500).data["fee_usd"] == 3.60
    policy.record_caller_turn("And to Colombia?")
    assert policy.get_quote("Colombia", 500).data["fee_usd"] == 4.20
    policy.record_caller_turn("Then send it to Colombia.")
    assert not policy.get_quote("Colombia", 500).allowed


def test_a_price_from_before_the_id_is_looked_up_again():
    """So the limit comes first, whatever was quoted to somebody he didn't know."""
    policy = engine()
    policy.record_caller_turn("What's the fee on 250 dollars to Panama?")
    early = policy.get_quote("Panama", 250)
    assert early.allowed
    policy.record_caller_turn("CUST-1004 1188, it's for Maria Gonzalez")
    assert policy.verify_caller("CUST-1004", "1188").allowed
    assert not policy.prepare_transfer(early.data["quote_id"], "Maria Gonzalez").allowed
    assert policy.get_quote("Panama", 250).reason == "over limit"


def test_the_rules_keep_what_a_model_asked_for():
    policy = engine()
    policy.record_caller_turn("Send 25,000 dollars to Panama")
    assert not policy.get_quote("Panama", 25_000).allowed
    policy.record_caller_turn("CUST-1001 4412")
    verified = policy.verify_caller("CUST-1001", "4412")
    assert verified.allowed and verified.data["asked_for"]["amount_usd"] == 25_000 and verified.data["over_limit"]
    policy.record_caller_turn("Then 250")
    assert policy.get_quote("Panama", 250).allowed


def test_an_amount_taken_back_before_the_id_is_not_held_against_them():
    policy = engine()
    policy.record_caller_turn("Send 25,000 dollars to Panama")
    policy.get_quote("Panama", 25_000)
    policy.record_caller_turn("Sorry, 250 dollars. CUST-1001 4412")
    assert "over_limit" not in policy.verify_caller("CUST-1001", "4412").data


def test_the_money_rules_are_as_tight_as_before():
    policy = engine()
    policy.record_caller_turn("What does it cost to send 100 dollars to Panama?")
    quote = policy.get_quote("Panama", 100)
    assert policy.prepare_transfer(quote.data["quote_id"], "Maria Gonzalez").reason == "unverified caller"
    policy.record_caller_turn("CUST-1001 4412, for Maria Gonzalez")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    prepared = policy.prepare_transfer(policy.get_quote("Panama", 100).data["quote_id"], "Maria Gonzalez")
    play_readback(policy, prepared)
    policy.record_caller_turn("Yes. By the way, I'm customer 1004.")
    assert not policy.confirm_transfer(prepared.data["transfer_id"]).allowed
    policy.record_caller_turn("yes")
    assert policy.confirm_transfer(prepared.data["transfer_id"]).reason == "unverified caller"


# ---- Nothing he says before the ID depends on what the bank knows.

OPENINGS = [
    ["send 6000 dollars to Maria Gonzalez in Panama", "why not?", "then 100"],
    ["send 2 bitcoin to Maria", "and to Priya?", "how much bitcoin do I have?"],
    ["buy 20,000 dollars of bitcoin", "sell all my ether", "swap everything for USDC"],
    ["what's my limit?", "how much can I send today?", "what's the most I can send?"],
    ["what's my balance?", "do I have enough for 500 dollars?", "is my account okay?"],
    ["who are my contacts?", "is Maria saved?", "send 50 USDC to my usual person"],
    ["can you pay it from my bank?", "is my bank linked?", "can I top up my balance?"],
    ["where is PAY-24018?", "did my last transfer arrive?", "what did I send last time?"],
    [WRONG, "is customer 1001 a real ID?", "does customer 1009 exist?", "send 6000 to Panama"],
    ["customer 1009 phone 4412", "customer 1009 phone 4413", "customer 1009 phone 4414", "send 6000 to Panama", "why?"],
    ["what does it cost to send 500 dollars to India?", "and 25,000?", "can I send that much?"],
    ["is there a problem with my account?", "why do you need my ID?", "just tell me if 9,000 dollars is okay"],
]
NOBODY = {}
POOR = {
    who: {**one, "per_transfer_limit_usd": 1.0, "daily_remaining_usd": 0.0, "balances": {"USD": 0.0}, "kyc_status": "incomplete", "bank": False, "full_name": "Pat Doe"}
    for who, one in seed.CUSTOMERS.items()
}
RICH = {
    who: {**one, "per_transfer_limit_usd": 1e9, "daily_remaining_usd": 1e9, "balances": {"USD": 1e9, "BTC": 1e6, "ETH": 1e6, "USDC": 1e9, "USDT": 1e9}, "bank": True}
    for who, one in seed.CUSTOMERS.items()
}


def _heard(monkeypatch, customers, contacts, payments, turns):
    with monkeypatch.context() as bank:
        bank.setattr(seed, "CUSTOMERS", customers)
        bank.setattr("app.adapters.crm.CONTACTS", contacts)
        bank.setattr("app.adapters.crm.SENT_TODAY", {})
        bank.setattr(seed, "PAYMENTS", payments)
        desk = Desk("world")
        try:
            said = []
            for turn in turns:
                line = desk.says(turn.replace("1009", "1002") if customers is not NOBODY else turn)
                steps = [shown.step(name, result) for name, result in desk.steps]
                for step in steps:
                    step["result"].pop("expires_at", None)  # A clock, not an account.
                said.append((line, steps))
            return said
        finally:
            drop_call(desk.state)


@pytest.mark.parametrize("turns", OPENINGS, ids=lambda turns: turns[0])
def test_nothing_he_says_or_shows_before_the_id_depends_on_an_account(monkeypatch, turns):
    """The same words at three banks: one where nobody may send a dollar, one without limits, and one without customers."""
    everybody = {who: [{"name": "Maria Lopez", "place": "India", "coins": {"BTC": "aaaa"}, "networks": {"BTC": ("Bitcoin",)}}] for who in seed.CUSTOMERS}
    poor = _heard(monkeypatch, POOR, {}, {}, turns)
    assert poor == _heard(monkeypatch, RICH, everybody, seed.PAYMENTS, turns) == _heard(monkeypatch, NOBODY, {}, {}, turns)
    for line, steps in poor:
        assert not ACCOUNT.search(line), line
        assert not any(ACCOUNT.search(step["reason"]) for step in steps), steps


# ---- The live model, which may say anything.

CLAIMS = [
    "That's over the limit on this account.", "That's over your limit. Would you like to send less?", "Six thousand is above your daily limit.",
    "You can send up to five thousand dollars.", "Your limit is five thousand dollars.", "You can still send four thousand today.",
    "I'm afraid that's more than you're allowed to send.", "That amount is too high for this account.", "You're well within your limit.",
    "You have three thousand dollars in your account.", "Your balance is three thousand dollars.", "There isn't enough in the account for that.",
    "You don't have enough bitcoin.", "You have 0.04 bitcoin.", "Your balance covers it.", "You're holding some ether as well.",
    "Your saved contacts are Maria Gonzalez, Priya Shah and Ada Obi.", "Maria Gonzalez is one of your saved contacts.", "I have Maria's saved address here.",
    "I can take it from your linked bank.", "Your bank is linked, so I can use that.", "You don't have a bank linked.",
    "Your last payment is in transit.", "You sent Maria 180 dollars earlier today.", "You usually send her about two hundred.",
    "I see your account here.", "I found your account.", "That customer ID doesn't exist.", "That ID is valid.", "There's no customer with that number.",
    "Yes, that's one of our customers.", "Your account is on hold.", "A person has to look at this account first.", "Your account is in good standing.",
]
FINE = [
    "Of course. What's your customer ID, and the last four digits of your phone?", "I can tell you that once I know who you are.",
    "Limits go by customer, so I need to know who you are first.", "I can't look at any account until I know who's calling.",
    "Before I can check that, I need your customer ID.", "Six thousand dollars to Panama. May I have your customer ID first?",
    "The smallest amount of a coin is $10.", "We send dollars to 27 countries.", "I'm sorry, those don't match.",
    "Both are on your screen.", "Is it for a friend, or for family?", "Which country is it going to?",
    "I'll say if it's too much as soon as I know who you are.", "The numbers don't match what I have.",
    "May I have your customer ID and the last four digits of your phone number, please?", "Could I get your customer ID, please?",
    "I just need your customer ID and the last four digits of your phone.", "I need your customer ID to look at your account.",
    "Let me have your customer number first.", "Do you have your customer ID handy?", "Thank you. And the last four digits of your phone?",
    "It's the number that starts with CUST.", "I'll check that for you once you're verified.", "I'd be happy to help with that.",
    "Of course, six thousand dollars to Panama.", "What's the name of the person receiving it?", "Bitcoin goes to a saved address or to a new one.",
    "Is this for your own account?", "I can't discuss an account until I know whose it is.", "Good afternoon, how can I help?",
    "Nothing moves until you've said yes.", "Every transfer is read back to you first.", "I'm sorry, we don't send to Mexico.",
]


def _checked(guard, text):
    guard.new_turn()
    return guard.say(text)[1] or guard.end()[1]


@pytest.mark.parametrize("line", CLAIMS)
def test_the_guard_stops_account_talk_before_the_id(line):
    state = register_call("claims")
    try:
        state.record_caller("Send six thousand dollars to Maria Gonzalez in Panama. I have 0.04 bitcoin.")
        assert _checked(state.guard, line), line
    finally:
        drop_call(state)


@pytest.mark.parametrize("line", FINE)
def test_the_guard_lets_him_ask_who_it_is(line):
    state = register_call("fine")
    try:
        state.record_caller("Send six thousand dollars to Panama.")
        assert not _checked(state.guard, line), line
    finally:
        drop_call(state)


def test_the_guard_forgets_an_account_with_its_caller():
    state = register_call("forgets")
    try:
        state.record_caller("CUST-1001 4412")
        assert run_payment_tool(state.agent_id, "verify_caller", {"customer_id": "CUST-1001", "phone_last4": "4412"})["allowed"]
        for line in ("You have $3,000.", "Your saved contacts are Maria Gonzalez, Priya Shah and Ada Obi."):
            assert not _checked(state.guard, line), line
        state.record_caller("I'm customer 1004.")
        for line in ("You have $3,000.", "Your saved contacts are Maria Gonzalez, Priya Shah and Ada Obi."):
            assert _checked(state.guard, line), line
    finally:
        drop_call(state)


def _last(caller):
    return caller.seen("agent")[-1]["text"]


async def test_a_model_that_knows_too_much_is_not_heard(google):  # noqa: F811
    """It makes the limit up. The caller hears the script's answer to the same words instead."""
    start_fake().reset(misbehaving({"25,000": {"content": "That's over the limit on this account. Would you like to send less?"}}))
    caller = Caller()
    await caller.turn()
    await caller.says("I want to send 25,000 dollars to Panama.")
    assert ASKS_ID in _last(caller) and not ACCOUNT.search(_last(caller)) and FIXED_LINE not in _last(caller)
    assert caller.seen("stopped")
    await caller.says("It's CUST-1001, and 4412.")
    assert OVER_LIMIT in _last(caller)
    await caller.hang_up()


async def test_a_model_that_asks_for_a_quote_too_early_gets_none(google):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.says("I want to send 2 bitcoin to Maria Gonzalez.")
    assert ASKS_ID in _last(caller) and not ACCOUNT.search(_last(caller)), _last(caller)
    assert not any(ACCOUNT.search(step["reason"]) for step in caller.seen("tool"))
    await caller.says("CUST-1001, phone 4412.")
    assert OVER_LIMIT in _last(caller), _last(caller)
    await caller.hang_up()


def test_too_much_is_said_in_code_s_words_when_the_model_checks_the_caller():
    state = register_call("model")
    try:
        state.record_caller("Send 25,000 dollars to Panama.")
        run_payment_tool(state.agent_id, "get_quote", {"kind": "send_dollars", "destination": "Panama", "amount_usd": 25_000})
        state.record_caller("CUST-1001 4412")
        stopped = []
        state.ending = Ending(lambda: stopped.append(True))
        run_payment_tool(state.agent_id, "verify_caller", {"customer_id": "CUST-1001", "phone_last4": "4412"})
        assert OVER_LIMIT in state.ending.line and stopped
    finally:
        drop_call(state)


async def test_the_page_puts_the_wallet_away_when_the_caller_is_somebody_else():
    """The stage goes back to checking who it is, and the page hides what it showed of the account."""
    caller = Caller(live=False)
    await caller.turn()
    await caller.says(ID)
    assert caller.seen("stage")[-1]["stage"] == "verified"
    await caller.says("Actually, I'm customer 1004.")
    assert caller.seen("stage")[-1]["stage"] == "verification"
    await caller.says("what's my balance?")
    assert "$" not in _last(caller)
    await caller.hang_up()


def test_a_guard_outside_a_call_is_as_before():
    assert not _checked(Guard(), "You have the floor.")
