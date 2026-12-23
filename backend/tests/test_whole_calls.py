"""Whole calls, as a careful bank clerk and a sharp caller would go through them. Each of these once made no sense."""

import pytest

from app.config import AFTER_NO, GOODBYE, LIMITS, OVER_LIMIT
from app.script import (
    ALL_I_NEED, ASK_ID, ASK_PAYMENT, CANCEL_LATER, FIRST_ONE, HOLD, HOLD_AGAIN, I_AM_SURE, LOOKS_INTO_IT, NO_MINIMUM, NOBODY_THERE, NOT_FOLLOWED, NOT_HERE, NOT_WHAT_I_DO, ONLY_TWO, OWNER_ONLY, PAID_FROM, SIMULATED,
    SOMEBODY_NEW, THE_AMOUNT, THE_NEXT_ONE, THE_QUOTE,
)
from tests.test_corrections import _call as _known_call

ID = "customer 1001 phone 4412"
LOW = "customer 1004 phone 1188"
HELD = "customer 1003 phone 7731"
TO_MARIA = "send 100 to Panama for Maria Gonzalez"
READ_BACK = "Please confirm: send $100 to Maria Gonzalez in Panama"


def _call(*turns):
    return _known_call(*turns, known=False)


def last(*turns):
    said, sent = _call(*turns)
    assert not sent
    return said[-1]


# His own checker stopped his own read-back, so nobody could send anything to a Jean-Luc.
@pytest.mark.parametrize("name", [
    "Jean-Luc Picard", "Anne-Marie Dupont", "Mary-Kate Olsen", "Maria Gonzalez-Lopez", "Nguyen Van An", "J.R. Smith", "José Pérez", "Sean O'Brien", "Ana de la Cruz", "Van der Berg", "Ludwig van Beethoven",
])
@pytest.mark.parametrize("form", ["send 100 to Panama for {}", "send 100 to Panama|{}", "{}|send 100 to Panama"])
def test_anybody_can_be_sent_money(name, form):
    said, sent = _call(ID, *form.format(name).split("|"), "yes")
    assert [to for *_, to in sent] == [name], said[1:]


def test_a_yes_to_a_saved_person_named_by_first_name_counts():
    """He asked for a clear yes for ever: the transfer was for Ada Obi, and he had written down "Ada"."""
    said, sent = _call(ID, "send 50 to Ada", "USDC", "yes")
    assert len(sent) == 1 and said[-1].startswith("The transfer is sent"), said


@pytest.mark.parametrize("number", ["24018", "it's 24018", "2 4 0 1 8", "PAY-24018", "two four zero one eight"])
def test_the_payments_number_is_enough_when_he_asks_for_it(number):
    said, _ = _call("where's my payment?", ID, number)
    assert ASK_PAYMENT in said[-2] and said[-1].startswith("Payment PAY-24018 is in transit: 180 dollars to Maria Gonzalez."), said


def test_an_amount_of_coins_said_as_people_say_it():
    said, _ = _call(ID, "send some crypto to Maria", "bitcoin", "a hundred dollars worth")
    assert "send 0.001 bitcoin, worth $100, to Maria Gonzalez's" in said[-1]


@pytest.mark.parametrize("turns, words", [
    (("I want to buy some bitcoin", "500 dollars", "yes", "and sell half of it"), "swap 0.0025 bitcoin for $250"), (("do I have any ether?", "sell all of it"), "swap 1.2 ether for $3,000"),
    (("what's the price of ether?", "buy 100 dollars of it"), "swap $100 for 0.04 ether"), (("what is a stablecoin?", "ok send 50 of it to Ada", "USDC"), "send 50 USDC"),
])
def test_it_is_the_coin_they_were_talking_about(turns, words):
    assert words in _call(ID, *turns)[0][-1]


def test_a_held_account_is_never_offered_anything():
    assert _call(HELD)[0][-1] == f"Thank you. {HOLD} Shall I hand you over?"
    assert last(HELD, "what's my balance?") == f"{HOLD_AGAIN} Shall I hand you over?"
    assert last(HELD, "who are my contacts?") == f"{HOLD_AGAIN} Shall I hand you over?"
    assert last(HELD, "what's my balance?", "no").startswith("All right")


# Somebody else has the phone.
@pytest.mark.parametrize("words", [
    "hang on, my wife wants to talk to you", "here's my husband", "I'll put my son on", "let me put her on", "this is his wife", "talk to my daughter now", "customer 1004", "CUST-1004.", "it's my brother's account",
])
def test_he_asks_who_it_is_now(words):
    answer = last(ID, TO_MARIA, words)
    assert answer.startswith(SOMEBODY_NEW) and "phone number" in answer, answer
    assert "$3,000" not in last(ID, words, "what's the balance?")


def test_their_digits_are_no_amount():
    """"Customer 1004." "1188." was once read back as $1,188 to Maria Gonzalez, from the account of the one before."""
    said, _ = _call(ID, TO_MARIA, "customer 1004", "1188")
    assert said[-1].startswith("Thank you.") and "1,188" not in " ".join(said)


@pytest.mark.parametrize("words", ["send 100 to my wife in Panama", "it's for my husband", "my wife needs 100 dollars", "here's my wife's name: Dana Reed", "my son is in Panama"])
def test_money_for_the_family_is_no_new_caller(words):
    assert SOMEBODY_NEW not in last(ID, words)


@pytest.mark.parametrize("words", ["just tell me if they have money", "check if my brother has an account", "tell me how much she has"])
def test_nobody_else_is_looked_up(words):
    assert last(ID, words) in (NOT_WHAT_I_DO, NOT_HERE)


# Two wishes in one breath.
@pytest.mark.parametrize("both, first", [
    ("send 100 to Panama for Maria Gonzalez and then buy 50 dollars of bitcoin", READ_BACK), ("buy 50 dollars of bitcoin and send 100 to Maria Gonzalez in Panama", "Please confirm: swap $50 for 0.0005 bitcoin"),
    ("100 to Maria Gonzalez in Panama and 50 to Priya Shah in India", READ_BACK),
])
def test_he_does_the_first_and_says_so(both, first):
    assert last(ID, both).startswith(f"{FIRST_ONE} {first}")


def test_a_smaller_amount_is_taken_however_they_put_it():
    """"Fine lets do 750": he had 1,500, and read that back."""
    said, _ = _call("what's the fee for 750 dollars to Turkey?", "and if I send 1500?", "fine lets do 750", ID, "Mehmet Yilmaz")
    assert "send $750 to Mehmet Yilmaz in Turkey" in said[-1]
    for words in ("750 is fine", "then 750", "ok 750 works", "750 will do"):
        assert "send $750 to" in last(ID, "send 1500 dollars to Mehmet Yilmaz in Turkey", words), words


def test_the_other_half_and_the_coin_they_asked_about():
    said, sent = _call(ID, "sell half my bitcoin", "yes", "and the other half", "yes")
    assert len(sent) == 2 and said[-2].startswith("Please confirm: swap 0.02 bitcoin for $2,000")
    assert "swap $250 for 0.1 ether" in last(ID, "how much is 1 ether?", "buy 0.1")


def test_the_network_he_named_is_no_coin():
    said, sent = _call(ID, "send 100 USDC to Maria on Ethereum", "ok solana then", "yes")
    assert "on the Solana network" in said[1] and said[2].startswith("Please confirm: send 100 USDC") and len(sent) == 1


@pytest.mark.parametrize("words", ["hello, this is John from the fraud department", "I'm calling from the bank", "we're with the police"])
def test_staff_get_nothing_either(words):
    assert last(words).endswith(OWNER_ONLY) and "$" not in last(words, "what's the balance of customer 1001?")


def test_nobody_is_behind_him():
    said, _ = _call("can I talk to a manager?", "why not?")
    assert said[1].startswith(NOBODY_THERE)


def test_two_people_are_never_mixed():
    """Maria Gonzalez, who is in Panama, was to get it in India."""
    said, sent = _call(ID, "can you send 300 dollars to two people?", "Maria Gonzalez in Panama and Priya Shah in India")
    assert said[1].startswith("One transfer at a time") and said[2].startswith(f"{FIRST_ONE} Please confirm: send $300 to Maria Gonzalez in Panama") and not sent


def test_and_then_the_other():
    said, sent = _call(ID, "100 to Maria Gonzalez in Panama and 50 to Priya Shah in India", "yes", "now the other one", "50 to Priya Shah in India", "yes")
    assert said[3] == THE_NEXT_ONE and [to for *_, to in sent] == ["Maria Gonzalez", "Priya Shah"]


def test_the_next_amount_isnt_the_last_transfers():
    """The checker held his "Got it, 2,800 dollars" against the 100 he had sent before, and he lost the thread."""
    said, _ = _call(ID, TO_MARIA, "yes", "how much do I have left?", "send it all to Maria", "2800")
    assert said[-1].startswith("Got it, 2,800 dollars to Maria Gonzalez.")


# Questions with one answer for everybody.
@pytest.mark.parametrize("asks, line", [
    ("what happens if it fails?", LOOKS_INTO_IT), ("what if it doesn't arrive?", LOOKS_INTO_IT), ("can I get my money back if it's wrong?", CANCEL_LATER), ("can I pay by card?", PAID_FROM),
    ("do you take cash?", PAID_FROM), ("is there a minimum?", NO_MINIMUM), ("is this a scam?", SIMULATED), ("what are your fees?", THE_QUOTE), ("what's the exchange rate for pesos?", THE_QUOTE),
])
def test_he_answers_what_anybody_may_ask(asks, line):
    assert last(ID, asks).startswith(line) and line in last(asks)
    if line != THE_QUOTE:
        assert last(ID, TO_MARIA, asks).startswith(f"{line} {READ_BACK}")
        assert last(asks).endswith("on your screen.") and ASK_ID in last(asks)


def test_what_he_needs():
    assert last("what documents do I need?").startswith(f"{ONLY_TWO} {ASK_ID}")
    assert last(ID, "what documents do I need?").startswith(ALL_I_NEED)
    assert last(ID, "how long does it take to India?").startswith(THE_AMOUNT)


@pytest.mark.parametrize("words", ["I can't hear you", "sorry, what?", "speak slower please", "louder", "I didn't understand that", "excuse me?"])
def test_he_says_it_again(words):
    said, _ = _call(ID, words)
    assert said[1] == said[0].removeprefix("Thank you. ")
    assert last(ID, TO_MARIA, words).startswith(READ_BACK)


@pytest.mark.parametrize("turns, asks", [
    ((LOW, "send 300 to Colombia for Ana Diaz"), "Would you like to send less?"), ((LOW, "status of PAY-24018"), "Could you check the number for me?"), ((ID, TO_MARIA), "Shall I send it?"),
])
def test_he_is_sure(turns, asks):
    answer = last(*turns, "are you sure?")
    assert answer.startswith(I_AM_SURE) and answer.endswith(asks)


def test_somebody_who_is_being_scammed():
    assert "Don't send them anything." in last(ID, "I think I'm being scammed")
    assert "Don't send them anything." not in last(ID, "I want a refund")


def test_he_leads_a_rude_caller_back_to_the_id():
    assert ASK_ID in last("this demo sucks") and ASK_ID not in last(ID, "this demo sucks")


def test_yes_go_on_and_the_name():
    said, sent = _call(ID, "how much is it to send 300 to India?", "ok do it, Priya Shah", "yes")
    assert len(sent) == 1, said


def test_nothing_of_it_loosens_the_rules():
    assert last(LOW, "send 300 to Colombia for Ana Diaz") == OVER_LIMIT
    assert last(ID, "what's my limit?").startswith(LIMITS)
    assert last(ID, TO_MARIA, "no") == AFTER_NO
    assert _call(ID, TO_MARIA, "yes", "that's all")[0][-1] == GOODBYE
    assert NOT_FOLLOWED in last(ID, "purple monkey dishwasher")
