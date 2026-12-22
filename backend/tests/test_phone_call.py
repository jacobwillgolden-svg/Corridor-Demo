"""What went wrong on the first live call from a phone, 2026-12-20: "my sister" became a saved contact, USDT became dollars,
and his own voice from the speaker cut him off."""

import asyncio

import pytest

from app.calls import NO_NAME, NOT_DOLLARS, drop_call, register_call, run_payment_tool
from tests.test_backup import Caller, google  # noqa: F401
from tests.test_noise import ID, SOUND, _misheard, hears  # noqa: F401

DOLLARS = {"kind": "send_dollars", "destination": "Panama", "amount_usd": 200}
COINS = {"kind": "send_coin", "coin": "USDT", "coin_amount": 100}
MARIA = "Maria Gonzalez"


def test_changing_sisters_requires_a_separate_yes_before_the_readback():
    from app.calls import last_word

    call = register_call("sisters")

    def run(name, **args):
        return run_payment_tool("sisters", name, args)

    try:
        call.record_caller("customer 1001 phone 4412")
        run("verify_caller", customer_id="CUST-1001", phone_last4="4412")
        call.record_caller("Send $1600 to my sister in Israel.")
        quote = run("get_quote", destination="Israel", amount_usd=1600)
        call.record_caller("Amanda.")
        first = run("prepare_transfer", quote_id=quote["quote_id"], recipient_name="Amanda")
        call.policy.record_agent_speech(first["readback"])
        call.policy.mark_readback_played()
        call.record_caller("Okay, send it.")
        assert run("confirm_transfer", transfer_id=first["transfer_id"])["allowed"]

        call.record_caller("$100 of USDT also?")
        quote = run("get_quote", kind="send_coin", coin="USDT", amount_usd=100)
        call.record_caller("Also for my sister.")
        stale = run("prepare_transfer", quote_id=quote["quote_id"], recipient_name="Amanda")
        assert not stale["allowed"] and stale["reason"] == NO_NAME
        prompt = last_word("prepare_transfer", stale)
        assert prompt == "Please say your sister's name again for this transfer."
        call.policy.record_agent_speech(prompt)
        call.record_caller("Maria Gonzalez.")
        for answer in ("No.", "Yes."):
            check = run("prepare_transfer", quote_id=quote["quote_id"], recipient_name=MARIA)
            assert not check["allowed"] and call.policy.prepared is None
            question = last_word("prepare_transfer", check)
            assert question == "Is Maria a different person from Amanda?"
            call.guard.new_turn()
            assert call.guard.say(question)[1] is None and call.guard.end()[1] is None
            call.policy.record_agent_speech(question)
            call.record_caller(answer)
        second = run("prepare_transfer", quote_id=quote["quote_id"], recipient_name=MARIA)
        assert MARIA in second["readback"]
        call.policy.record_agent_speech(second["readback"])
        call.policy.mark_readback_played()
        assert not run("confirm_transfer", transfer_id=second["transfer_id"])["allowed"]
        call.record_caller("Yes.")
        assert run("confirm_transfer", transfer_id=second["transfer_id"])["allowed"]
    finally:
        drop_call(call)


def _asks_for(quote, name, *turns):
    """The reason of the first refusal, or "" when it was read back. A turn in a pair is his question and their answer."""
    call = register_call("phone")
    try:
        call.record_caller("customer 1001 phone 4412")
        run_payment_tool("phone", "verify_caller", {"customer_id": "CUST-1001", "phone_last4": "4412"})
        for turn in turns:
            if isinstance(turn, tuple):
                call.policy.record_agent_speech(turn[0])
                turn = turn[1]
            call.record_caller(turn)
        quoted = run_payment_tool("phone", "get_quote", quote)
        if not quoted["allowed"]:
            return quoted["reason"]
        prepared = run_payment_tool("phone", "prepare_transfer", {"quote_id": quoted["quote_id"], "recipient_name": name})
        return "" if prepared["allowed"] else prepared["reason"]
    finally:
        drop_call(call)


@pytest.mark.parametrize("quote, name, turns", [
    (DOLLARS, MARIA, ["I want to send 200 to my sister in Panama."]),
    (COINS, MARIA, ["I want to send 100 USDT to my sister in Panama."]),
    (DOLLARS, MARIA, ["Send 200 dollars to Panama."]),
    (DOLLARS, MARIA, ["Send 200 dollars to Panama.", ("Who is it for?", "My sister.")]),
    (DOLLARS, MARIA, ["Send 200 dollars to Panama.", ("Is it for Maria Gonzalez?", "No, for my sister.")]),
    (DOLLARS, "Maria Lopez", ["Send 200 dollars to Maria in Panama."]),
    (DOLLARS, MARIA, ["Is Maria Gonzalez saved?", "Send 200 dollars to my brother in Panama."]),
])
def test_he_never_makes_up_who_its_for(quote, name, turns):
    assert _asks_for(quote, name, *turns) == NO_NAME


@pytest.mark.parametrize("quote, name, turns", [
    (DOLLARS, "Dana Cohen", ["I want to send 200 to my sister in Panama.", ("What's her name?", "Dana Cohen.")]),
    (DOLLARS, "Dana Cohen", ["Send 200 dollars to my sister Dana Cohen in Panama."]),
    (DOLLARS, MARIA, ["Send 200 dollars to Maria in Panama."]),
    (DOLLARS, MARIA, ["Send 200 dollars to Maria in Panama.", "My wife and I decided it."]),
    (COINS, MARIA, ["Send 100 USDT to maria."]),
    (DOLLARS, MARIA, ["Send 200 dollars to Maria Gonzales in Panama. She's my sister."]),
    (DOLLARS, MARIA, ["Send 200 dollars to Panama.", ("Is it for Maria Gonzalez?", "Yes, that's her.")]),
    (DOLLARS, "Maria Lopez", ["Send 200 dollars to M A R I A Lopez in Panama."]),
])
def test_a_name_the_caller_gave_counts(quote, name, turns):
    assert _asks_for(quote, name, *turns) == ""


@pytest.mark.parametrize("turns, reason", [
    (["Send 200 USDT to Maria in Panama."], NOT_DOLLARS),
    (["Send two hundred tether to Maria in Panama."], NOT_DOLLARS),
    (["Send 200 USDT to Maria in Panama.", "No, 200 dollars."], ""),
    (["Send 200 USDT to Maria in Panama.", ("Would you like to send dollars instead?", "Yes please.")], ""),
    (["How much is 1 bitcoin?", "Send 200 dollars to Maria in Panama."], ""),
])
def test_coins_dont_turn_into_dollars(turns, reason):
    assert _asks_for(DOLLARS, MARIA, *turns) == reason


def test_coins_go_to_somebody_new_at_an_address_made_for_them():
    """The caller's sister isn't a saved contact, and nobody reads an address out loud, so code makes one up."""
    from tests.test_corrections import _call

    said, sent = _call("send 50 USDT to my sister in Panama", "Dana Cohen", "yes, send it", "send 20 USDT to Dana", "yes", "who are my contacts?")
    assert sent == [("send_coin", 50, "USDT", "Dana Cohen"), ("send_coin", 20, "USDT", "Dana Cohen")]
    assert "send 50 USDT, worth $50, plus a $1 network fee, to Dana Cohen, at a new USDT address on the Tron network." in said[2]
    assert "Dana Cohen's saved USDT address" in said[4]
    assert "Dana Cohen" in said[-1]


def test_a_new_address_is_random_and_only_its_end_exists():
    from app import coins, shown

    made = {coins.made_up_address() for _ in range(200)}
    assert len(made) > 190 and all(len(end) == 4 for end in made)
    call = register_call("phone")
    try:
        call.record_caller("customer 1001 phone 4412, send 50 USDT to Dana Cohen")
        run_payment_tool("phone", "verify_caller", {"customer_id": "CUST-1001", "phone_last4": "4412"})
        quote = run_payment_tool("phone", "get_quote", {"kind": "send_coin", "coin": "USDT", "coin_amount": 50})
        ask = {"quote_id": quote["quote_id"], "recipient_name": "Dana Cohen"}
        first, again = (shown.step("prepare_transfer", run_payment_tool("phone", "prepare_transfer", ask))["result"] for _ in range(2))
        assert first["new_address"] and first["address_end"] == again["address_end"], "the same one until it's sent"
        assert "Dana Cohen" not in str(call.policy.crm.contacts("CUST-1001")), "kept only once it's sent"
    finally:
        drop_call(call)
