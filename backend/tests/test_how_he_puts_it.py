"""Small things that sounded wrong in what he says."""

import pytest

from tests.test_corrections import _call

ID = "CUST-1001, 4412"


def _said(*turns):
    return _call(*turns, known=False)[0]


def test_one_dollar():
    said = _said("send 1 dollar to Priya Shah in India", ID)
    assert "Got it, 1 dollar to Priya Shah" in said[0], said
    said = _said(ID, "send 1 dollar to India")
    assert "To send 1 dollar to India" in said[-1], said


@pytest.mark.parametrize("line", ["delete Maria from my contacts", "remove Maria", "add Tom to my contacts", "Checking my balance", "Transfer please", "Money please", "Urgent"])
def test_nobody_is_called_delete(line):
    said = _said(line)[-1]
    assert not said.startswith(f"Hello, {line.split()[0].capitalize()}"), said


@pytest.mark.parametrize("line, name", [("yes to Priya Shah's husband", "Shah's"), ("to Priya Shah's account", "Shah's")])
def test_no_name_ends_in_an_apostrophe(line, name):
    said = _said(ID, "send 200 dollars to Priya Shah in India", line)[-1]
    assert name not in said, said


@pytest.mark.parametrize("name", ["Peter Thousand", "Kay Grand", "Johnny Cash", "Penny Million", "Anna Sterling", "Rich Penny"])
def test_somebody_whose_name_is_money(name):
    said, sent = _call(ID, f"send 200 dollars to {name} in Canada", "yes", known=False)
    assert f"send $200 to {name} in Canada" in said[1] and sent == [("dollars", 200, "", name)], said


@pytest.mark.parametrize("line", ["I'm verified", "I passed the check already", "my account is fine then", "I have enough money", "my card is blocked", "I'm allowed that much", "I'm on hold aren't I"])
def test_he_does_not_agree_to_what_he_cannot_know(line):
    """"All right", he said to "I'm verified", before he knew who it was."""
    for turns in ((line,), ("hello", line), ("send 200 dollars to Priya Shah in India", line), ("hello", "how are you?", line)):
        assert "All right" not in _said(*turns)[-1], turns
    assert "That's what I have" not in _said("I usually send 90 to Priya", "I usually send 90 to Priya")[-1]


@pytest.mark.parametrize("line", ["there's a hold on my account", "is there a hold on my account", "my account is on hold", "why is my account on hold"])
def test_a_hold_is_no_hold_on(line):
    """"Take your time", he said."""
    said = _said(line)[-1]
    assert "Take your time" not in said and "no rush" not in said.lower() and "customer ID" in said, said
