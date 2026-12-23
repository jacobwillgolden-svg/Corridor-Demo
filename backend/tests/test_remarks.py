"""What people say that asks for nothing: who it's for, that they're worried, that it's raining. Whatever it was, he used to come back with the
same sentence about the two numbers, or took a word of it for a name, an amount or a country. From the calls of somebody who had never seen the script."""

import pytest

from app import chat
from app.callers_name import callers_name
from app.chat import BE_QUICK, CAREFUL, GET_THERE, GLAD, GOT_THAT, I_DID, I_SEE, ALL_RIGHT_THEN, KEEP_IT_SHORT, KIND_WORDS, NO_TROUBLE, NO_WORRY, OF_COURSE, QUITE_ALL_RIGHT, RECORDED, SORRY_TO_HEAR, STEP_BY_STEP, THANK_YOU, THIS_DESK, YOUR_WORD
from app.coin_script import NOT_UNTIL
from app.script import ALL_SET, ASK_ID, JUST_SAY_YES, NOT_FOLLOWED, READY_FOR_ID, SIMULATED, WHAT_I_HAVE, WHY_AN_ID, WHY_READ_BACK
from tests.test_corrections import _call

TO_TOM = "Send 80 dollars to Tom Baker in Colombia"
READ_BACK = "Please confirm: send $80 to Tom Baker in Colombia, the fee is $1.05"

REMARKS = {
    "He's my brother.": "", "He's a friend from university.": "", "I know him well.": "", "My sister Maria told me about you.": "", "I'm calling from Germany.": "", "He used to live in Panama.": "", "He paid for my ticket.": "",
    "I've known him since 1998.": "", "Last time it was 200 dollars.": "", "I owe him for the hotel in Paris.": "", "He's 45 years old.": "", "It's not a loan.": "", "I'm at work, so I have to whisper.": "",
    "It's for his rent.": OF_COURSE, "It's for the school fees.": OF_COURSE, "It's a lot of money for me.": CAREFUL, "It's private.": QUITE_ALL_RIGHT, "I'd rather not say why.": QUITE_ALL_RIGHT, "I don't have much time.": BE_QUICK,
    "No rush.": THANK_YOU, "Take your time.": THANK_YOU, "Lovely weather today.": YOUR_WORD, "You sound nice.": KIND_WORDS, "Is this call recorded?": RECORDED, "Did you get that?": I_DID, "Leo, be quiet!": NO_TROUBLE,
    "Sorry, that was my son Leo.": NO_TROUBLE, "B as in Bravo.": GOT_THAT, "I'm worried.": NO_WORRY, "I'm furious.": KEEP_IT_SHORT, "I'm sick.": SORRY_TO_HEAR, "I'm lost.": STEP_BY_STEP, "I hope this isn't a scam.": SIMULATED,
}


@pytest.mark.parametrize("remark, says", REMARKS.items())
def test_he_reacts_and_goes_on(remark, says):
    """Before he knows who it is, and at the read-back. What they want stays as it was."""
    said, sent = _call(TO_TOM, remark, "CUST-1001, 4412", "yes", known=False)
    assert said[1].startswith(says or (I_SEE, ALL_RIGHT_THEN)), said[1]
    assert "customer ID" in said[1] and READ_BACK in said[2] and sent == [("dollars", 80.0, "", "Tom Baker")]
    said, sent = _call(TO_TOM, remark, "yes")
    assert said[2].startswith(says or (I_SEE, ALL_RIGHT_THEN)) or says and "clear yes" in said[2], said[2]
    assert READ_BACK in said[2] and sent == [("dollars", 80.0, "", "Tom Baker")]


@pytest.mark.parametrize("line, before, at_the_read_back", [
    ("What do you need that for?", WHY_AN_ID, WHY_READ_BACK), ("Is that a problem?", NOT_UNTIL, ALL_SET), ("That's possible, isn't it?", NOT_UNTIL, ALL_SET), ("It's urgent.", BE_QUICK, JUST_SAY_YES), ("Tom, not Tim.", WHAT_I_HAVE, "That's right."),
])
def test_the_answer_depends_on_where_they_are(line, before, at_the_read_back):
    """"Is that a problem?" about an amount is for the account to say, so nobody hears it before the ID."""
    assert _call(TO_TOM, line, known=False)[0][-1].startswith(before)
    said, sent = _call(TO_TOM, line)
    assert said[-1].startswith(at_the_read_back) and READ_BACK in said[-1] and not sent


@pytest.mark.parametrize("line", ["OK.", "Right.", "Great.", "Sure, fine."])
def test_ok_isnt_answered_with_the_same_words(line):
    said = _call("Hello?", line, known=False)[0]
    assert ASK_ID in said[0] and said[1] == READY_FOR_ID


def test_no_two_remarks_in_a_row_get_the_same_answer():
    said = _call(TO_TOM, "He's my brother.", "He lives in Bogota.", "I know him well.", "It's for his rent.", known=False)[0]
    assert all(one != other for one, other in zip(said, said[1:])), said


# "Hello, Outrageous."
@pytest.mark.parametrize("line", [
    "This is outrageous.", "This is unacceptable.", "This is bullshit.", "This is robbery.", "This is theft.", "This is important.", "This is personal.", "I'm furious.", "I'm speechless.", "I'm Catholic.", "I'm Indian.", "I'm pregnant.",
    "This is crap.", "This is bloody ridiculous.", "It's bullshit.",
])
def test_a_mood_is_no_name(line):
    assert not callers_name([line]) and "Hello, " not in _call(line, known=False)[0][0] and NOT_FOLLOWED not in _call(line, known=False)[0][0]


@pytest.mark.parametrize("line, name", [("I'm Alex", "Alex"), ("im martin and my id is 1001", "Martin"), ("This is Zbigniew.", "Zbigniew"), ("my name is zbigniew", "Zbigniew"), ("I'm Dominic", "Dominic"), ("this is Priya", "Priya"), ("I'm Mrs Alvarez", "Mrs Alvarez")])
def test_and_a_name_still_is_one(line, name):
    assert callers_name([line]) == name


@pytest.mark.parametrize("line", ["Taxi?", "Pizza?", "Help desk?"])
def test_the_wrong_number(line):
    assert _call(line, known=False)[0][0].startswith(THIS_DESK)


@pytest.mark.parametrize("line", ["I want to send money", "Send 50 dollars to Maria", "what's my balance?", "Panama", "yes", "no", "Maria Gonzalez", "cancel it", ""])
def test_a_request_is_no_remark(line):
    assert not chat.reaction(line)


@pytest.mark.parametrize("place, named", [("Estonia", "Estonia"), ("the UAE", "the UAE"), ("Niger", "Niger"), ("Papua New Guinea", "Papua New Guinea"), ("Malta", "Malta"), ("Burkina Faso", "Burkina Faso")])
def test_he_knows_a_country_when_he_hears_one(place, named):
    """"Which country is it going to?", to somebody who had just said so."""
    assert _call(f"Send 100 dollars to Tom Baker in {place}")[0][-1].startswith(f"I'm sorry, we don't send to {named}.")
    assert "Tom Holland in India" in _call("Send 100 dollars to Tom Holland in India")[0][-1]
