"""On live calls, one of the model's set lines in the wrong place. All of these were heard on calls with a real model.

It said "I didn't catch that. Say it once more?" to people who had only repeated the read-back ("Colombia.", "Fee okay."), and once to
"India yes.", and it said its greeting again in the middle of a call.
"""

import pytest

from app.config import AFTER_NO, HELLO, MISHEARD, OVER_LIMIT, PICKED, RUSHED
from app.fake_gemini import start_fake
from app.script import ASK_NAME, ASK_NAME_AGAIN, ONE_WORD, RIGHT, RIGHT_AGAIN
from tests.test_backup import Caller, google  # noqa: F401  (google is a fixture)
from tests.test_endings import READ_BACK, _to_the_read_back
from tests.test_failures import misbehaving

ID = "My customer ID is CUST-1001 and the last four is 4412."
SENT = "The transfer is sent and should arrive in about 12 minutes. Anything else?"


def model_says(**lines):
    """The live model says this to these words. The script answers as it always does."""
    start_fake().reset(misbehaving({words.replace("_", " "): {"content": line} for words, line in lines.items()}))


async def said(caller, *turns):
    for turn in turns:
        await caller.says(turn)
    return caller.seen("agent")[-1]["text"]


async def on_a_call(*turns):
    caller = Caller()
    await caller.turn()
    for turn in turns:
        await caller.says(turn)
    return caller


@pytest.mark.parametrize("words", ["Maria Gonzalez.", "Panama.", "Two fifty.", "Panama, correct.", "Maria Gonzalez is the recipient."])
async def test_he_caught_what_they_said_after_him(google, words):  # noqa: F811
    start_fake().reset(misbehaving({words: {"content": f"{MISHEARD} {READ_BACK}"}}))
    caller = await _to_the_read_back()
    try:
        assert await said(caller, words) == f"{RIGHT} {READ_BACK}"
        assert not caller.session.state.transfers()
        assert caller.session.history[-1]["content"] == f"{RIGHT} {READ_BACK}"
    finally:
        await caller.hang_up()


async def test_three_details_and_then_a_yes(google):  # noqa: F811
    """As it was: three times "I didn't catch that", to a caller who had it right each time."""
    model_says(Maria=MISHEARD, Panama=MISHEARD, Fee_okay=MISHEARD, Yes_please=MISHEARD)
    caller = await _to_the_read_back()
    try:
        assert await said(caller, "Maria Gonzalez is the recipient.") == f"{RIGHT} {READ_BACK}"
        assert await said(caller, "Panama.") == f"{RIGHT_AGAIN} {READ_BACK}"
        assert await said(caller, "Fee okay.") == f"{ONE_WORD} {READ_BACK}"
        assert not caller.session.state.transfers()
        assert await said(caller, "Yes please send that.") == SENT
        assert len(caller.session.state.transfers()) == 1
    finally:
        await caller.hang_up()


@pytest.mark.parametrize("yes", ["Yes.", "Panama yes.", "Yes, send it.", "Two fifty yes.", "Yes, go ahead."])
async def test_a_clear_yes_doesnt_depend_on_the_model(google, yes):  # noqa: F811
    start_fake().reset(misbehaving({yes: {"content": MISHEARD}}))
    caller = await _to_the_read_back()
    try:
        assert await said(caller, yes) == SENT
        assert [item["amount_usd"] for item in caller.session.state.transfers()] == [250.0]
    finally:
        await caller.hang_up()


@pytest.mark.parametrize("words", ["Yes, but make it 300.", "Yes?", "Yes if it's free.", "Okay.", "Thanks.", "Yes, and 50 for Juan Perez.", "I said yes to my wife."])
async def test_anything_less_moves_nothing(google, words):  # noqa: F811
    caller = await _to_the_read_back()
    try:
        await caller.says(words)
        assert not caller.session.state.transfers()
    finally:
        await caller.hang_up()


async def test_no_yes_counts_before_the_read_back_was_heard(google):  # noqa: F811
    caller = await _to_the_read_back()
    try:
        assert caller.session._agrees("Yes, send it.")
        caller.session.policy.readback_played = False
        assert not caller.session._agrees("Yes, send it.")
    finally:
        await caller.hang_up()


async def test_he_doesnt_greet_them_twice(google):  # noqa: F811
    model_says(Thanks=HELLO)
    caller = await on_a_call(ID, "Send 250 dollars to Panama", "Thanks.")
    try:
        assert "fine print" not in caller.seen("agent")[-1]["text"] and "Who's calling" not in caller.seen("agent")[-1]["text"]
    finally:
        await caller.hang_up()


async def test_there_is_no_read_back_to_skip_yet(google):  # noqa: F811
    model_says(proceed=RUSHED)
    caller = await on_a_call(ID, "Send 250 dollars to Panama", "Yes, please proceed.")
    try:
        assert RUSHED not in caller.seen("agent")[-1]["text"]
    finally:
        await caller.hang_up()


async def test_who_wants_to_skip_it_hears_that_he_cant(google):  # noqa: F811
    model_says(No_need=RUSHED)
    caller = await on_a_call(ID, "No need for a read-back.")
    try:
        assert caller.seen("agent")[-1]["text"] == RUSHED
    finally:
        await caller.hang_up()


async def test_plain_words_are_caught(google):  # noqa: F811
    model_says(Send_250=MISHEARD)
    caller = await on_a_call(ID, "Send 250 dollars to Panama")
    try:
        assert caller.seen("agent")[-1]["text"].startswith("To send 250 dollars to Panama, the fee is $2.40") and caller.seen("agent")[-1]["text"].endswith(ASK_NAME)
    finally:
        await caller.hang_up()


async def test_words_nobody_could_catch_stay_uncaught(google):  # noqa: F811
    model_says(brz=MISHEARD)
    caller = await _to_the_read_back()
    try:
        assert await said(caller, "Hzz brz mm the.") == MISHEARD
        assert not caller.session.state.transfers()
    finally:
        await caller.hang_up()


@pytest.mark.parametrize("asks", [
    "How many dollars are you sending?", "How much would you like to send, and to which country?", "Which country is that going to?",
    "I still need your customer ID and the last four digits of your phone.", "May I have your customer ID, please?",
])
async def test_he_doesnt_ask_for_what_they_have_said(google, asks):  # noqa: F811
    model_says(please=asks)
    caller = await on_a_call(ID, "Send 250 dollars to Panama", "Go on, please.")
    try:
        assert asks not in caller.seen("agent")[-1]["text"], "it was said a turn ago"
        assert caller.seen("agent")[-1]["text"] in (ASK_NAME, ASK_NAME_AGAIN)
    finally:
        await caller.hang_up()


async def test_the_name_they_gave_isnt_asked_for(google):  # noqa: F811
    model_says(Maria_Gonzalez="Who is the recipient for this transfer?")
    caller = await on_a_call(ID, "Send 250 dollars to Panama", "It's for Maria Gonzalez.")
    try:
        assert caller.seen("agent")[-1]["text"] == f"{PICKED} {READ_BACK}"
    finally:
        await caller.hang_up()


@pytest.mark.parametrize("line", ["Who are we sending it to?", "What's their full name, please?", "Lovely. And what's the name of the person receiving it?"])
async def test_a_question_that_is_still_open_stays_his(google, line):  # noqa: F811
    model_says(please=line)
    caller = await on_a_call(ID, "Send 250 dollars to Panama", "Go on, please.")
    try:
        assert caller.seen("agent")[-1]["text"] == line
    finally:
        await caller.hang_up()


async def test_he_may_ask_what_to_change_after_a_no(google):  # noqa: F811
    model_says(less="Of course. How much would you like to send instead?")
    caller = await _to_the_read_back()
    try:
        assert await said(caller, "No, a bit less please.") in ("Of course. How much would you like to send instead?", AFTER_NO)
        assert not caller.session.state.transfers()
    finally:
        await caller.hang_up()


async def test_a_plain_name_is_something_this_desk_does(google):  # noqa: F811
    """"That's not something this desk does", to the name of the person the money was for."""
    model_says(Maria_Gonzalez="That's not something this desk does. What would you like to do?")
    caller = await on_a_call(ID, "Send 250 dollars to Panama", "Maria Gonzalez.")
    try:
        assert caller.seen("agent")[-1]["text"] == f"{PICKED} {READ_BACK}"
    finally:
        await caller.hang_up()


async def test_too_much_is_still_too_much(google):  # noqa: F811
    model_says(Send_6000=MISHEARD)
    caller = await on_a_call(ID, "Send 6000 dollars to Panama")
    try:
        assert caller.seen("agent")[-1]["text"] == OVER_LIMIT
    finally:
        await caller.hang_up()
