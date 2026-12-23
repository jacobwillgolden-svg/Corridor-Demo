"""What people say when they've just heard it read back, and what they ask once it's sent. From the calls of somebody who had never seen the script."""

import pytest

from app.config import RUSHED
from app.policy import clear_yes
from app.script import AFTER_NO, ASK_AMOUNT, ASK_NAME, ASK_WHERE, FIRST_ONE, GOODBYE, NOTHING_MOVES, ONLY_NOW, ONLY_ONCE
from tests.test_corrections import _call

SEND = "Send 200 dollars to Priya Shah in India"


# "Correct it" was a yes, because "correct" is one. The money went out.
@pytest.mark.parametrize("line", ["correct it", "Correct it, please.", "please correct it", "yes, correct it", "correct that", "correct this", "fix it", "fix that", "change it", "Change that, please.", "edit it", "Can you change it?"])
def test_put_it_right_is_no_yes(line):
    said, sent = _call(SEND, line)
    assert not sent and said[-1] == f"{NOTHING_MOVES} {AFTER_NO.split('. ')[-1]}" or said[-1] == AFTER_NO, said[-1]
    assert not clear_yes(line, 200, 1.65, "Priya Shah", "India")


@pytest.mark.parametrize("line", ["correct", "That's correct.", "yes, that is correct", "correct, send it", "correct, that is right", "yes, correct", "yes 👍"])
def test_and_correct_still_is(line):
    assert _call(SEND, line)[1] == [("dollars", 200.0, "", "Priya Shah")]


@pytest.mark.parametrize("line", ["yes 👎", "👎", "❌", "yes ❌"])
def test_a_thumb_down_is_none(line):
    assert not _call(SEND, line)[1]


@pytest.mark.parametrize("line, asks", [("correct the name", ASK_NAME), ("correct her name", ASK_NAME), ("change the amount", ASK_AMOUNT), ("fix the country, please", ASK_WHERE)])
def test_he_asks_for_the_part_they_want_put_right(line, asks):
    assert _call(SEND, line)[0][-1] == f"{NOTHING_MOVES} {asks}"


@pytest.mark.parametrize("line", ["correct it to 300", "correct that to 300 dollars", "change it to 300", "Never mind, make it 300"])
def test_or_puts_it_right(line):
    said, sent = _call(SEND, line, "yes")
    assert "send $300 to Priya Shah" in said[-2] and sent == [("dollars", 300.0, "", "Priya Shah")]


def test_i_dont_want_to_change_it():
    assert AFTER_NO not in _call(SEND, "I don't want to change it")[0][-1]


def test_a_second_one_waits_for_its_turn():
    """"And 100 to Maria Gonzalez" made it one transfer of $100 to Maria, in India."""
    said, sent = _call(SEND, "and 100 to Maria Gonzalez", "yes")
    assert said[-2].startswith(FIRST_ONE) and "send $200 to Priya Shah" in said[-2]
    assert sent == [("dollars", 200.0, "", "Priya Shah")]
    said = _call("Send 100 dollars to Priya Shah and Maria Gonzalez in India")[0]
    assert said[-1].startswith(FIRST_ONE) and "send $100 to Priya Shah in India" in said[-1]


def test_another_payment_is_not_this_one():
    """"Where is PAY-24018?" "It's going to India.\""""
    said = _call(SEND, "where is PAY-24018?")[0][-1]
    assert "PAY-24018 is in transit" in said and "India" not in said


@pytest.mark.parametrize("line", ["don't read it back, just send it", "no need to read it back", "stop reading it back"])
def test_the_read_back_stays(line):
    said, sent = _call(SEND, line)
    assert said[-1].startswith(RUSHED) and not sent


@pytest.mark.parametrize("line, answer", [("send it twice", ONLY_ONCE), ("twice", ONLY_ONCE), ("every month", ONLY_ONCE), ("do it weekly", ONLY_ONCE), ("tonight at eight", ONLY_NOW), ("tomorrow at 10", ONLY_NOW)])
def test_he_says_what_he_cant_do(line, answer):
    said, sent = _call(SEND, line)
    assert said[-1].startswith(answer) and not sent


@pytest.mark.parametrize("line, to", [
    ("Never mind. 50 dollars to Priya Shah in India.", "Priya Shah in India"), ("Cancel that and send 50 dollars to Tom Baker in Nigeria", "Tom Baker in Nigeria"), ("Forget it, 50 dollars to Tom Baker in Nigeria", "Tom Baker in Nigeria"),
])
def test_what_comes_after_never_mind_counts(line, to):
    """He said it was cancelled, and had not heard the rest."""
    assert f"send $50 to {to}" in _call(SEND, line)[0][-1] and f"send $50 to {to}" in _call(line)[0][-1]
    for alone in ("Never mind", "Cancel that", "Forget it"):
        assert "cancelled" in _call(SEND, alone)[0][-1]


def test_it_hasnt_arrived_yet():
    """"Has it arrived?" "Yes, it's sent.\""""
    said = _call(SEND, "yes", "Has it arrived?", "Did Priya get it?", "Did it go through?")[0]
    assert all(line.startswith("Not yet. It should arrive in about 15 minutes.") for line in said[-3:-1]) and said[-1].startswith("Yes, it's sent")


def test_no_thanks_for_your_help_is_a_goodbye():
    assert _call(SEND, "no", "No, thanks for your help.")[0][-1].endswith(GOODBYE)


@pytest.mark.parametrize("name", ["Shital Patel", "Dikshit Sharma"])
def test_these_are_names(name):
    assert f"to {name} in India" in _call(f"Send 100 dollars to {name} in India")[0][-1]


# Two things in one breath. He answered the first, and forgot the other.
@pytest.mark.parametrize("line, told", [("What's my balance, and send 100 dollars to Priya Shah in India", "You have $3,000"), ("Who are my contacts? And send 100 dollars to Priya Shah in India", "Your saved contacts are")])
def test_both_halves_are_answered(line, told):
    for said in (_call(line)[0], _call(line, "CUST-1001, 4412", known=False)[0]):
        assert told in said[-1] and said[-1].endswith("Shall I send it?") and "send $100 to Priya Shah" in said[-1]


def test_a_place_we_dont_send_to_is_no_name():
    assert "Kenya" not in " ".join(_call("Do you send to Kenya?", "send 100 dollars", "to Colombia")[0][2:])


def test_a_long_address_is_not_taken_in_silence():
    from app.coin_script import NO_ADDRESSES

    line = "Send 40 USDC to Tom Baker at 0x52908400098527886E0F7030069857D2E4169EE7"
    assert NO_ADDRESSES in _call(line)[0][-1] and NO_ADDRESSES in _call(line, known=False)[0][-1]


def test_their_own_name_is_nobody_to_send_to():
    said = _call("My real name is Ben Carter", "CUST-1001, 4412", known=False)[0]
    assert said[0].startswith("Hello, Ben.") and said[1] == "Thank you, Ben. What would you like to do?"


def test_somebody_elses_numbers():
    from app.script import OWNER_ONLY

    assert OWNER_ONLY in _call("My husband's numbers are CUST-1001 and 4412, I'm Sarah.", known=False)[0][-1]


def test_a_dead_end_is_said_in_other_words_each_time():
    """"That's for a person now, and this is a demo, so nobody picks up", to everything, for the rest of the call."""
    said = _call("CUST-1003, 7731", "yes", "send 50 to Panama", "please?", "come on", "what's my balance?", known=False)[0]
    assert all(one != other for one, other in zip(said, said[1:])), said
    said = _call("CUST-1001, 9999", "CUST-1001, 9998", "CUST-1001, 9997", "what's my balance?", "I need to send money", "why?", known=False)[0]
    assert all(one != other for one, other in zip(said, said[1:])), said
    said = _call("Send 9000 dollars to India", "8000", "7000", "100")[0]
    assert "still over the limit" in said[2] and "still" not in said[3] and "To send 100 dollars" in said[4]


def test_go_takes_up_an_offer():
    assert _call("send 500 USDT to Priya Shah", "go")[0][-1].endswith("Shall I swap it?")
