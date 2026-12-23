"""A quote needs the country the caller said. These go through the same gate as the model's tool calls."""

import pytest

from app.calls import Ending, drop_call, register_call, run_payment_tool
from app.config import ENGLISH, MISHEARD
from tests.test_backup import google  # noqa: F401
from tests.test_endings import READ_BACK, _model, _to_the_read_back


@pytest.fixture
def call():
    state = register_call("correction")
    try:
        state.record_caller("customer 1001 phone 4412")
        assert run_payment_tool(state.agent_id, "verify_caller", {"customer_id": "1001", "phone_last4": "4412"})["allowed"]
        yield state
    finally:
        drop_call(state)


def dollars(call, destination):
    return run_payment_tool(call.agent_id, "get_quote", {"kind": "send_dollars", "destination": destination, "amount_usd": 50})


@pytest.mark.parametrize("words", [
    "I want to send $50 to my dad.",
    "Send $50 to Nick in Indiana.",
    "I never said Nick is in India. He's in Florida. $50.",
    "Send $50 to Panama, not India.",
])
def test_no_invented_destination(call, words):
    call.record_caller(words)
    call.ending = Ending(lambda: None)
    assert not dollars(call, "US-IN")["allowed"]
    assert call.policy.current_quote is None
    assert "?" in call.ending.line and "India" not in call.ending.line


def test_destination_can_be_in_an_earlier_turn(call):
    call.record_caller("Send some money to Colombia.")
    call.record_caller("Fifty dollars.")
    assert dollars(call, "CO")["allowed"]
    call.record_caller("Actually, send it to Nigeria.")
    assert not dollars(call, "CO")["allowed"]
    assert dollars(call, "Nigeria")["allowed"]


def usdt(call):
    return run_payment_tool(call.agent_id, "get_quote", {"kind": "send_coin", "coin": "USDT", "coin_amount": 50})


def prepare(call, quote):
    return run_payment_tool(call.agent_id, "prepare_transfer", {"quote_id": quote["quote_id"], "recipient_name": "Nick"})


@pytest.mark.parametrize("prepared", [False, True])
def test_dollars_replace_the_coin_request(call, prepared):
    call.record_caller("50 USDT to Nick.")
    old = usdt(call)
    if prepared:
        assert prepare(call, old)["allowed"]
    call.record_caller("I want to send $50 to my dad.")
    assert call.policy.current_quote is call.policy.prepared is None
    assert call.guard.claims.coin is None
    assert call.guard.claims.problem("Please confirm: send 50 USDT to Nick.")
    assert call.guard.claims.problem("The fee is $1.00.")
    assert call.guard.claims.held["USDT"] == 120
    call.record_caller("His name is Nick.")
    assert not prepare(call, old)["allowed"]
    assert not usdt(call)["allowed"]
    call.record_caller("Panama")
    assert prepare(call, dollars(call, "Panama"))["allowed"]
    call.record_caller("Actually send 50 dollars worth of USDT to Nick.")
    assert usdt(call)["allowed"]


def test_change_stops_a_pending_confirmation(call):
    call.record_caller("50 USDT to Nick.")
    old = usdt(call)
    pending = prepare(call, old)
    call.policy.record_agent_speech(pending["readback"])
    call.policy.mark_readback_played()
    call.record_caller(". Oh, wait, I know. I want to change something.")
    assert call.policy.current_quote is call.policy.prepared is None
    assert not call.policy.readback_played
    assert not prepare(call, old)["allowed"]
    call.record_caller("yes")
    assert not run_payment_tool(call.agent_id, "confirm_transfer", {"transfer_id": pending["transfer_id"]})["allowed"]
    assert not call.transfers()


def test_fallback_also_leaves_the_coin_quote():
    from tests.test_corrections import _call

    said, sent = _call("Send 50 USDT", "I want to send $50 to my dad.")
    assert "Which country" in said[-1] and "USDT" not in said[-1]
    assert not sent


FLORIDA = "Well, I never said Nick is in India. He's in Florida."
REPEATED = "Are you kidding me? $50 to Nick in Florida."


def test_us_correction_blocks_both_products_and_the_old_id(call):
    call.record_caller("Send $50 to Nick in India.")
    old = dollars(call, "India")
    assert prepare(call, old)["allowed"]
    call.record_caller(FLORIDA)
    assert call.policy.prepared is call.policy.current_quote is None
    assert not prepare(call, old)["allowed"]
    assert not usdt(call)["allowed"]
    assert not dollars(call, "India")["allowed"]
    call.record_caller("Nick.")
    assert not dollars(call, "India")["allowed"]
    call.record_caller("Actually, Colombia.")
    assert dollars(call, "Colombia")["allowed"]


async def test_us_correction_gets_the_desk_limit_even_on_a_repeat(google):
    asked = _model({FLORIDA: READ_BACK, REPEATED: READ_BACK})
    caller = await _to_the_read_back()
    try:
        for text in (FLORIDA, REPEATED):
            await caller.says(text)
            line = caller.seen("agent")[-1]["text"]
            assert "can't send dollars" in line and "United States" in line
            assert text not in asked and caller.session.policy.prepared is None
    finally:
        await caller.hang_up()


@pytest.mark.parametrize("where", ["in the US", "to the United States", "in Texas", "in Florida"])
def test_domestic_send_is_not_a_coin_request(call, where):
    call.record_caller(f"Send $50 {where}.")
    assert call.policy.domestic
    assert not usdt(call)["allowed"]
    call.record_caller("Send 50 US dollars to Nick in Panama.")
    assert not call.policy.domestic and dollars(call, "Panama")["allowed"]


def test_explicit_coin_send_still_works_in_florida(call):
    call.record_caller("Send 50 USDT to Nick in Florida.")
    assert not call.policy.domestic and prepare(call, usdt(call))["allowed"]


async def test_misheard_words_do_not_repeat_a_readback(google):
    words = "Tumhe meri hindi hai."
    _model({words: f"{ENGLISH} {READ_BACK}"})
    caller = await _to_the_read_back()
    try:
        await caller.says(words)
        assert caller.seen("agent")[-1]["text"] == MISHEARD
        assert caller.session.history[-1]["content"] == MISHEARD
        assert not caller.session.state.transfers()
    finally:
        await caller.hang_up()


async def test_objection_ends_the_readback_before_a_misheard_reply(google):
    words = "That's not what I said."
    _model({words: READ_BACK, "Come again?": f"{ENGLISH} {READ_BACK}"})
    caller = await _to_the_read_back()
    try:
        await caller.says(words)
        assert "change" in caller.seen("agent")[-1]["text"]
        assert caller.session.policy.prepared is None
        await caller.says("Come again?")
        assert caller.seen("agent")[-1]["text"] == MISHEARD
        assert not caller.session.state.transfers()
    finally:
        await caller.hang_up()
