"""A request with a question right after it: "send 200 dollars to Ravi Kumar in India, is it safe?". He answered it and forgot the request."""

import pytest

from app.script import CANCEL_LATER, NOT_HERE, SIMULATED
from tests.test_corrections import _call

ID = "CUST-1001, 4412"
REQUESTS = [("send 200 dollars to Ravi Kumar in India", "send $200 to Ravi Kumar in India"), ("send 50 USDC to Maria Gonzalez", "send 50 USDC"), ("buy 100 dollars of bitcoin", "swap $100 for 0.001 bitcoin")]


def _said(*turns):
    return _call(*turns, known=False)[0]


@pytest.mark.parametrize("question, answer", [
    ("is it safe?", SIMULATED), ("is this a scam?", SIMULATED), ("who are you?", "I'm an AI clerk"), ("are you a robot?", "I'm an AI clerk"), ("is this real money?", "money is simulated"), ("can I cancel it?", CANCEL_LATER), ("can I cancel it later?", CANCEL_LATER),
    ("what do you need from me?", ""), ("what else do you need?", ""), ("do I pay taxes on that?", NOT_HERE), ("is it legal?", NOT_HERE), ("why is there a fee?", ""), ("how long does it take?", ""), ("do I get a receipt?", ""),
])
@pytest.mark.parametrize("request_, readback", REQUESTS)
def test_he_answers_and_goes_on(request_, readback, question, answer):
    said = _said(ID, f"{request_}, {question}")[-1]
    assert readback in said and answer in said, said
    said = _said(f"{request_}, {question}", ID)
    assert readback in said[-1], said


@pytest.mark.parametrize("how", ["in cash", "in rupees", "in one go", "in full", "in time", "in a hurry", "in dollars", "in the morning"])
def test_in_india_in_so_many_words(how):
    """"To India in rupees" was a person called India, somewhere else."""
    assert "send $200 to Ravi Kumar in India" in _said(ID, f"send 200 dollars to Ravi Kumar in India {how}")[-1]


def test_and_somebody_called_india_is_a_person_still():
    said = _said(ID, "send 200 dollars to India in Panama")[-1]
    assert "last name" in said and "India" not in said.replace("in India", ""), said
    said = _said(ID, "send 200 dollars to India Cole in Panama")[-1]
    assert "send $200 to India Cole in Panama" in said, said


def test_a_real_no_still_stops_it():
    for line in ("no wait, cancel it", "no, cancel that", "never mind"):
        said = _said(ID, "send 200 dollars to Ravi Kumar in India", line)[-1]
        assert "Shall I send it?" not in said, said
    said = _said(ID, "send 200 dollars to Ravi Kumar in India, no wait, cancel it")[-1]
    assert "Shall I send it?" not in said, said


@pytest.mark.parametrize("line", ["I don't want to send 500, I want to buy 200 dollars of bitcoin", "don't send dollars, buy 200 dollars of bitcoin", "I don't want to send money, I want to buy 200 dollars of bitcoin"])
def test_not_that_but_this(line):
    for turns in ((ID, line), (line, ID)):
        assert "swap $200 for 0.002 bitcoin" in _said(*turns)[-1], turns


@pytest.mark.parametrize("line, readback", [
    ("I have half a bitcoin, send 200 USDC to Ravi Kumar", "send 200 USDC"), ("send 200 USDC to Ravi Kumar, bitcoin is at 100,000 today", "send 200 USDC"), ("buy 200 dollars of bitcoin, I'll pay up to 5 dollars in fees", "swap $200 for 0.002 bitcoin"),
    ("buy 200 dollars of bitcoin, the fee can't be over 2 dollars", "swap $200 for 0.002 bitcoin"), ("send 200 USDC to Ravi Kumar, that should be about 16,000 rupees", "send 200 USDC"), ("I have half a bitcoin, sell 0.01 bitcoin", "swap 0.01 bitcoin for $1,000"),
    ("send 200 dollars to Ravi Kumar in India, that should be about 16,000 rupees", "send $200 to Ravi Kumar in India"), ("send 200 USDC to Ravi Kumar, account ending 6789", "send 200 USDC"), ("send 200 dollars to Ravi Kumar in India, account ending in 6789", "send $200 to Ravi Kumar in India"),
])
def test_another_coin_or_sum_in_passing(line, readback):
    for turns in ((ID, line), (line, ID)):
        assert readback in _said(*turns)[-1], turns


@pytest.mark.parametrize("line", ["actually 2500", "no, 2500", "sorry, 2500", "2500 instead", "let's do 2500", "2500 actually", "wait, 2500", "raise it to 2500", "up it to 2500"])
def test_a_round_sum_put_right_before_the_id(line):
    for turns in (("send 200 dollars to Priya Shah in India", line, ID), ("send 200 dollars to Priya Shah in India", "CUST-1001", line, "4412")):
        assert "send $2,500 to Priya Shah in India" in _said(*turns)[-1], turns


def test_and_digits_are_digits():
    for turns in (("send 200 dollars to Priya Shah in India", "CUST-1001", "sorry, 4412"), ("send 200 dollars to Priya Shah in India", "CUST-1001 4421", "sorry, 4412"), ("send 200 dollars to Priya Shah in India", "CUST-1001", "it's 4412 actually")):
        assert "send $200 to Priya Shah in India" in _said(*turns)[-1], turns
    said = _said("send 200 dollars to Priya Shah in India", "CUST-1001", "2500")[-1]
    assert "don't match" in said, said


def test_i_am_a_customer():
    said = _said(ID, "I'm a customer")[-1]
    assert "That isn't something I do here" not in said, said
