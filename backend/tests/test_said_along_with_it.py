"""What callers say along with a request: their rent, what they own, what it cost another time. None of it is the amount, and none of it may
make him forget what they asked for."""

import pytest

from tests.test_corrections import _call

ID = "CUST-1001, 4412"
ASKED = "send 200 dollars to Priya Shah in India"


def _said(*turns):
    return _call(*turns, known=False)[0]


# "I have two accounts" made it 2 dollars, and "last week it cost me 3 dollars" made it 3.
@pytest.mark.parametrize("line", [
    "I have two accounts", "I've got 3 kids to feed", "I have two phones", "my rent is 900 dollars", "my rent was 900 dollars last month", "I only have 300 dollars left", "I've got 1,500 USDC as well", "last week it cost me 3 dollars",
    "my bank charges 25 dollars for that", "Western Union charged me 10 dollars", "he owes me 50 dollars", "I earn 3000 dollars a month", "I spent 40 dollars on lunch", "it's 5 o'clock already", "that's the 2nd time I say it",
    "there are 4 of us", "he gave me 100 dollars for it", "my bank wanted 45 dollars for this", "the flight is 300 dollars", "I sent 300 last time",
])
def test_a_remark_with_a_number_is_no_amount(line):
    said = _said(ASKED, line, ID)
    assert "Got it, 200 dollars" in said[0] and "send $200 to Priya Shah in India" in said[-1], said
    said = _said(ID, ASKED, line)
    assert "send $200 to Priya Shah in India" in said[-1], said


@pytest.mark.parametrize("line, readback", [
    ("send 200 dollars to Ravi Kumar in India, last week it cost me 3 dollars", "send $200 to Ravi Kumar in India"),
    ("my rent is 900 dollars, but send 200 dollars to Ravi Kumar in India", "send $200 to Ravi Kumar in India"),
    ("I have 3000 dollars in there, send 200 dollars to Ravi Kumar in India", "send $200 to Ravi Kumar in India"),
    ("send 200 dollars to Ravi Kumar in India, I still have 500 dollars after that", "send $200 to Ravi Kumar in India"),
    ("I have 1,500 USDC, send 200 USDC to Ravi Kumar", "send 200 USDC, worth $200"),
    ("send 200 USDC to Ravi Kumar, I have 1,500 USDC", "send 200 USDC, worth $200"),
    ("send 200 dollars to Ravi Kumar in India, last time I sent 300", "send $200 to Ravi Kumar in India"),
    ("last time I sent 300, this time send 200 dollars to Ravi Kumar in India", "send $200 to Ravi Kumar in India"),
    ("send 200 dollars to Ravi Kumar in India, I sent him 300 last month", "send $200 to Ravi Kumar in India"),
    ("send 200 dollars to Ravi Kumar in India, his number is 555 0199", "send $200 to Ravi Kumar in India"),
    ("send 200 dollars to Ravi Kumar in India, his phone number is 555 010 0199", "send $200 to Ravi Kumar in India"),
    ("send 200 dollars to Ravi Kumar in India, his account number is 12345678", "send $200 to Ravi Kumar in India"),
    ("send 200 dollars to Ravi Kumar in India, have I got enough?", "send $200 to Ravi Kumar in India"),
    ("send 200 dollars to Ravi Kumar in India, do I have enough for that?", "send $200 to Ravi Kumar in India"),
    ("send 200 dollars to Ravi Kumar in India if there's enough in my account", "send $200 to Ravi Kumar in India"),
])
def test_the_request_stays_what_it_was(line, readback):
    """He asked for the country, the amount and the name all over again, or read back the wrong sum."""
    said = _said(line, ID)
    assert readback in said[-1], said
    assert readback in _said(ID, line)[-1], said


@pytest.mark.parametrize("line", [
    "she wants 300 dollars but send her 250, Priya Shah in India", "my paycheck was 2000 dollars, send 250 dollars to Priya Shah in India", "I sent 300 last month, make it 250 dollars to Priya Shah in India",
    "send Priya Shah in India 250 dollars, she paid 40 for my lunch", "send 250 dollars to Priya Shah in India, she's got 2 kids", "could you move 250 dollars to Priya Shah in India, I get 3000 on Friday",
])
def test_two_sums_and_the_one_they_send(line):
    assert "send $250 to Priya Shah in India" in _said(line, ID)[-1] and "send $250 to Priya Shah in India" in _said(ID, line)[-1]


@pytest.mark.parametrize("line", ["I have 300 dollars for her", "she needs 300 dollars", "I owe her 300 dollars", "it should be 300 dollars", "the rent went up to 300 dollars, so send 300"])
def test_a_new_sum_said_like_a_remark(line):
    for turns in ((ASKED, line, ID), (ID, ASKED, line)):
        assert "send $300 to Priya Shah in India" in _said(*turns)[-1], turns


# One amount only: then it's the one they mean.
@pytest.mark.parametrize("line, readback", [
    ("I have 200 dollars to send to Ravi Kumar in India", "send $200 to Ravi Kumar in India"), ("I've got 200 dollars for Ravi Kumar in India", "send $200 to Ravi Kumar in India"),
    ("I have 200 dollars and I want to send it to Ravi Kumar in India", "send $200 to Ravi Kumar in India"), ("my rent is 900 dollars, send it to Ravi Kumar in India", "send $900 to Ravi Kumar in India"),
    ("I owe Ravi Kumar in India 200 dollars", "send $200 to Ravi Kumar in India"),
])
def test_the_only_sum_they_name(line, readback):
    assert readback in _said(line, ID)[-1] and readback in _said(ID, line)[-1]


def test_somebody_elses_numbers_are_still_not_theirs():
    for line in ("his number is 1002, 1188", "I have his numbers here", "my husband's customer ID is 1001"):
        said = _said(line)[-1]
        assert "I can only do this with the person whose account it is" in said, (line, said)


@pytest.mark.parametrize("line", ["Ravi Kumar, account 12345678", "Ravi Kumar, account number 5678", "Ravi Kumar, his account ends in 5678", "Ravi Kumar, IBAN 12345678"])
def test_an_account_number_for_who_gets_it(line):
    """He took it for a customer ID, and had them give their own two numbers again."""
    said = _said(ID, "send 200 dollars to India", line)[-1]
    assert "send $200 to Ravi Kumar in India" in said, said


@pytest.mark.parametrize("line", [
    "hey um so I need to like send uh 200 dollars to um Ravi Kumar in uh India", "put 200 dollars in Ravi Kumar's account in India", "drop 200 dollars into Ravi Kumar's account in India",
    "send 200 dollars to Ravi Kumar in India, IBAN GB29 NWBK 6016 1331 9268 19", "send 200 dollars to Ravi Kumar in India, he will give me 50 back", "send 200 dollars to Ravi Kumar in India, he'll pay me back",
    "two things, send 200 dollars to Ravi Kumar in India, and then tell me my balance", "send 200 dollars to Ravi Kumar in India and tell me what I have left", "send 200 dollars to Ravi Kumar in India, the account is 1331 9268",
])
def test_more_that_people_say_with_it(line):
    for turns in ((ID, line), (line, ID)):
        assert "send $200 to Ravi Kumar in India" in _said(*turns)[-1], turns


@pytest.mark.parametrize("line", ["um", "uh, okay, so, um", "umm... hold on", "er, let me see"])
def test_and_when_they_only_hesitate(line):
    assert "Please confirm" not in _said(ID, line)[-1] and "Got it" not in _said(line)[-1]
