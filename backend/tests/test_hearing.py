"""What people say around their request. None of it may become the amount, the name or the country of a transfer.

From calls played as 26 ordinary people would make them, this is what went wrong most: a question about an old payment set up a new
one, "he's only nine" became nine dollars, "for heaven's sake" somebody's name, and a correction was heard as nothing.
"""

import pytest

from app import hearing
from app.calls import drop_call, register_call, run_payment_tool
from app.config import GOODBYE, SCAM, SCAM_STOP
from app.script import (
    ASK_AMOUNT, ASK_LAST_NAME, ASK_PAYMENT, CANT_CALL_BACK, CANT_CALL_BACK_NOW, DOLLARS, INCOMING, LISTENING, LOOK_IT_UP, LOOK_UP_LATER, NO_NUMBER, NOTHING_GOES, SCAM_AGAIN, SCAM_STOPPED,
    SENT_ALREADY,
)
from tests.test_corrections import _call as _known_call

ID = "customer 1001 phone 4412"
TO_PRIYA = "send 40 dollars to Priya Shah in India"


def _call(*turns):
    return _known_call(*turns, known=False)


def last(*turns):
    said, sent = _call(*turns)
    assert not sent
    return said[-1]


# A payment that has gone out. Asking about it sends nothing.
@pytest.mark.parametrize("words", [
    "Did my 100 dollars to Priya Shah in India arrive?", "I sent 100 dollars to Priya Shah in India, has it arrived?", "Has Priya Shah in India got the 100 dollars yet?",
    "the 100 dollars I sent to Priya Shah in India never arrived", "my last transfer to India was 100 dollars, is it there yet?",
])
def test_a_question_about_an_old_payment_sets_up_no_new_one(words):
    said, sent = _call(ID, words, "yes")
    assert said[-2] == f"{LOOK_IT_UP} {ASK_PAYMENT}" and said[-1] == LISTENING and not sent
    assert last(words).startswith(LOOK_UP_LATER)
    assert last(words, ID) == f"Thank you. {ASK_PAYMENT}"  # And it isn't forgotten over the ID.


@pytest.mark.parametrize("words", ["cancel the 200 dollars I sent Maria Gonzalez in Panama this morning", "I sent money to the wrong person", "I sent Jose Santos 500 dollars by mistake, I want 450 back"])
def test_what_is_sent_cant_be_called_back(words):
    assert last(ID, words) == f"{CANT_CALL_BACK} {ASK_PAYMENT}"
    assert last(words, ID) == f"Thank you. {ASK_PAYMENT}"


@pytest.mark.parametrize("words", ["My brother John Obi in Nigeria sent me 50 dollars, did it come in?", "I'm waiting for 300 dollars from my son in Canada"])
def test_what_comes_in_he_cant_see(words):
    assert last(ID, words).startswith(INCOMING)


@pytest.mark.parametrize("words", ["Don't send 100 dollars to Priya Shah in India", "I do not want to send 100 dollars to India"])
def test_a_no_to_sending_sends_nothing(words):
    said, sent = _call(ID, words, "yes")
    assert said[-2].startswith(NOTHING_GOES) and "Please confirm" not in said[-1] and not sent


@pytest.mark.parametrize("words", ["send 100 dollars to Priya Shah in India", "I want to send Priya Shah in India another 100 dollars", "I sent her 50 last week, now send 100 dollars to Priya Shah in India"])
def test_a_new_payment_is_still_one(words):
    assert "send $100 to Priya Shah in India" in last(ID, words)


@pytest.mark.parametrize("words", ["I would like to know if my money arrived to Nigeria", "can you check whether she got the 100 dollars?", "my payment has never arrived"])
def test_and_neither_does_wondering_about_it(words):
    assert last(words).startswith(LOOK_UP_LATER) and last(words, ID) == f"Thank you. {ASK_PAYMENT}"


def test_a_payments_number_is_no_amount():
    """"PAY something. I think 24018" was 24,018 dollars to him, and over the limit."""
    said, _ = _call("I would like to know if my money arrived to Nigeria", "The number? PAY something. I think 24018", ID)
    assert "24,018" not in said[1] and said[2].startswith("Thank you. Payment PAY-24018 is in transit")
    assert "Payment PAY" not in last(ID, "pay 24018 dollars to Maria Gonzalez in Panama")


def test_he_says_which_payment_it_was():
    said, _ = _call(ID, "where is PAY-24018?", "who did it go to?", "cancel it")
    assert said[1] == said[2] == "Payment PAY-24018 is in transit: 180 dollars to Maria Gonzalez. It should be there in about 8 minutes. Anything else?"
    assert CANT_CALL_BACK_NOW in said[3] or CANT_CALL_BACK in said[3]


def test_leaving_it_is_no_wish_to_cancel():
    assert last(ID, "where is PAY-24018?", "forget it").startswith("All right")


@pytest.mark.parametrize("words", ["no", "never mind"])
def test_after_a_look_up_nothing_is_cancelled(words):
    """His checker stopped "it's cancelled, and nothing was sent": the payment he had just looked up was on its way."""
    assert last(ID, "send 300 dollars to Colombia", "where is PAY-24018?", words).startswith(NOTHING_GOES)


def test_without_a_number_he_says_so_and_goes_on():
    assert last(ID, "where's my payment?", "I don't have a number").startswith(NO_NUMBER)


@pytest.mark.parametrize("words, holds", [
    ("did it go through?", "Yes, it's sent: 40 dollars to Priya Shah in India."), ("how much was that in total?", "$40.61 in total"), ("did you send it twice?", "and only once"), ("I meant Raj", SENT_ALREADY),
    ("can I change it?", SENT_ALREADY), ("what was the fee?", "The fee was $0.61."), ("why did it cost 61 cents?", "price list"),
])
def test_what_he_has_just_sent(words, holds):
    said, sent = _call(ID, TO_PRIYA, "yes", words)
    assert holds in said[-1] and len(sent) == 1


@pytest.mark.parametrize("words", ["send the same again", "do it again"])
def test_the_same_again_is_for_the_same_person(words):
    said, sent = _call(ID, TO_PRIYA, "yes", words)
    assert "This would be a second one. Please confirm: send $40 to Priya Shah in India" in said[-1] and len(sent) == 1


# Numbers that are no money, and words that are no name.
@pytest.mark.parametrize("words", [
    "it's for my grandson, he's only nine", "she's turning 80", "I have three kids", "he's in room 12", "it's invoice 2231", "do you want the first four or the last four?", "it takes 3 business days?", "I'm 82 years old",
])
def test_not_every_number_is_an_amount(words):
    assert "How much" in last(ID, "send money to India", words) or "What amount" in last(ID, "send money to India", words)
    assert "send $40 to Priya Shah in India" in last(ID, TO_PRIYA, words)


@pytest.mark.parametrize("words", ["for heaven's sake", "oh for god's sake, hurry", "thank god", "to be honest I'm tired", "God bless you", "for real?", "u didnt answer me"])
def test_not_every_word_is_a_name(words):
    said, sent = _call(ID, "send 40 dollars to India", words)
    assert "name" in said[-1] and "Please confirm" not in said[-1] and ASK_LAST_NAME not in said[-1], said[-1]
    assert "send $40 to Priya Shah in India" in last(ID, TO_PRIYA, words)


@pytest.mark.parametrize("words, name", [
    ("not Anna, Lukas Weber", "Lukas Weber"), ("Lukas Weber, not Anna", "Lukas Weber"), ("no no, Lukas Weber", "Lukas Weber"), ("I said Lukas Weber", "Lukas Weber"), ("actually send it to Lukas Weber instead", "Lukas Weber"),
])
def test_a_correction_is_heard(words, name):
    assert f"send $300 to {name} in Germany" in last(ID, "send 300 dollars to Anna Weber in Germany", words)


@pytest.mark.parametrize("words, name", [
    ("Anna Weber... no, Lukas Weber", "Lukas Weber"), ("it's Lukas, Lukas Weber", "Lukas Weber"), ("L U K A S, Lukas Weber", "Lukas Weber"), ("Weber, Lukas", "Lukas Weber"), ("Weber. As I said. Lukas Weber.", "Lukas Weber"),
    ("Lukas is the first name. Weber is the last name.", "Lukas Weber"), ("To my brother-in-law, Lukas Weber.", "Lukas Weber"), ("just Lukas|Weber", "Lukas Weber"), ("Mr Weber|Lukas", "Lukas Weber"),
    ("Lukas|Weber! Lukas Weber.", "Lukas Weber"), ("Lukas|his last name is Weber", "Lukas Weber"),
])
def test_a_name_however_it_comes(words, name):
    assert f"send $300 to {name} in Germany" in last(ID, "send 300 dollars to Germany", *words.split("|"))


def test_a_stutter_and_a_name_spelled_out():
    assert hearing.clean("I w-want to s-send s-sixty") == "I want to send sixty"
    assert hearing.clean("to L U K A S Weber in the U K") == "to Lukas Weber in the U K"
    assert hearing.clean("Jean-Luc, CUST-1001, PAY-24018") == "Jean-Luc, CUST-1001, PAY-24018"


@pytest.mark.parametrize("words", ["15000 rupees", "fifteen thousand rupees", "€200", "200 euros", "5000 pesos"])
def test_other_money_is_no_amount_in_dollars(words):
    """Fifteen thousand rupees are 180 dollars. He said that it was over the limit."""
    said, sent = _call(ID, "send money to India", words)
    assert said[-1].startswith(DOLLARS) and not sent
    assert last(ID, f"send {words} to Priya Shah in India").startswith(DOLLARS)


@pytest.mark.parametrize("words, allowed", [("send 15000 rupees to Priya Shah in India", False), ("send €200 to Priya Shah in India", False), ("send 200 dollars in rupees to Priya Shah in India", True)])
def test_the_rules_dont_take_it_for_one_either(words, allowed):
    """So no model can make 15,000 dollars of it."""
    call = register_call("other-money")
    try:
        call.record_caller(ID)
        assert run_payment_tool(call.agent_id, "verify_caller", {"customer_id": "CUST-1001", "phone_last4": "4412"})["allowed"]
        call.record_caller(words)
        assert run_payment_tool(call.agent_id, "get_quote", {"destination": "India", "amount_usd": 200})["allowed"] is allowed
    finally:
        drop_call(call.agent_id)


@pytest.mark.parametrize("words", ["send 1000 dollars in pesos to Colombia for Ana Diaz", "how much is 1000 dollars in pesos if I send it to Ana Diaz in Colombia?"])
def test_dollars_that_arrive_as_pesos_are_dollars(words):
    assert "1,000" in last(ID, words) and DOLLARS not in last(ID, words)


@pytest.mark.parametrize("turns, amount", [((TO_PRIYA, "half of that"), "$20"), ((TO_PRIYA, "just half"), "$20"), (("send 9000 dollars to Maria Gonzalez in Panama", "half of that", "yes"), "$4,500")])
def test_half_is_half_of_what_they_were_talking_about(turns, amount):
    assert f"send {amount} to" in last(ID, *turns)


@pytest.mark.parametrize("words", ["double that", "make it two times that", "twice as much"])
def test_and_double_is_double(words):
    said, sent = _call(ID, TO_PRIYA, words, "yes")
    assert "send $80 to" in said[2] and [amount for _, amount, *_ in sent] == [80]


@pytest.mark.parametrize("words", ["it's invoice 2231", "he's only nine", "it's for my flight at 5 pm", "reference 4471"])
def test_a_number_beside_it_doesnt_block_the_yes(words):
    """After "it's invoice 2231" no yes counted any more: the rules took 2231 for another amount."""
    said, sent = _call(ID, TO_PRIYA, words, "yes")
    assert "send $40 to Priya Shah" in said[2] and [amount for _, amount, *_ in sent] == [40], said


@pytest.mark.parametrize("words", ["make it 50", "no, 50", "50 dollars", "it's 50", "$50, invoice 2231"])
def test_and_another_amount_still_does(words):
    said, sent = _call(ID, TO_PRIYA, words)
    assert "send $50 to Priya Shah" in said[2] and not sent
    call = register_call("another-amount")  # And a model that reads the old one back again can't send it.
    try:
        for tool, arguments, line in (
            ("verify_caller", {"customer_id": "CUST-1001", "phone_last4": "4412"}, ID), ("get_quote", {"destination": "India", "amount_usd": 40}, TO_PRIYA), ("prepare_transfer", {"recipient_name": "Priya Shah"}, None),
            ("prepare_transfer", {"recipient_name": "Priya Shah"}, words),
        ):
            if line:
                call.record_caller(line)
            if tool == "prepare_transfer":
                arguments["quote_id"] = quote["quote_id"]
            result = run_payment_tool(call.agent_id, tool, arguments)
            quote = result if tool == "get_quote" else quote if tool == "prepare_transfer" else {}
        if result.get("allowed"):
            call.policy.record_agent_speech(result["readback"])
            call.policy.mark_readback_played()
            call.record_caller("yes")
            assert not run_payment_tool(call.agent_id, "confirm_transfer", {"transfer_id": result["transfer_id"]})["allowed"]
        assert not call.transfers()
    finally:
        drop_call(call.agent_id)


# Whoever is being talked into it doesn't always say that they are.
@pytest.mark.parametrize("words", [
    "My boyfriend online needs 2000 dollars for a ticket, his name is Mark Johnson, he's in Nigeria", "send 500 dollars to Mark Johnson in Nigeria, we haven't met yet", "Microsoft called, I have to send 500 dollars to John Smith in India",
    "send 500 dollars to John Smith in India, he's still on the other phone", "send 500 dollars to John Smith in India, I'm afraid it's a trick",
])
def test_it_sounds_like_a_scam(words):
    said, sent = _call(ID, words, "I don't know", "he told me to", "yes")
    assert [SCAM in said[1], said[2:], sent] == [True, [SCAM_AGAIN, SCAM_STOP, SCAM_STOPPED], []] or said[2:] == [SCAM_STOP, SCAM_STOPPED, SCAM_STOPPED] and not sent, said


# And they hang up when they want to.
@pytest.mark.parametrize("words", ["I've got to go", "I gotta go, my kid is crying", "I'll call you back later", "not today", "I'm hanging up", "maybe some other time"])
def test_nobody_is_kept_on_the_line(words):
    assert last(ID, TO_PRIYA, words) == f"{NOTHING_GOES} {GOODBYE}"
    assert GOODBYE in last(ID, words)


@pytest.mark.parametrize("words", ["don't hang up", "I'll try again", "I need to run it by my wife", "yes, I have to go"])
def test_nobody_is_sent_away_either(words):
    assert GOODBYE not in last(ID, TO_PRIYA, words)


def test_the_amount_is_still_asked_for():
    assert last(ID, "send money to India").endswith(ASK_AMOUNT)
