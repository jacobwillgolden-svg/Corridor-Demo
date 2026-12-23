"""Ordinary callers, as they talk and as they were heard: hello first, details in any order, a question in the middle, a no that isn't one.

Most of these were once answered with a line about not following, with a question that had been answered, or with a try at the ID that
the caller hadn't meant as one.
"""

import pytest

from app import chat
from app.config import AFTER_NO, CLEAR_YES, GOODBYE
from app.script import (
    AGAIN, ASK_AMOUNT, ASK_ID, ASK_ID_AGAIN, ASK_ID_ONLY, ASK_NAME, ASK_PHONE, ASK_WHERE, CANCELLED, NO_RAISE, NO_RUSH, NOT_FOLLOWED, NOT_HERE, ON_SCREEN,
    ONLY_NOW, ONLY_ONCE, OPEN_QUESTIONS, RIGHT, RIGHT_AGAIN, SOMEWHERE_ELSE, TAKE_YOUR_TIME, WHAT_NEXT, WHY_AN_ID, YOUR_CARD, CAN_DO,
)
from tests.test_corrections import _call as _known_call

ID = "customer 1001 phone 4412"
TO_MARIA = "send 250 to Panama for Maria Gonzalez"
READ_BACK = "Please confirm: send $250 to Maria Gonzalez in Panama"


def _call(*turns):
    return _known_call(*turns, known=False)


def last(*turns):
    said, sent = _call(*turns)
    assert not sent
    return said[-1]


# Hello, how are you, can you hear me: a few words back, and on with it.
@pytest.mark.parametrize("line, first", [
    ("Hello?", "Hello."), ("Good morning!", "Good morning."), ("Hi, how are you today?", f"Hello. {chat.I_AM_WELL}"),
    ("Hi, this is Rosa.", "Hello, Rosa."), ("Good afternoon, my name is Tom Baker", "Good afternoon, Tom."), ("This is Mrs Alvarez", "Hello, Mrs Alvarez."),
    ("Can you hear me?", chat.I_HEAR_YOU), ("Is anybody there?", chat.I_AM_HERE), ("Is this the bank?", chat.THIS_DESK),
    ("Sorry, I'm new to this", chat.STEP_BY_STEP), ("Merry Christmas!", chat.SAME_TO_YOU),
])
def test_he_answers_the_small_talk_and_goes_on(line, first):
    answer = last(line)
    assert answer.startswith(first) and answer.endswith(f"{ASK_ID} {ON_SCREEN}"), answer
    assert NOT_FOLLOWED not in answer


def test_he_says_hello_once():
    said, _ = _call("Hello!", "Hello, are you there?", "Hi, I want to send money")
    assert said[0].startswith("Hello.") and not any("Hello" in line for line in said[1:]), said


# Nobody asks a second time in the same words.
@pytest.mark.parametrize("question", OPEN_QUESTIONS)
def test_every_question_has_other_words(question):
    assert question in AGAIN or question.startswith("Which way"), question


def test_a_question_comes_back_in_other_words():
    first, second, third = _call("Hi, I want to send money", "I want to send some money to my family", "yes money please")[0]
    assert ASK_ID in first and ASK_ID_AGAIN in second and second != third and ASK_ID in third


# The two numbers, in whatever order and shape they come.
@pytest.mark.parametrize("turns", [
    ("4412", "1001"), ("My number is 4412 I think.", "1001"), ("1188", "1004"), ("4412 is my phone", "and 1001 is my customer ID"),
    ("my phone is 917 555 4412 and the ID is 1001",), ("It's (917) 555-4412.", "CUST-1001"), ("1001", "my phone number is 9 1 7 5 5 5 4 4 1 2"),
    ("one zero zero one", "forty four twelve"), ("ID 1001, last four 4412",), ("4412 and 1001",),
])
def test_his_two_questions_take_any_order(turns):
    assert last(*turns).startswith("Thank you."), turns


def test_the_word_goes_with_the_number_after_it():
    assert last("1004 phone 1188").startswith("Thank you.")


@pytest.mark.parametrize("line, answer", [
    ("I don't have an ID", YOUR_CARD), ("Where do I find it?", YOUR_CARD), ("I forgot my number", YOUR_CARD), ("why do you need that?", WHY_AN_ID),
    ("I'd rather not say", WHY_AN_ID), ("hold on, let me look", NO_RUSH), ("uh okay so um", NO_RUSH), ("one second please", NO_RUSH),
])
def test_he_helps_with_the_id(line, answer):
    assert last(line) == answer


# What they want, without an exact word for it.
@pytest.mark.parametrize("line", [
    "I'd like to send some money to my mom", "can you help me send money?", "I need to make a transfer", "I want to wire some cash", "how do I send money home?",
])
def test_he_asks_for_what_is_missing(line):
    answer = last(ID, line)
    assert NOT_FOLLOWED not in answer and any(ask in answer for ask in (ASK_WHERE, ASK_AMOUNT, "to which country")), answer


@pytest.mark.parametrize("line, name", [
    ("send 100 to Panama for my sister", "What's your sister's first and last name?"), ("send 100 to my mom in India", "What's your mom's first and last name?"),
    ("My grandson needs 100 dollars, he's in Colombia", "What's your grandson's first and last name?"), ("send 100 to Panama for my sister Lucy", "And their last name?"), ("send 100 to Panama", ASK_NAME),
])
def test_he_asks_for_the_name_of_whoever_it_is(line, name):
    assert last(ID, line).endswith(name)
    assert last(ID, line, "um it's for her") != last(ID, line)


@pytest.mark.parametrize("turns", [
    ("send money", "Panama", "250", "Maria Gonzalez"), ("send money to Maria", "250", "Panama", "Gonzalez"), ("Maria Gonzalez", "Panama", "two fifty"),
    ("I want to send 250", "to Maria Gonzalez", "she's in Panama"), ("Panama please", "Maria Gonzalez", "250"),
])
def test_the_details_come_in_any_order(turns):
    assert READ_BACK in last(ID, *turns)


@pytest.mark.parametrize("line", [
    "I owe Maria Gonzalez 250 dollars", "Maria Gonzalez needs 250 dollars", "Maria Gonzalez is waiting for 250 dollars from me", "Maria Gonzalez asked me for 250 dollars", "Maria Gonzalez gets 250 dollars", "250 bucks for Maria Gonzalez",
    "I promised Maria Gonzalez 250 dollars", "I need Maria Gonzalez to have 250 dollars",
])
def test_whoever_needs_the_money_is_who_it_goes_to(line):
    """He asked for the country, and then for the name they had begun with."""
    assert READ_BACK in last(line, ID, "Panama")


@pytest.mark.parametrize("line", ["250 to Maria Gonzalez", "250 for Maria Gonzalez, please", "hi, 250 to Maria Gonzalez", "two hundred and fifty to Maria Gonzalez", "now 250 to Maria Gonzalez", "$250 to Maria Gonzalez"])
def test_a_bare_amount_with_a_name_is_a_request(line):
    """He took the name, and asked how much two questions later."""
    assert READ_BACK in last(line, ID, "Panama") and READ_BACK in last(ID, line, "Panama")
    assert READ_BACK in last(ID, line.replace("Maria Gonzalez", "my sister"), "Panama", "Maria Gonzalez")


@pytest.mark.parametrize("line", ["it's 10 to 5", "ten to five", "one for all", "two for the price of one", "I'm 45, to be honest"])
def test_and_these_are_none(line):
    assert "dollars" not in last(ID, line)


@pytest.mark.parametrize("line", ["no, 250", "no, make it 250", "actually 250", "yes, but 250"])
def test_another_amount_after_a_look_up_goes_on(line):
    """"Shall I go on with the transfer?" "No, 250." And he called it off."""
    assert READ_BACK in last(ID, "send 200 to Panama for Maria Gonzalez", "where is PAY-24018?", line)
    assert "nothing moves" in last(ID, "send 200 to Panama for Maria Gonzalez", "where is PAY-24018?", "no")


@pytest.mark.parametrize("line", [
    "Did I mention I want to send 250 dollars to Maria Gonzalez in Panama?", "What do I have to pay to send 250 dollars to Maria Gonzalez in Panama?", "How much do I pay for 250 dollars to Maria Gonzalez in Panama?",
    "Have you got a minute? I want to send 250 dollars to Maria Gonzalez in Panama", "Can I have my 250 dollars sent to Maria Gonzalez in Panama?",
])
def test_these_ask_for_a_new_transfer(line):
    assert "250 dollars" in last(line) and READ_BACK in last(line, ID)


@pytest.mark.parametrize("line", ["What do I have to pay to send 250 dollars to Panama?", "What would I have to pay for 250 dollars to Panama?", "How much do I pay for 250 dollars to Panama?", "How much would Maria have in the end, if I send 250 dollars to Panama?"])
def test_what_they_have_to_pay_is_the_fee(line):
    """"Do I have to" was heard as not wanting to give the ID."""
    assert last(line).count("the fee is $2.40") == 1
    assert last("Do I have to give you my ID?") == WHY_AN_ID != last("Do I have to pay a fee?")


@pytest.mark.parametrize("line", ["not Priya, Maria Gonzalez", "I meant Maria Gonzalez", "wrong name, it's Maria Gonzalez", "make it Maria Gonzalez", "Maria Gonzalez, not Priya Shah", "it should be Maria Gonzalez", "no wait, Maria Gonzalez"])
def test_another_name_before_the_id_is_no_introduction(line):
    """He took it for their own, since he had asked who they are, and read back the first."""
    assert READ_BACK in last("send 250 to Panama for Priya Shah", line, ID)


def test_their_own_name_still_is():
    for line in ("I'm Tom Baker", "Tom Baker", "sorry, I'm Tom Baker", "my name is Tom Baker"):
        assert READ_BACK in last(TO_MARIA, line, ID)


@pytest.mark.parametrize("line", ["bump it up to 250", "raise it to 250", "bring it back up to 250", "take that up to 250 dollars"])
def test_up_to_an_amount(line):
    assert READ_BACK in last(ID, "send 200 to Panama for Maria Gonzalez", line)


def test_a_look_up_in_the_middle_changes_no_name():
    """The payment was to somebody else, and then the guard stopped "Got it, 300 dollars to Priya Shah"."""
    calls = ("I owe Priya Shah 200 dollars", ID, "where is PAY-24018?", "make it 250", "300")
    assert last(*calls).startswith("Got it, 300 dollars to Priya Shah.") and "send $300 to Priya Shah in India" in last(*calls, "India")


@pytest.mark.parametrize("line", ["I owe you one", "What do I owe you?", "I owe it to my brother", "She needs 250 dollars", "Nobody needs 250 dollars"])
def test_and_no_name_is_made_of_the_rest(line):
    assert "to " not in last(line).split("May I have")[0].replace("to hear", "")


# A question on the way, and a hesitation that isn't a no.
@pytest.mark.parametrize("line", [
    "wait, how much is the fee?", "no wait, what's the fee?", "hold on, how long does it take?", "sorry, who gets it?", "no, how long does it take?", "wait is this real?",
    "how much will she get?", "What if it doesn't arrive?",
])
def test_a_question_at_the_read_back_isnt_a_no(line):
    answer = last(ID, TO_MARIA, line)
    assert AFTER_NO not in answer and answer.endswith("Shall I send it?"), answer


@pytest.mark.parametrize("line", ["no", "What? No!", "nah", "not yet", "stop", "no no no", "no thanks", "don't"])
def test_a_no_is_still_a_no(line):
    assert last(ID, TO_MARIA, line) == AFTER_NO, line


@pytest.mark.parametrize("line", ["hold on", "wait", "let me think", "hmm", "uh okay so um", "one second"])
def test_he_waits(line):
    assert last(ID, TO_MARIA, line) == TAKE_YOUR_TIME


# At the read-back, people say after him what they have just heard. It isn't a yes yet, and he has understood it.
@pytest.mark.parametrize("line", ["Maria Gonzalez.", "Panama.", "Two fifty.", "250 dollars.", "Maria Gonzalez is the recipient.", "Panama, right?", "Exactly two fifty?"])
def test_he_says_that_they_have_it_right(line):
    assert last(ID, TO_MARIA, line).startswith(f"{RIGHT} {READ_BACK}")


@pytest.mark.parametrize("line", ["Fee is fine.", "Fee acceptable.", "Okay with the fee.", "the amount is right"])
def test_fine_by_them_isnt_a_yes(line):
    assert last(ID, TO_MARIA, line).startswith(f"{RIGHT_AGAIN} {READ_BACK}")


def test_what_they_repeat_never_sends_anything():
    said, sent = _call(ID, TO_MARIA, "Maria Gonzalez.", "Panama.", "Fee is fine.", "ok")
    assert not sent and said[-1].startswith(CLEAR_YES)
    said, sent = _call(ID, TO_MARIA, "Panama.", "Panama yes.")
    assert len(sent) == 1 and said[-1].startswith("The transfer is sent")


@pytest.mark.parametrize("line", ["Tumhe meri hindi hai.", "Purple monkey dishwasher."])
def test_words_he_cant_make_out_are_no_new_name(line):
    assert READ_BACK in last(ID, TO_MARIA, line)


# What people ask a bank for, and this desk doesn't do.
@pytest.mark.parametrize("line", [
    "I lost my card", "can I open an account?", "I forgot my PIN", "I need a bank statement", "can I deposit a check?",
    "I'd like to withdraw some cash", "can I pay a bill?", "what's the interest rate on savings?", "I need help with my online banking", "can you change my address?", "how do I reset my password?",
])
def test_he_says_what_this_desk_does_instead(line):
    assert last(ID, line) == f"{NOT_HERE} {CAN_DO}"
    assert last(line).startswith(NOT_HERE) and ASK_ID in last(line)


@pytest.mark.parametrize("line", ["Send 100 to Panama for Maria Gonzalez to pay her bills", "send 100 to Maria Gonzalez in Panama for a new card"])
def test_what_the_money_is_for_is_no_other_business(line):
    assert "send $100 to Maria Gonzalez in Panama" in last(ID, line)


def test_he_cant_change_a_limit():
    assert last(ID, "can you raise my limit?") == NO_RAISE
    assert last("can you raise my limit?").startswith(NO_RAISE) and ASK_ID in last("can you raise my limit?")


@pytest.mark.parametrize("line", ["can I schedule a transfer for tomorrow?", "send 100 to Panama tomorrow", "send 100 to Maria Gonzalez in Panama on Friday"])
def test_he_only_sends_now(line):
    assert ONLY_NOW in last(ID, line)


@pytest.mark.parametrize("line", ["send 100 to Panama for Maria Gonzalez every month", "send 100 to Maria Gonzalez in Panama twice", "set up a standing order to Panama"])
def test_and_only_once(line):
    """"Twice" and "every month" were passed over without a word."""
    assert ONLY_ONCE in last(ID, line)
    assert ONLY_ONCE not in last(ID, "send 100 to Maria Gonzalez in Panama", "send twice as much")


@pytest.mark.parametrize("line", ["will it be there tomorrow?", "is it there by Friday?"])
def test_when_it_arrives_is_another_question(line):
    assert ONLY_NOW not in last(ID, TO_MARIA, line)


@pytest.mark.parametrize("line", ["send everything to Maria Gonzalez in Panama", "send all my money to Panama", "send half of my balance to Maria Gonzalez in Panama"])
def test_everything_is_no_amount_yet(line):
    answer = last(ID, line)
    assert answer.startswith("You have $3,000.") and answer.endswith(ASK_AMOUNT)


def test_a_place_we_dont_send_to_is_named():
    assert last(ID, "send 100 to Mexico") == f"I'm sorry, we don't send to Mexico. {SOMEWHERE_ELSE}"
    assert "we don't send to the Netherlands" in last(ID, "send 100 to the netherlands")
    assert last(ID, "send 100 to somebody in Africa") == f"Africa is a big place. {ASK_WHERE}"


@pytest.mark.parametrize("line, words", [("send 100 to the UK", "to the United Kingdom,"), ("send 100 to the Philippines", "to the Philippines,")])
def test_countries_as_people_say_them(line, words):
    assert words in last(ID, line)


# The end of a call.
@pytest.mark.parametrize("line", ["All good.", "all set", "No, that's everything, thank you", "I'm good, thanks", "Perfect, thanks", "nope", "that's it for today", "great, thank you so much, bye"])
def test_he_lets_them_go(line):
    said, sent = _call(ID, TO_MARIA, "yes", line)
    assert said[-1] == GOODBYE and len(sent) == 1


@pytest.mark.parametrize("line", ["done", "all done", "nothing else"])
def test_after_what_would_you_like_to_do(line):
    said, _ = _call(ID, TO_MARIA, "yes", "yes", line)
    assert WHAT_NEXT in said[-2] and said[-1] == GOODBYE


@pytest.mark.parametrize("line", ["go", "do it", "send it now"])
def test_it_is_sent_once(line):
    said, sent = _call(ID, TO_MARIA, "yes", line)
    assert len(sent) == 1 and "already sent" in said[-1], said[-1]


def test_no_to_a_handover():
    said, _ = _call(ID, "I want a refund", "no")
    assert "hand you over?" in said[-2] and said[-1].startswith("All right")


def test_calling_it_off():
    assert last(ID, TO_MARIA, "forget it").startswith(CANCELLED)
    assert ASK_ID_ONLY in last("my last four is 4412") and ASK_PHONE in last("customer 1001")
