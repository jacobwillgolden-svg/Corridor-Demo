"""Questions that only an account can answer, in the words people use. Before the ID he promises, and gives nothing away. After it he answers."""

import re

import pytest

from app.script import BANK_LINKED
from tests.test_corrections import _call

ID = "CUST-1001, 4412"
BALANCE, COINS, CONTACTS, BANK, PAYMENT = r"You have \$3,000", r"0\.04 bitcoin", "Maria Gonzalez", re.escape(BANK_LINKED), r"PAY-24018|\$180"
AN_ACCOUNT_FACT = re.compile(r"\$3,000|0\.04|Maria|Priya|linked|by ACH|\$180|in transit|delivered")

ASKS = [
    *((line, BALANCE) for line in (
        "what's my balance?", "balance", "how much do I have?", "what's in my account?", "how much is left in there?", "how much cash do I have?", "account balance", "how much money is there?", "tell me what I've got", "am I broke?",
    )),
    *((line, COINS) for line in ("how much bitcoin do I have?", "do I have any bitcoin?", "what coins do I have?", "how much is my bitcoin worth?", "what's my bitcoin worth?", "what are my coins worth?")),
    *((line, CONTACTS) for line in (
        "who are my contacts?", "list my contacts", "who's saved?", "who's in my address book?", "who can I send to?", "do I have any contacts?", "who have I saved?", "whom do I have saved?", "who do I usually send money to?",
    )),
    *((line, BANK) for line in (
        "which bank is linked?", "is my bank connected?", "do I have a bank linked?", "what's my bank?", "which bank do you have for me?", "which bank is it?", "can I pay from my bank?", "can I use my bank account?", "can you take it from my bank?",
    )),
    *((line, PAYMENT) for line in (
        "PAY-24018", "payment 24018", "where is PAY-24018?", "pay two four oh one eight", "my payment number is 24018", "payment number: 24018", "the payment reference is 24018", "my reference number is 24018", "tracking number 24018",
    )),
]


@pytest.mark.parametrize("asks, answer", ASKS)
def test_he_answers_a_caller_he_knows(asks, answer):
    assert re.search(answer, _call(asks)[0][-1])


@pytest.mark.parametrize("asks, answer", ASKS)
def test_and_keeps_the_question_over_the_id(asks, answer):
    said = _call(asks, ID, known=False)[0]
    assert not AN_ACCOUNT_FACT.search(said[0]) and said[0].endswith("Both are on your screen."), said
    assert said[1].startswith("Thank you.") and re.search(answer, said[1]), said


def test_what_their_coins_are_worth():
    said = _call("how much is my bitcoin worth?")[0][-1]
    assert said.startswith("You have 0.04 bitcoin. Bitcoin is about $")


@pytest.mark.parametrize("line", ["The payment is 15000 dollars", "send 24018 dollars to India", "how much is a bitcoin worth?", "do I have any questions to answer?"])
def test_and_what_is_none_of_that(line):
    said = _call(line)[0][-1]
    assert "PAY-" not in said and not said.startswith("You have ")


def test_the_bank_at_the_read_back_is_a_choice():
    said, sent = _call("Send 50 dollars to Priya Shah in India", "can I pay it from my bank?")
    assert "It comes from your bank by ACH" in said[-1] and not sent
