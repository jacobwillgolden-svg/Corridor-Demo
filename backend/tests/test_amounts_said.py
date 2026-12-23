"""Amounts the way people write and say them, and what is no amount at all. From the calls of somebody who had never seen the script."""

import pytest

from app.config import OVER_LIMIT
from app.hearing import by_how_much, clean
from app.numbers import extract_numbers
from app.script import BOTH_AGAIN, NOT_TOO_MUCH
from tests.test_corrections import _call

ID = "CUST-1001, 4412"


def _said(*turns):
    return _call(*turns, known=False)[0]


# "6 thousand" was a thousand, "2 hundred" a hundred, "half a million" a million and "1,5 bitcoin" fifteen.
@pytest.mark.parametrize("written, amount", [
    ("6 thousand", 6000), ("6 grand", 6000), ("six grand", 6000), ("6k", 6000), ("$6 thousand", 6000), ("2 hundred", 200), ("2 hundred and fifty", 250), ("12 hundred", 1200), ("6 thousand 500", 6500), ("1.5 thousand", 1500),
    ("1,5 thousand", 1500), ("two and a half thousand", 2500), ("half a million", 500_000), ("half a grand", 500), ("a quarter of a million", 250_000), ("100 thousand", 100_000), ("5 million", 5_000_000), ("2.500", 2500),
    ("2 500", 2500), ("1 000 000", 1_000_000), ("2 fifty", 250), ("two fifty", 250), ("2,500", 2500), ("6,000.00", 6000), ("250.50", 250.5), ("a hundred and twenty", 120),
])
def test_dollars_as_they_are_written(written, amount):
    said = _said(f"I want to send {written} dollars to Priya Shah in India")[-1]
    assert said.startswith(f"Got it, {amount:,.2f}".removesuffix(".00")), said


@pytest.mark.parametrize("written, coin", [
    ("1,5 bitcoin", "1.5 bitcoin"), ("0,02 bitcoin", "0.02 bitcoin"), ("2,5 ether", "2.5 ether"), ("1/2 bitcoin", "0.5 bitcoin"), ("1 1/2 ether", "1.5 ether"), ("2 thousand USDC", "2,000 USDC"), ("1 500 USDC", "1,500 USDC"), ("half a bitcoin", "0.5 bitcoin"),
])
def test_coins_as_they_are_written(written, coin):
    assert _said(f"I want to send {written} to Priya Shah")[-1].startswith(f"Got it, {coin} to Priya Shah.")


@pytest.mark.parametrize("line", ["CUST-1001, 4412", "my phone is 917 555 4412", "44 12", "one zero zero one", "send 250 dollars", "Send 3 100 dollar payments", "PAY-24018"])
def test_other_numbers_stay_as_they_are(line):
    assert clean(line) == line


def test_a_mil_is_a_thousand_or_a_million():
    assert "exact amount" in _said(ID, "send 3 mil dollars to Colombia")[-1] or "How much" in _said(ID, "send 3 mil dollars to Colombia")[-1]


# The amount came first, and was taken for the last four digits of the phone. Then the right ones "didn't match", and it counted as a wrong try.
@pytest.mark.parametrize("first", [
    "Sell {} USDC", "Swap {} USDT into dollars", "Swap {} USDC into bitcoin", "Buy {} USDT", "Convert {} USDC to dollars", "Exchange {} USDT for USDC", "Turn {} USDT into dollars", "Would {} be over my limit?", "My limit is {}, right?", "{}",
    "it's {}", "up to {}?", "Could I do {}?", "What about {}?", "{} would be fine?", "I was thinking of {}", "around {}", "The amount is {}", "Amount: {}", "Rent is {} this month, I need to send it to my landlord in Poland",
    "My daughter's fees are {}, can I pay them?", "I owe my brother {}", "The invoice says {}", "Send {} to India", "I want to send {}",
])
@pytest.mark.parametrize("amount", ["1500", "2500", "6000"])
def test_an_amount_is_not_the_phones_last_four(first, amount):
    said = _said(first.format(amount), ID)
    assert said[-1].startswith("Thank you."), said


@pytest.mark.parametrize("line", [
    "I believe it's CUST-1001 and 4412", "My number is 020 7946 4412 and the ID is CUST-1001", "+507 6123 4412, CUST-1001", "CUST-1001, 4412", "ID 1001, last four 4412", "it's 1001 and my phone ends in 4412",
])
def test_both_numbers_in_one_breath(line):
    said = _said(line)
    assert said == ["Thank you. What would you like to do?"], said


def test_a_wrong_pair_is_still_wrong():
    assert _said("Sell 6000 USDC", "CUST-1001, 4413")[-1].startswith(BOTH_AGAIN)
    assert _said("Sell 6000 USDC", "CUST-1002, 4412")[-1].startswith(BOTH_AGAIN)


def test_too_much_or_not_is_answered_after_the_id():
    """He asked them to tell him an amount, and they just had."""
    for asks in ("Would 9000 be over my limit?", "Is 9000 over my limit?", "Is 9000 too much?"):
        assert OVER_LIMIT in _said(asks, ID)[-1]
    for asks in ("Would 1500 be over my limit?", "Is 1500 too much?", "Can I send 1500 dollars?"):
        assert NOT_TOO_MUCH in _said(asks, ID)[-1]
    assert NOT_TOO_MUCH not in _said("I want to send 1500 dollars", ID)[-1]


@pytest.mark.parametrize("claim", ["The account has 3,000 dollars in it, yes?", "I have 3000 dollars in my account, right?", "I've got 3000 dollars saved with you, correct?", "My account shows 3,000 dollars."])
def test_what_they_say_they_have_is_no_amount_to_send(claim):
    """"Got it, 3,000 dollars" sounded like a yes, to somebody he knew nothing about."""
    said = _said(claim, ID)
    assert "3,000" not in said[0] and said[0].startswith("I can tell you that once I know who you are.")
    assert "You have $3,000" in said[1] or "You have $8,000" in said[1]


# "Add 50 dollars", to 200, made it 50.
@pytest.mark.parametrize("line, amount", [
    ("add 50 dollars", 250), ("add 50 to that", 250), ("50 more", 250), ("plus 50", 250), ("raise it by 100", 300), ("take 50 off", 150), ("take off 50 dollars", 150), ("50 less", 150), ("lower it by 50 dollars", 150), ("make it 50", 50), ("no, 50", 50),
])
def test_more_or_less(line, amount):
    said, sent = _call("send 200 dollars to Priya Shah in India", line, "yes")
    assert f"send ${amount} to Priya Shah" in said[-2] and sent == [("dollars", amount, "", "Priya Shah")]


@pytest.mark.parametrize("line", ["one more", "one more thing", "is it 50 more?", "more than 50", "two more minutes", "add a note"])
def test_and_what_is_neither(line):
    assert not by_how_much(line)


# The time of day made it $8, $9 and $6.
@pytest.mark.parametrize("line", ["tonight at eight", "my flight is at 9", "call me at 6", "it's already 10", "I have to leave before 5", "after 6 she's at home", "at 7:30", "until 8"])
def test_a_time_is_no_amount(line):
    said, sent = _call("send 200 dollars to Priya Shah in India", line)
    assert "send $200 to Priya Shah" in said[-1] and not sent


def test_the_same_number_is_an_amount_where_it_can_be_one():
    assert extract_numbers(clean("leave it at 10")) == [10.0]
    assert "send $10 to" in _call("send 200 dollars to Priya Shah in India", "leave it at 10 dollars")[0][-1]


# Coins too, in coins or in dollars.
@pytest.mark.parametrize("turns, readback", [
    (("sell 0.5 ether", "add 0.1"), "swap 0.6 ether for $1,500"), (("sell 0.5 ether", "0.1 ether less"), "swap 0.4 ether for $1,000"), (("buy 100 dollars of bitcoin", "50 more"), "swap $150 for"), (("buy 100 dollars of bitcoin", "take 20 off"), "swap $80 for"),
    (("sell 0.5 ether", "50 dollars more"), "swap 0.52 ether for $1,300"),
])
def test_more_or_less_of_a_coin(turns, readback):
    assert readback in _call(*turns)[0][-1]


@pytest.mark.parametrize("turns, now", [
    (("send 500 USDT to Priya Shah", "50 less"), "450 USDT to Priya Shah"), (("sell 1,500 USDC", "50 less"), "selling 1,450 USDC"), (("send 200 dollars to Priya Shah in India", "add 50"), "250 dollars to Priya Shah in India"),
    (("send 2 bitcoin to Maria Gonzalez", "raise it by 100"), "bitcoin to Maria Gonzalez"),
])
def test_more_or_less_before_the_id(turns, now):
    """The guard stopped his "Got it, 450 USDT": nobody had said 450."""
    said = _said(*turns)[-1]
    assert said.startswith(f"Got it, {now}."), said


def test_or_a_smaller_amount():
    """He had offered that himself, and then didn't take one."""
    said = _call("send 500 USDT to Priya Shah", "two hundred and fifty", "a hundred")[0]
    assert "swap 130 USDC for 130 USDT" in said[-2] and "send 100 USDT" in said[-1]
