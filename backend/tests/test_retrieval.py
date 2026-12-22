"""Callers ask for background in many ways. No external model or lookup."""
import pytest

from app import countries, explainers
from app.script import Desk
from tests.test_networks import _scripted


@pytest.mark.parametrize("question,key", [
    ("How do banks build a spread into the exchange rate?", "hidden_rate"),
    ("What does an FX markup mean?", "hidden_rate"),
    ("How does the mid-market rate compare?", "hidden_rate"),
    ("Why do several banks take a cut of a wire?", "faster"),
    ("What do correspondent banks do?", "faster"),
    ("How is bitcoin cheaper than a bank wire?", "faster"),
    ("How do multiple signatures protect a wallet?", "keys"),
    ("What is a 2-of-3 wallet?", "keys"),
    ("Do I need two of three keys?", "keys"),
    ("Why would anyone use USDT?", "stablecoin"),
    ("How is USDC pegged to the dollar?", "stablecoin"),
    ("Do all blockchains have the same fees and speed?", "networks"),
    ("What is the difference between Base and Solana?", "networks"),
    ("What if my stablecoins go on the wrong network?", "wrong_network"),
    ("Can a bitcoin transfer be reversed?", "no_undo"),
    ("What does The Sovereign Chain cover?", "sovereign_chain"),
    ("Is it legal to send USDC to Brazil?", "Brazil"),
    ("Can my family in the UK cash out bitcoin?", "United Kingdom"),
    ("What rules apply to stablecoins in Japan?", "Japan"),
])
def test_ranked_passage(question, key):
    passage = explainers.find(question)
    assert passage in explainers.PASSAGES
    assert (passage.place or passage.key) == key
    background = explainers.background(question)
    assert passage.line in background and passage.source_url in background
    assert "The Sovereign Chain" in background


@pytest.mark.parametrize("question", [
    "What will the weather be in France?", "What is the capital of Georgia?",
    "Can I get a better exchange rate?", "What is the fee?", "Is my payment final?",
    "Which bank is my account with?", "What is the price of USDC?",
    "Can I send a bank wire to Brazil?", "How do I cancel my transfer?",
    "Can you send fifty USDC to Ada in Nigeria?", "Send 100 dollars to Georgia in Israel",
    "Can I send some stablecoins to Maria?", "How do I change my address?",
    "Does the wireless network work?", "Should I buy stablecoins?", "",
])
def test_no_background(question):
    assert explainers.find(question) is None
    assert explainers.background(question) == ""


def test_missing_notes_cannot_match_another_country_or_generic_topic():
    question = "What are the rules on stablecoins in Israel?"
    assert explainers.find(question).line == countries.NO_NOTES
    assert explainers.background("What is a stablecoin?").count(countries.NO_NOTES) == 0


def test_custody_numbers_are_not_a_new_payment_amount():
    question = "What is a 2-of-3 wallet?"
    desk = Desk(country="Brazil", amount=100)
    desk.hear(question)
    assert (desk.country, desk.amount) == ("Brazil", 100)
    assert _scripted([question]) == ([explainers.find(question).line], [])
