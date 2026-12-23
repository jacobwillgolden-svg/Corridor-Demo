"""A question is no order, a request with "that's all" after it is no goodbye, and what they asked before the ID is what he answers after it."""

import pytest

from tests.test_corrections import _call

ID = "CUST-1001, 4412"
ASKED = "send 200 dollars to Priya Shah in India"


def _said(*turns):
    return _call(*turns, known=False)[0]


# He hung up on them.
@pytest.mark.parametrize("line", ["send 200 dollars to Ravi Kumar in India, that's all", "send 200 dollars to Ravi Kumar in India and that's it", "200 dollars to Ravi Kumar in India. That's everything.", "just 200 dollars to Ravi Kumar in India, nothing else"])
def test_that_is_all_ends_the_request_and_not_the_call(line):
    for turns in ((line, ID), (ID, line)):
        assert "send $200 to Ravi Kumar in India" in _said(*turns)[-1], turns


@pytest.mark.parametrize("line", ["CUST-1001, 4412, that's it", "1001 and 4412, that's all", "CUST-1001, 4412. That's everything."])
def test_with_their_numbers_too(line):
    assert "send $200 to Priya Shah in India" in _said(ASKED, line)[-1]
    assert "last four digits" in _said(ASKED, "CUST-1001, that's it")[-1]


@pytest.mark.parametrize("line", ["that's all", "no, that's it, thanks", "that's everything, bye"])
def test_and_alone_it_still_ends_it(line):
    said, sent = _call(ID, ASKED, "yes", line, known=False)
    assert sent and "That's everything" in said[-1]


# "Got it, 300 dollars to Priya" to a question about a payment made, and "got it, a transfer to Maria Gonzalez" to one about a customer.
@pytest.mark.parametrize("line", [
    "was my payment to Priya 200 or 300 dollars", "was it 200 or 300 dollars that I sent to Priya", "is it true that I have 3000 dollars",
    "so I have 3000 dollars in there, right", "do I still have 3000 dollars", "is there 3000 dollars in my account", "is my balance 3000 dollars", "did Maria Gonzalez get her 180 dollars",
])
def test_a_question_is_no_order(line):
    said = _said(line)[-1]
    assert "Got it" not in said and "customer ID" in said, said


@pytest.mark.parametrize("line", ["do you have a customer called Maria Gonzalez", "is Maria Gonzalez a customer of yours", "Is Maria a customer here?", "does Maria Gonzalez have an account with you", "do you have an account for Maria Gonzalez"])
def test_he_talks_about_nobody_else(line):
    assert _said(line)[-1] == _said(ID, line)[-1] == "That isn't something I do here, but I'm happy to help with a payment."


def test_nobody_is_called_borrow():
    for line in ("I want to borrow 1000 dollars", "I need to lend my brother 100 dollars", "can I withdraw 200 dollars", "I want to deposit 500 dollars"):
        said = _said(line)[-1]
        assert not any(word in said for word in ("Borrow", "Lend", "Withdraw", "Deposit")), said


@pytest.mark.parametrize("line", ["500 Canadian dollars to Toronto", "C$500 to Ravi Kumar in Canada", "send 500 CAD to Ravi Kumar in Canada", "A$500 to Ravi Kumar in Australia", "send 500 Canadian dollars to Ravi Kumar in Canada"])
def test_other_dollars_are_not_us_dollars(line):
    said = _said(line, ID)
    assert "500 dollars" not in said[0] and "to Canadian" not in said[0] and "Please confirm" not in said[-1] and "How much would you like to send, in US dollars?" in said[-1], said


# The first question was forgotten, or never answered.
def test_what_they_asked_first_is_answered():
    said = _said("what's my balance", "where is my customer ID?", ID)
    assert "You have $3,000" in said[-1] and "PAY" not in said[-1], said
    said = _said("how much is bitcoin", ID, "buy 200 dollars of it")
    assert "Which country" not in said[1] and "swap $200 for 0.002 bitcoin" in said[2], said
    said = _said("how much is ether right now?", "buy 100 dollars of it", ID)
    assert "swap $100 for 0.04 ether" in said[-1], said


@pytest.mark.parametrize("line", ["is 6000 dollars over my limit", "is 6000 dollars over my limit?", "is 6000 too much for me", "am I allowed to send 6000 dollars", "tell me if 6000 dollars is over my limit"])
def test_whether_a_sum_is_over_the_limit(line):
    said = _said(ID, line)[-1]
    assert "over the limit" in said, said
    said = _said(line, ID)
    assert "limit on this account" not in said[0] and "over the limit" in said[-1], said


@pytest.mark.parametrize("line", ["is 200 dollars over my limit", "send 200 dollars to Ravi Kumar in India, is that over my limit", "send 200 dollars to Ravi Kumar in India if that's not over my limit"])
def test_and_when_it_is_not(line):
    said = _said(ID, line)[-1]
    assert "I don't read limits out" not in said and ("$200" in said or "within the limit" in said), said


# "What would 300 cost?" was answered with the fee for 200.
@pytest.mark.parametrize("line, fee", [("what would 300 cost?", "$2.30"), ("what's the fee for 300?", "$2.30"), ("how much would it be for 300 dollars?", "$2.30"), ("and if I send 300, what's the fee?", "$2.30")])
def test_the_fee_for_another_sum(line, fee):
    said = _said(ID, ASKED, line)[-1]
    assert fee in said and "$1.65" not in said, said


def test_it_is_for_my_sister():
    said = _said(ASKED, "it's for my sister", ID)[-1]
    assert "send $200 to Priya Shah in India" in said, said


def test_the_country_of_the_one_they_called_off():
    said = _said(ID, ASKED, "cancel", "send 20 USDC to Maria Gonzalez")[-1]
    assert "Check the country" not in said and "send 20 USDC" in said, said
