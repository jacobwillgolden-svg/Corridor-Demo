"""The caller takes something back, or says it another way. He keeps what still holds, and never goes on with what doesn't."""

import pytest

from app import coins
from app.calls import NO_DESTINATION, NOT_COINS, Ending, drop_call, register_call, run_payment_tool
from app.config import AFTER_NO, WHICH_COUNTRY
from app.script import ALL_RIGHT, ANYTHING_ELSE, ASK_AMOUNT, ASK_WHERE, NO_DOMESTIC, NOTHING_MORE_GOES, SENT_ALREADY, SWAPPED_ALREADY
from app.seed import UNSUPPORTED
from tests.test_backup import Caller, google  # noqa: F401  (google is a fixture)
from tests.test_corrections import _call
from tests.test_endings import READ_BACK, _model, _to_the_read_back
from tests.test_failures import _call as tool_call

PANAMA = "Send 50 dollars to Maria Gonzalez in Panama"
USDT = "Send 50 USDT to Maria Gonzalez"
FLORIDA = "Send 50 dollars to Nick Adams in Florida"
TO_MARIA = "send $50 to Maria Gonzalez in Panama"


@pytest.mark.parametrize("turns, line", [
    # A person named like a state or a city, and where the caller is.
    (("Send 100 dollars to Panama", "Virginia Lopez"), "send $100 to Virginia Lopez in Panama"),
    (("Send 100 dollars to France", "Juan Paris"), "send $100 to Juan Paris in France"),
    (("Send 100 dollars to Sydney Smith in Australia",), "to Sydney Smith in Australia"),
    (("Send 100 dollars to America Ferrera", "Colombia"), "send $100 to America Ferrera in Colombia"),
    (("Send 100 dollars to America Ferrera",), ASK_WHERE),
    (("Send 100 dollars to Paris", "I mean Paris, Texas"), NO_DOMESTIC),
    (("Send $50 to my dad in Colombia. I'm in Florida.",), "To send 50 dollars to Colombia"),
    ((PANAMA, "I live in Texas, does that matter?"), TO_MARIA),
    ((PANAMA, "She used to live in New York"), TO_MARIA),
    # Another way to say the country.
    (("Send 100 dollars to London", "John Smith"), "send $100 to John Smith in the United Kingdom"),
    (("Send 100 dollars to my sister in Medellin",), "To send 100 dollars to Colombia"),
    (("Send 100 to indea for Priya Shah",), "send $100 to Priya Shah in India"),
    (("Panama or Colombia",), "Panama or Colombia?"),
    (("Send 100 dollars", "London or Paris"), "United Kingdom or France?"),
    # Taken back at the read-back.
    ((PANAMA, "That's wrong"), AFTER_NO),
    ((PANAMA, "That's wrong", "make it 80"), "send $80 to Maria Gonzalez in Panama"),
    ((PANAMA, "That's wrong", "the name", "Juan Perez"), "send $50 to Juan Perez in Panama"),
    ((PANAMA, "That's not what I said", "nothing, it's fine"), TO_MARIA),
    ((PANAMA, "You misheard me, I said Colombia"), "send $50 to Maria Gonzalez in Colombia"),
    ((PANAMA, "Scratch that, 40 dollars to Juan Perez in Colombia"), "send $40 to Juan Perez in Colombia"),
    ((PANAMA, "Let's start over", "Make it 80"), ASK_WHERE),
    ((PANAMA, "Not Panama"), ASK_WHERE),
    ((PANAMA, "I never said Panama!", "Colombia"), "send $50 to Maria Gonzalez in Colombia"),
    # Too late.
    ((PANAMA, "yes", "That's wrong!"), SENT_ALREADY),
    ((PANAMA, "yes", "I changed my mind"), SENT_ALREADY),
    (("Buy 100 dollars of bitcoin", "yes", "That's wrong"), SWAPPED_ALREADY),
    ((PANAMA, "yes", "No, don't send it."), SENT_ALREADY),
    ((PANAMA, "yes", "I don't want to send it"), SENT_ALREADY),
    ((PANAMA, "yes", "No, don't send anything else."), NOTHING_MORE_GOES),
    ((PANAMA, "yes", "Don't send it again"), NOTHING_MORE_GOES),
    ((PANAMA, "yes", "Don't send it a second time"), NOTHING_MORE_GOES),
    ((PANAMA, "yes", "Send 90 dollars to Priya Shah.", "No, don't send it."), NOTHING_MORE_GOES),  # He had asked for the country.
    (("Buy 100 dollars of bitcoin", "yes", "Send money to Priya Shah.", "I don't want to send it."), NOTHING_MORE_GOES),
    (("Buy 100 dollars of bitcoin", "yes", "No, don't send anything."), NOTHING_MORE_GOES),
    # Something else was sent, and this one still waits for a yes.
    ((PANAMA, "yes", "Buy 100 dollars of bitcoin", "Make it 300 dollars."), "swap $300 for 0.003 bitcoin"),
    ((PANAMA, "yes", "Send 50 USDT to Maria", "Make it 80 instead"), "send 80 USDT"),
    ((PANAMA, "yes", "Send 90 dollars to Priya Shah in India", "No, don't send it."), ALL_RIGHT),
    ((PANAMA, "yes", "Buy 100 dollars of bitcoin", "Forget it."), ALL_RIGHT),
    ((PANAMA, "yes", "Yes, one more time please."), "Yes, it's sent, and only once: 50 dollars to Maria Gonzalez in Panama"),
    ((PANAMA, "yes", PANAMA, "yes", "Did you send it twice?"), "Yes, it's sent, twice: 50 dollars to Maria Gonzalez in Panama"),
    ((PANAMA, "yes", PANAMA, "yes", "Yes, one more time."), "Yes, it's sent, twice: 50 dollars to Maria Gonzalez in Panama"),
    (("Send 50 USDC to Maria Gonzalez", "yes", "Yes, one more time please."), "Yes, it's sent, and only once."),
    (("Buy 100 dollars of bitcoin", "yes", "Yes, one more time please."), "Yes, it's done, and only once."),
    ((PANAMA, "yes", "Send money to Priya Shah", "Yes, one more time please."), "Which country should I send it to?"),
    ((PANAMA, "yes", "Send 20 to Juan Perez in Colombia", "yes", "Did you send it twice?"), "Yes, it's sent, and only once: 20 dollars to Juan Perez in Colombia"),
    ((PANAMA, "yes", "Do it again."), "This would be a second one. Please confirm: send $50 to Maria Gonzalez in Panama"),
    ((PANAMA, "yes", "Send it again, please."), "This would be a second one. Please confirm: send $50 to Maria Gonzalez in Panama"),
    ((PANAMA, "yes", "do the same again"), "This would be a second one. Please confirm: send $50 to Maria Gonzalez in Panama"),
    ((PANAMA, "yes", "That's wrong. Send 20 to Juan Perez in Colombia"), "send $20 to Juan Perez in Colombia"),
    # Inside the United States.
    ((FLORIDA,), NO_DOMESTIC),
    ((FLORIDA, "yes"), ASK_WHERE),
    ((FLORIDA, "no"), ANYTHING_ELSE),
    ((FLORIDA, "Panama"), "send $50 to Nick Adams in Panama"),
    ((FLORIDA, "Texas then"), NO_DOMESTIC),
    # Dollars or coins.
    (("Send bitcoin", "50 dollars to Maria Gonzalez"), "send 0.0005 bitcoin, worth $50, to Maria Gonzalez"),
    ((USDT, "make it 60 dollars"), "send 60 USDT"),
    ((USDT, "That's wrong", "make it 80"), "send 80 USDT"),
    ((USDT, "no, dollars", "Panama"), TO_MARIA),
    ((USDT, "Send 250 to Panama", "Juan Perez"), "send $250 to Juan Perez in Panama"),
    (("Not bitcoin, dollars. 50 to Maria Gonzalez in Panama",), TO_MARIA),
    ((FLORIDA, "in USDT then"), "send 50 USDT"),
])
def test_the_script_keeps_what_still_holds(turns, line):
    said, _ = _call(*turns)
    assert line in said[-1]


@pytest.fixture
def call():
    state = register_call("changed")
    try:
        state.record_caller("customer 1001 phone 4412")
        assert run_payment_tool(state.agent_id, "verify_caller", {"customer_id": "1001", "phone_last4": "4412"})["allowed"]
        yield state
    finally:
        drop_call(state)


def dollars(call, destination, amount=50):
    return run_payment_tool(call.agent_id, "get_quote", {"kind": "send_dollars", "destination": destination, "amount_usd": amount})


def usdt(call):
    return run_payment_tool(call.agent_id, "get_quote", {"kind": "send_coin", "coin": "USDT", "coin_amount": 50})


def test_the_country_the_model_made_up(call):
    """Every wrong thing the model tried on that call, after the words it tried it on."""
    for turn in ("I want to send", "50 USDT.", "my bad", "No, I want to send them to my dad.", "Nick"):
        call.record_caller(turn)
    assert usdt(call)["allowed"]
    call.record_caller(". Oh, wait, I know. I want to change something.")
    assert call.policy.objection == "change" and call.policy.current_quote is None
    call.record_caller("I want to send $50 to my dad.")
    assert [dollars(call, "India")["reason"], usdt(call)["reason"]] == [NO_DESTINATION] * 2
    call.record_caller("I just told you his name is Nick.")
    assert [dollars(call, "India")["reason"], usdt(call)["reason"]] == [NO_DESTINATION] * 2
    for turn in ("Well, I never said Nick is in India. He's in Florida.", "Are you kidding me? $50 to Nick in Florida."):
        call.record_caller(turn)
        assert call.policy.domestic
        assert not dollars(call, "India")["allowed"] and not usdt(call)["allowed"]
    call.record_caller("Tumhe meri hindi hai.")
    assert not call.policy.domestic
    assert not dollars(call, "India")["allowed"] and not usdt(call)["allowed"]
    assert not call.transfers()


def test_a_country_we_do_not_serve_gets_the_list_and_not_the_question(call):
    call.record_caller("Send 50 dollars to Mexico.")
    call.ending = Ending(lambda: None)
    assert dollars(call, "Mexico")["reason"] == UNSUPPORTED
    assert not call.ending.line
    assert dollars(call, "Panama")["reason"] == NO_DESTINATION
    assert call.ending.line == WHICH_COUNTRY


def test_coins_for_a_dollar_request_lead_back_to_dollars(call):
    call.record_caller("Send 50 dollars to Colombia.")
    call.ending = Ending(lambda: None)
    assert usdt(call)["reason"] == NOT_COINS
    assert not call.ending.line, "the country is known, so the model goes on to a dollar quote"
    assert dollars(call, "Colombia")["allowed"]


@pytest.mark.parametrize("said, asked_for", [
    ("Send it to London.", "London"), ("Send it to London.", "United Kingdom"), ("Send it to London.", "US-GB"), ("To Isreal.", "Israel"),
    ("She lives in Tel Aviv.", "Israel"), ("My brother in Seoul.", "South Korea"),
])
def test_the_model_may_quote_what_they_meant(call, said, asked_for):
    call.record_caller("I want to send 50 dollars.")
    call.record_caller(said)
    assert dollars(call, asked_for)["allowed"]
    assert not dollars(call, "Panama")["allowed"]


def test_a_yes_to_a_country_he_named_counts(call):
    call.record_caller("Send 50 dollars to my sister.")
    call.policy.record_agent_speech("Is she in Panama?")
    call.record_caller("Yes.")
    assert dollars(call, "Panama")["allowed"]


def test_a_second_transfer_does_not_borrow_the_country_of_the_first(call):
    call.record_caller("Send 50 dollars to Maria Gonzalez in Panama.")
    ready = run_payment_tool(call.agent_id, "prepare_transfer", {"quote_id": dollars(call, "Panama")["quote_id"], "recipient_name": "Maria Gonzalez"})
    call.policy.record_agent_speech(ready["readback"])
    call.policy.mark_readback_played()
    call.record_caller("Yes.")
    assert run_payment_tool(call.agent_id, "confirm_transfer", {"transfer_id": ready["transfer_id"]})["allowed"]
    call.record_caller("Now 20 dollars to Juan Perez.")
    assert not dollars(call, "Panama", 20)["allowed"]
    call.record_caller("The same place.")
    assert dollars(call, "Panama", 20)["allowed"]


@pytest.mark.parametrize("said, at_work, line, country, expected", [
    ("50 dollars", True, "How much? Dollars or coins, either works.", "", False),
    ("Send 50 dollars", True, "How much? Dollars or coins, either works.", "", False),
    ("make it 60 dollars", True, "", "", False),
    ("I want to send $50 to my dad.", True, "", "", True),
    ("no, in dollars", True, "", "", True),
    ("not USDT, dollars", True, "", "", True),
    ("Send 250 to Panama", True, "", "Panama", True),
    ("Send 250 to Panama", False, "", "Panama", True),
    ("50 dollars worth of USDT", False, "", "", False),
    ("What's the fee in dollars?", False, "", "", False),
])
def test_dollars_or_coins(said, at_work, line, country, expected):
    assert coins.dollar_send(said, at_work, line, country) is expected


async def test_what_is_sent_is_not_said_to_be_stopped(google):
    """"That's wrong!" after it was sent once got "Then nothing moves", and that isn't true."""
    _model({})
    caller = await _to_the_read_back()
    try:
        await caller.says("Yes, send it.")
        await caller.says("That's wrong!")
        assert caller.seen("agent")[-1]["text"] == SENT_ALREADY
        assert len(caller.session.state.transfers()) == 1
    finally:
        await caller.hang_up()


@pytest.mark.parametrize("words", ["That's not what I said.", "Cancel.", "No, don't send it.", "Forget it, please."])
async def test_the_page_puts_away_a_quote_that_was_taken_back(google, words):
    """After "Forget it" he said that it was cancelled, and the page still offered "Yes, send it"."""
    _model({})
    caller = await _to_the_read_back()
    try:
        assert not caller.seen("dropped")
        await caller.says(words)
        kinds = [event["type"] for event in caller.transport.events if isinstance(event, dict)]
        assert len(caller.seen("dropped")) == 1
        assert kinds.index("dropped") < len(kinds) - 1 - kinds[::-1].index("agent"), "before he answers"
        await caller.says("The amount.")
        assert len(caller.seen("dropped")) == 1
    finally:
        await caller.hang_up()


async def test_a_model_that_goes_on_with_the_old_quote_is_stopped(google):
    words = "Not Panama!"
    _model({words: {"tool_calls": [tool_call("get_quote", {"kind": "send_dollars", "destination": "Panama", "amount_usd": 250})]}})
    caller = await _to_the_read_back()
    try:
        await caller.says(words)
        assert caller.seen("agent")[-1]["text"] == WHICH_COUNTRY
        assert caller.session.policy.prepared is None
    finally:
        await caller.hang_up()


async def test_no_dollars_inside_the_us_then_another_country(google):
    _model({})
    caller = Caller()
    try:
        await caller.turn()
        await caller.says("My customer ID is CUST-1001 and the last four is 4412.")
        await caller.says("Send 250 dollars to Maria Gonzalez in Florida.")
        assert caller.seen("agent")[-1]["text"] in NO_DOMESTIC
        await caller.says("Send 250 dollars to Panama for Maria Gonzalez.")
        assert READ_BACK.endswith(caller.seen("agent")[-1]["text"].split("reliable. ")[-1])
    finally:
        await caller.hang_up()


def test_how_much_is_asked_again_only_when_it_is_missing():
    said, _ = _call("Send money to Texas", "Colombia")
    assert said[-1] == ASK_AMOUNT
