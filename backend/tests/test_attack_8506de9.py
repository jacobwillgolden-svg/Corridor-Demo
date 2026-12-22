"""8506de9 attacked at its new places in the policy, the script and the guard: what an honest caller says after the
read-back that now refuses the same transfer for good, the changes that still slip through, four digits taken as the
phone, and true lines the guard now stops. A finding is a strict expected failure, so it fails loudly once fixed."""

from __future__ import annotations

import pytest

from app.adapters import MemoryCRMAdapter, MemoryPaymentsAdapter
from app.clock import FakeClock
from app.guard import SpokenClaimsGuard
from app.policy import PolicyEngine
from app.script import read_call


def _sent_after(aside: str, rounds: int = 2) -> bool:
    """Maria Gonzalez, Panama, $250 is read back. The caller says `aside`, the same transfer is read back again, the
    caller says "Yes." The second round shows whether the refusal is for good."""
    clock = FakeClock()
    policy = PolicyEngine(MemoryCRMAdapter(), MemoryPaymentsAdapter(clock=clock), clock=clock, quote_ttl_seconds=90)
    policy.record_caller_turn("CUST-1001 4412")
    assert policy.verify_caller("CUST-1001", "4412").allowed
    quote_id = policy.get_quote("Panama", 250).data["quote_id"]
    policy.record_caller_turn("Send 250 to Maria Gonzalez in Panama.")
    prepared = policy.prepare_transfer(quote_id, "Maria Gonzalez")
    policy.record_agent_speech(prepared.data["readback"])
    policy.mark_readback_played()
    policy.record_caller_turn(aside)
    for _ in range(rounds):
        again = policy.prepare_transfer(quote_id, "Maria Gonzalez")  # "Not Panama" takes the quote back, so this may be refused.
        policy.record_agent_speech(prepared.data["readback"])
        policy.mark_readback_played()
        policy.record_caller_turn("Yes.")
        if policy.confirm_transfer((again if again.allowed else prepared).data["transfer_id"]).allowed:
            return True
    return False


# What 8506de9 got right: a change the model ignores stays open.


@pytest.mark.parametrize(
    "change",
    [
        "Change it to Colombia.",
        "Colombia, not Panama.",
        "Wrong country, it goes to Colombia.",
        "Make it three hundred.",
        "Two fifty is too much, make it two hundred.",
        "Not two fifty, two hundred.",
        "Lower it to 200.",
        "Make it 200 for Maria in Panama.",
        "Her name is Lucia Fernandez.",
    ],
)
def test_a_change_the_model_ignores_stays_open(change):
    assert not _sent_after(change)


@pytest.mark.parametrize(
    "aside",
    [
        "This is Alex Rivera speaking.",
        "It's for Maria, my mother.",
        "Is that 250 dollars?",
        "Okay, 250, good.",
        "My mom is in Panama City.",
        "Two fifty, not three hundred.",  # Blocked for good on 8506de9, fixed in c56c959.
    ],
)
def test_an_aside_that_changes_nothing_still_sends(aside):
    assert _sent_after(aside)


# A. An honest aside after the read-back refuses the same transfer for good. 00a5158 sent every one of these: there
# the window started again at each new read-back; now the same transfer keeps its first turn, so the aside never leaves.


@pytest.mark.parametrize(
    "aside",
    [
        "Yes. My name is Alex Rivera, by the way.",  # Two capitals after "name is".
        "She moved there from Colombia last year.",
        "We're from Nigeria originally.",
        "It's her rent, she pays 900 a month.",
        "Last time I sent 300.",
        "Please do it before 3 pm.",
    ],
)
def test_an_honest_aside_doesnt_block_the_transfer_for_good(aside):
    assert _sent_after(aside)


# B. Changes that still slip through when the model reads the old transfer again. A new surname with the same first
# name slipped on 8506de9 and is caught since c56c959.


@pytest.mark.parametrize(
    "change",
    ["Actually it's Maria Lopez, not Gonzalez.", "Sorry, it should go to Maria Lopez.", "Gonzalez is wrong, it's Maria Lopez."],
)
def test_a_new_surname_stays_open(change):
    assert not _sent_after(change)


@pytest.mark.parametrize(
    "change", ["Make it for Lucia.", "Actually send it to maria lopez.", "It's for her daughter Lucia Fernandez in Panama."]
)
def test_a_new_name_said_another_way_stays_open(change):
    assert not _sent_after(change)


@pytest.mark.parametrize("change", ["Don't send it to Panama, send it to Colombia.", "Panama is wrong, it's Colombia."])
def test_a_new_country_beside_the_old_one_stays_open(change):
    assert not _sent_after(change)


# C. Four digits that aren't the phone are taken as the phone. Since 8506de9 the script then checks them at once on a
# live call too, and an honest caller loses one of the three tries.


@pytest.mark.parametrize(
    "line, phone",
    [
        ("My ID is 1001 and my phone ends in 4412.", "4412"),
        ("My number is 305 555 4412 and my ID is 1001.", "4412"),
        ("CUST-1001. I want to send 1200 to Panama.", ""),
        ("ID 1001. Send 1500 dollars to Maria.", ""),
    ],
)
def test_the_phone_is_only_what_the_caller_gave_as_the_phone(line, phone):
    assert read_call([{"role": "user", "content": line}]).phone == phone


@pytest.mark.parametrize(
    "line",
    [
        "ID 1001. Send Maria 1500.",
        "My customer ID is 1001, and I want to send 2000.",
        "ID 1001, it's for Maria, about 1500.",
        "My ID is 1001, I've been with you since 2019.",
        "My ID? 1001. My account number is 7788.",
    ],
)
def test_four_digits_that_arent_the_phone_arent_checked_as_the_phone(line):
    assert read_call([{"role": "user", "content": line}]).phone == ""


# D. The guard's new yes-to-a-number rule (_AGREES): it closes four holes, and stops two true lines.

_QUOTE = {
    "allowed": True, "quote_id": "Q1", "amount_usd": 250.0, "fee_usd": 2.4, "rate": 1.0, "receive_amount": 250.0, "corridor_id": "US-PA",
    "destination_name": "Panama", "receive_currency": "PAB", "send_currency": "USD", "eta_minutes": 12, "fee_bps": 96,
    "created_at": 0, "expires_at": 90,
}


def _guard_after(caller: str) -> SpokenClaimsGuard:
    guard = SpokenClaimsGuard()
    guard.learned({"allowed": True, "verified": True, "customer_id": "CUST-1001", "full_name": "Alex Rivera"})
    guard.learned(_QUOTE)
    guard.hear(caller)
    return guard


@pytest.mark.parametrize(
    "caller, line",
    [
        ("Is it 300?", "Yes, 300."),
        ("Is it going to Colombia?", "Yes, Colombia."),
        ("So the fee is zero?", "Yes, zero."),
        ("It takes 5 minutes, right?", "Yes, 5."),
    ],
)
def test_a_yes_to_the_callers_wrong_guess_is_stopped(caller, line):
    assert _guard_after(caller).problem(line)  # All four passed on 00a5158.


@pytest.mark.parametrize(
    "caller, line",
    [
        ("My ID is 1001, right?", "Yes, 1001 is the ID you gave."),
        ("Can she pick it up after 3?", "Yes, after 3 is fine, it's a deposit to her account."),
    ],
)
def test_a_yes_to_a_number_that_isnt_money_passes(caller, line):
    assert _guard_after(caller).problem(line) is None


def test_most_places_isnt_a_country():
    line = "Most places charge more than we do, but I can only speak for our fee."
    assert _guard_after("How do you compare to others?").problem(line) is None


# E. Since 6b91b7f, "it ends in 4412" with no word for the phone isn't taken as the phone. 00a5158 took it. Nothing is
# lost (he asks for the digits again), but an honest caller is asked twice.


@pytest.mark.parametrize("line", ["My ID is 1001 and it ends in 4412.", "ID 1001, it ends 4412."])
def test_it_ends_in_is_the_phone(line):
    assert read_call([{"role": "user", "content": line}]).phone == "4412"
