"""Forty whole calls, written by somebody who had never seen the script: Rose, who can't find her number, a dog that barks between the two of them,
somebody who thinks it's the phone shop. Fourteen of them went wrong, and one sent $4,412, because those were the last digits of the phone."""

import json
from pathlib import Path

import pytest

from app.script import CANT_ANSWER, LISTENING, NOT_FOLLOWED, NOT_FOLLOWED_AGAIN
from tests.test_corrections import _call

PEOPLE = json.loads((Path(__file__).parent / "whole_people.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("person", PEOPLE, ids=lambda person: person["who"])
def test_the_call_goes_as_it_should(person, monkeypatch):
    from app.seed import CUSTOMERS

    monkeypatch.setitem(CUSTOMERS["CUST-1001"], "balances", {"USD": 3000.0, "USDT": 120.0, "USDC": 1500.0, "BTC": 0.04, "ETH": 1.2})
    said, sent = _call(*person["says"], known=False)
    assert [list(item) for item in sent] == person["sent"], said
    assert not [line for line in said if any(lost in line for lost in (NOT_FOLLOWED, NOT_FOLLOWED_AGAIN, CANT_ANSWER, "to CUST-", "to PAY-"))]
    assert not [line for line, after in zip(said, said[1:]) if line == after and line != LISTENING and "Please confirm" not in line]


def _said(*turns):
    return _call(*turns, known=False)[0]


@pytest.mark.parametrize("line", ["CUST-1001... stop that!... 4412", "It's CUST-1001, love, and 4412.", "CUST-1001 here you go 4412", "CUST-1001 hang on 4412"])
def test_a_number_after_the_id_is_the_phones(line):
    """"Got it, 4,412 dollars to Priya Shah.\""""
    said = _said("Send 90 dollars to Priya Shah in India", line)
    assert said[-1].startswith("Thank you.") and "send $90 to Priya Shah in India" in said[-1]


def test_and_an_amount_after_the_id_is_an_amount():
    said = _said("ID 1001, and I want to send 2000", "4412")
    assert said[0].startswith("Got it, 2,000 dollars.") and said[1].startswith("Thank you.")


def test_their_digits_once_more_dont_stand_in_the_way_of_a_yes():
    """No yes counted any more, for the rest of the call."""
    assert _call("Send 90 dollars to Priya Shah in India", "4412.", "yes")[1] == [("dollars", 90.0, "", "Priya Shah")]


def test_one_number_put_right_is_enough():
    """"Oh sorry, 1001. CUST-1001." was taken for both, and counted as another wrong try."""
    assert _said("CUST-1010, 4412", "Oh sorry, 1001. CUST-1001.")[-1].startswith("Thank you.")
    assert _said("CUST-1001, 4421", "sorry, 4412")[-1].startswith("Thank you.")
    assert not _said("CUST-1001, 9999", "CUST-1001")[-1].startswith("Those don't match either")  # The same again tells him nothing.


@pytest.mark.parametrize("line", ["Oh, I have to find my glasses. Just a minute.", "Oh, hang on."])
def test_oh_is_no_zero(line):
    assert _said("I want to send 50 dollars to India", line)[-1].startswith("Take your time")


@pytest.mark.parametrize("line", ["All right then, yes.", "Yes, go on then.", "yes, all right", "Yes. Final answer.", "ok thx yes"])
def test_this_is_a_clear_yes(line):
    assert _call("Send 90 dollars to Priya Shah in India", line)[1]


@pytest.mark.parametrize("line", ["All right then.", "go on then", "yes, then no", "yes but wait", "all right, but make it 50", "final answer"])
def test_and_this_is_none(line):
    assert not _call("Send 90 dollars to Priya Shah in India", line)[1]


def test_whom_they_named_before_he_still_knows():
    said, sent = _call("Send 200 dollars to Priya Shah in India", "no, to Maria Gonzalez in Panama", "no, back to Priya in India", "yes")
    assert "to Priya Shah in India" in said[-2] and sent == [("dollars", 200.0, "", "Priya Shah")]


@pytest.mark.parametrize("line, meant", [("nah im good thx", "nah I'm good thanks"), ("whats my balance", "what's my balance"), ("can u send 20 to my cuz", "can you send 20 to my cousin"), ("Im Dong-hyun", "Im Dong-hyun"), ("ill call u tmrw", "I'll call you tomorrow"), ("I'm ill", "I'm ill")])
def test_as_people_type_on_a_phone(line, meant):
    from app.hearing import clean

    assert clean(line) == meant
