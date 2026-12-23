"""What callers say along with a request: their rent, what they own, what it cost another time. None of it is the amount, and none of it may
make him forget what they asked for."""

import pytest

from tests.test_corrections import _call
from tests.test_policy import engine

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


# Any short line with a number in it was taken for a new amount: "press 1" for 1 dollar, "a thousand thanks" for 1,000.
@pytest.mark.parametrize("line", [
    "I need it there by 5", "it's for 2 tickets", "I'm at number 12", "flat 3", "my brother sent 100", "on 3/4", "version 2", "press 1", "press 1 for English", "agent 47", "route 66", "24/7", "twenty four seven", "the second one", "one by one",
    "two is fine", "two of us", "the two of them", "half past five", "a quarter to six", "a thousand thanks", "ten out of ten", "five stars", "high five", "it's 50/50", "is it 83 rupees to the dollar?", "we're 5 at home", "page 3", "it's my 2nd try",
    "I live at 12 Elm Street", "she's in room 4", "I'll be 60 in May", "it's 20 degrees here", "channel 5", "the 3 of us", "1 of them is mine", "I read it on page 12", "we close at 6", "that's 2 for 2",
])
def test_a_small_number_in_a_remark(line):
    for turns in ((ID, ASKED, line), (ASKED, line, ID), (ID, "send 200 dollars to India", line, "Priya Shah")):
        assert "send $200 to Priya Shah in India" in _said(*turns)[-1], turns


@pytest.mark.parametrize("line, amount", [
    ("5", "$5"), ("no, 5", "$5"), ("make it 5", "$5"), ("only 5", "$5"), ("just 5", "$5"), ("5 dollars", "$5"), ("5 instead", "$5"), ("let's do 20", "$20"), ("I said 20", "$20"), ("20 then", "$20"), ("20, please", "$20"), ("actually 20", "$20"),
    ("300 to her", "$300"), ("300 then", "$300"), ("call it 300", "$300"), ("300 would be better", "$300"), ("300 is enough", "$300"), ("I think 300", "$300"), ("300 will do", "$300"), ("how about 20?", "$20"), ("20 is enough", "$20"), ("send 20", "$20"),
    ("send her 20", "$20"), ("I want 20", "$20"), ("20 not 200", "$20"), ("it's 20", "$20"),
])
def test_and_a_small_number_that_is_the_amount(line, amount):
    for turns in ((ID, ASKED, line), (ID, "send 200 dollars to India", line, "Priya Shah")):
        assert f"send {amount} to Priya Shah in India" in _said(*turns)[-1], turns


def test_another_one_is_another_transfer():
    for asked, readback in ((ASKED, "$200"), ("send 50 USDC to Maria Gonzalez", "50 USDC"), ("buy 100 dollars of bitcoin", "$100")):
        said = _said(ID, asked, "another one")[-1]
        assert readback in said, said


def test_a_question_during_a_swap():
    said = _said("swap 100 USDC to bitcoin", "which countries do you send to?", ID)[-1]
    assert "swap 100 USDC for 0.001 bitcoin" in said, said


def test_so_much_in_their_money():
    """She gets 16,680 rupees, so 16,000 is no amount in dollars."""
    said = _said(ID, ASKED, "she should get 16000")[-1]
    assert "over the limit" not in said and "I work in US dollars" in said, said


@pytest.mark.parametrize("line", ["my payment number is PAY-24018", "track payment number PAY-24018", "the transfer number is PAY-24018, where is it", "the number is 24,018"])
def test_the_number_of_a_payment(line):
    said = _said(ID, "look up a payment", line)[-1] if "24,018" in line else _said(ID, line)[-1]
    assert "PAY-24018 is in transit" in said, said


@pytest.mark.parametrize("line", ["24018", "twenty-four oh eighteen", "two four oh one eight", "number 24018, please"])
def test_only_the_number_of_a_payment(line):
    """Before the ID it was a request for 24,018 dollars, and he got stuck on it."""
    assert "PAY-24018 is in transit" in _said(ID, line)[-1]
    said = _said(line, ID)
    assert "look that up" in said[0] and "PAY-24018 is in transit" in said[1], said
    said = _said("send 200 dollars to Priya Shah in India", line, ID, "yes")
    assert "PAY-24018 is in transit" in said[2] and "Shall I go on with the transfer?" in said[2] and "send $200 to Priya Shah in India" in said[3], said
    assert "over the limit" in _said(ID, "send money to Priya Shah in India", "24018")[-1]


def test_what_they_have_just_sent():
    said = _said(ID, ASKED, "yes", "was that 200 or 300?")[-1]
    assert "200 dollars to Priya Shah" in said, said
    said = _said(ID, ASKED, "yes", "what's its number?")[-1]
    assert "didn't quite follow" not in said, said


# The rules that keep a model from guessing. None of the above may open them.
def test_a_figure_of_speech_is_no_amount():
    policy = engine()
    policy.caller_turns = ["this is the third time I call", "a lot of people", "a fifth of whisky"]
    assert not policy.said_an_amount()
    policy.caller_turns.append("sell a third of my ether")
    assert policy.said_an_amount()


def test_who_it_is_for_is_who_they_named_last():
    policy = engine()
    for turn in ("customer 1001 phone 4412", "send 200 dollars to Priya Shah in India"):
        policy.record_caller_turn(turn)
    policy.verify_caller("CUST-1001", "4412")
    for turn in ("it's for my sister", "she's my little sister", "that's my mother-in-law"):
        policy.record_caller_turn(turn)
        assert policy.said_the_name("Priya Shah"), turn
    for turn in ("it's for my brother Juan", "send it to my brother", "to my sister", "it's for my sister Ana Ruiz"):
        policy.record_caller_turn(turn)
        assert not policy.said_the_name("Priya Shah"), turn


@pytest.mark.parametrize("line", ["Bob, account 1004", "I'm Bob, account ending 1188", "this is Bob, my number ends in 1188", "account 1004", "Bob Hill, customer 1004"])
def test_another_account_is_still_another_customer(line):
    """He had asked who the money goes to."""
    said = _said(ID, "send 200 dollars to India", line)[-1]
    assert "customer ID" in said or "last four digits" in said or "don't match" in said, said


def test_their_own_card_is_no_other_customer():
    said = _said(ID, "send 200 dollars to Priya Shah in India, take it from my card ending 1188")[-1]
    assert "send $200 to Priya Shah in India" in said, said
