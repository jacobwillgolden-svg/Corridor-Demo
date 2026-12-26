"""Everyday replies to each thing he says in a call. He takes them in, answers what was asked, and goes on; none of them sends anything.

He ought to sound polite, natural and sure of his job, whatever people say. So each of his questions was put to people who don't
answer it: "what for?", "my old number or my new one?", "back home", "the usual", "half then", "is that right?".
"""

import pytest

from app import chat, coin_script, coins
from app.config import AFTER_NO, CLEAR_YES, ENGLISH, GOODBYE, LIMITS, OVER_LIMIT
from app.funding import FROM_BALANCE
from app.script import (
    ALL_OF_THE_NAME, ANYTHING_ELSE, AS_ON_THEIR_ID, ASK_AMOUNT, ASK_AMOUNT_AGAIN, ASK_FIRST_NAME, ASK_ID_AGAIN, ASK_LAST_NAME, ASK_NAME, ASK_NAME_AGAIN, ASK_PHONE, ASK_WHERE, ASK_WHERE_AGAIN, BANK_AGAIN, BANK_LINKED, BOTH_AGAIN,
    BOTH_ONCE_MORE, BUT_NOT_THERE, CAN_DO, CANCEL_LATER, CANCELLED, CANT_ANSWER, CANT_RING, CANT_SEE_IT, DOLLARS, EXACT, FIRST_ONE, HOLD, HOLD_AGAIN, ITS_FULL_NAME, JUST_SAY_YES, LAST_TIME, LISTENING, LOOK_IT_UP, LOOK_UP_LATER, NAME_WONT_DO, NEW_ADDRESS, NOT_YET,
    NO_DOMESTIC, NO_HOLD, NO_MINIMUM, NO_RAISE, NO_RECEIPT, NO_RUSH, NO_WAY_BACK, NOT_ME, NOT_THAT_NUMBER, NOTHING_MOVES, OLD_ADDRESS, ON_THE_PAGE, ON_THIS_PAGE, ON_YOUR_SCREEN, ONCE_MORE, ONE_AT_A_TIME, ONE_WORD,
    ONLY_HERE, ONLY_LAST_FOUR, ONLY_NOW, OWNER_ONLY, OWNER_ONLY_AGAIN, PAID_FROM, PARKED, RATE_LATER, READ_OUT, RIGHT, RIGHT_AGAIN, RING_THE_CARD, SAVED_ADDRESS, SCREEN_READER, SIMULATED, STILL_DRIVING, STOLEN, TAKE_YOUR_TIME, THE_NEXT_ONE, THIS_ONE_FIRST,
    THEIR_OWN_MONEY, TO_MYSELF, TO_YOURSELF, TYPE_AWAY, TYPE_THEM, WHAT_NEXT, WHICH_IS_THAT, WHICH_PAYMENT, WHY_A_LIMIT, WHY_A_NAME, WHY_A_PERSON, WHY_AN_ID, WHY_HOW_MUCH, WHY_THE_FEE, WHY_WHERE, YOUR_CARD,
)
from tests.test_corrections import _call as _known_call

ID = "customer 1001 phone 4412"
TO_INDIA = "I want to send 200 dollars to India"
TO_MARIA = "send 100 dollars to Maria Gonzalez in Panama"
COIN = "send 100 dollars of bitcoin to Maria Gonzalez"
SWAP = "buy 100 dollars of bitcoin"
READ_BACK = "Please confirm: send $100 to Maria Gonzalez in Panama, the fee is $1.20, and they receive 100 balboas. Shall I send it?"


def _call(*turns):
    return _known_call(*turns, known=False)


def last(*turns):
    said, sent = _call(*turns)
    assert not sent
    return said[-1]


# "May I have your customer ID and the last four digits of your phone number, please?"
@pytest.mark.parametrize("reply, answer", [
    ("why?", WHY_AN_ID), ("what for?", WHY_AN_ID), ("do I have to?", WHY_AN_ID), ("what's a customer ID?", YOUR_CARD), ("I don't have one", YOUR_CARD), ("where did you say the numbers were?", YOUR_CARD),
    ("which phone number?", YOUR_CARD), ("my old number or my new one?", YOUR_CARD), ("is that my account number?", NOT_THAT_NUMBER), ("like my social?", NOT_THAT_NUMBER), ("I can't see the screen", ON_THIS_PAGE),
    ("I'm blind", SCREEN_READER), ("hold on let me get my glasses", NO_RUSH), ("okay give me a second", NO_RUSH), ("can I just give you my name?", NAME_WONT_DO), ("don't you have it already?", CANT_SEE_IT),
    ("I'm calling from the number you have", CANT_SEE_IT), ("someone's listening here", TYPE_THEM), ("can I type it?", TYPE_THEM), ("do you want the first four or the last four?", ONLY_LAST_FOUR),
    ("Alex Rivera", ASK_ID_AGAIN), ("my name is Alex Rivera", f"Hello, Alex. {ASK_ID_AGAIN}"), ("is India okay?", f"Yes, we send to India. {ASK_ID_AGAIN}"), ("so many questions", f"{chat.KEEP_IT_SHORT} {ASK_ID_AGAIN}"),
    ("how much will she get?", "They receive 16,680 rupees. To send 200 dollars to India, the fee is $1.65"), ("CUST-1001, but I don't know the phone one", f"{ON_YOUR_SCREEN} {ASK_PHONE}"),
    ("make it 300", "Got it, 300 dollars to India."), ("can you do rupees?", THEIR_OWN_MONEY), ("never mind", CANCELLED),
])
def test_when_he_asks_who_they_are(reply, answer):
    assert last(TO_INDIA, reply).startswith(answer)
    if "1001" not in reply and reply not in ("make it 300", "never mind", "how much will she get?"):  # And the request is still there, as it was.
        assert "To send 200 dollars to India, the fee is $1.65" in last(TO_INDIA, reply, ID), reply


def test_their_own_name_is_nobody_to_send_to():
    """He read back a transfer to Alex Rivera, to Alex Rivera."""
    assert last(TO_INDIA, "Alex Rivera, customer 1001, phone 4412").endswith(ASK_NAME)
    assert last("send 2 bitcoin", "Alex Rivera, customer 1001, phone 4412").endswith("Who is it for? Their name is enough.") or "over the limit" in last("send 2 bitcoin", "Alex Rivera, customer 1001, phone 4412")
    assert "send $900 to Carlos Rivera in India" in last("send money", "1001 4412 900 carlos rivera india")


def test_a_second_wrong_try_isnt_met_with_the_same_words():
    said, _ = _call("customer 1001 phone 1111", "customer 1001 phone 2222")
    assert said[0].startswith(BOTH_AGAIN) and said[1] == BOTH_ONCE_MORE


# "How much would you like to send, in US dollars?"
@pytest.mark.parametrize("reply, answer", [
    ("what?", ASK_AMOUNT_AGAIN), ("what's the least?", NO_MINIMUM), ("whatever I have", "You have $3,000. The fee comes out of that too."), ("half my balance", "You have $3,000. The fee comes out of that too."),
    ("the usual", LAST_TIME), ("as much as last time", LAST_TIME), ("between 200 and 300", EXACT), ("200 or 300", EXACT), ("15000 rupees", DOLLARS), ("can I tell you in rupees?", THEIR_OWN_MONEY),
    ("how many rupees is a dollar?", RATE_LATER), ("what's the rate?", RATE_LATER), ("why do you ask?", WHY_HOW_MUCH), ("let me think", NO_RUSH), ("sure, 200", "To send 200 dollars to India"),
])
def test_when_he_asks_how_much(reply, answer):
    said = last(ID, "I want to send money to India", reply)
    assert said.startswith(answer) and "limit" not in said


@pytest.mark.parametrize("words, name", [("St Mary's School", "St Mary's School"), ("Kowalski|Jan", "Jan Kowalski"), ("Sunrise Trading Ltd", "Sunrise Trading Ltd")])
def test_schools_firms_and_the_last_name_first(words, name):
    assert f"send $200 to {name} in India" in last(ID, TO_INDIA, *words.split("|"))


def test_the_same_as_yesterday():
    assert last(ID, "same thing as yesterday") == THE_NEXT_ONE and last(ID, "the usual please") == THE_NEXT_ONE


def test_two_halves_of_a_name_make_one():
    assert "send $50 to Tommy Pierce in Canada" in last(ID, "I want to help my grandson, he's in Canada", "Tommy", "Pierce", "fifty dollars")
    assert last(ID, "I need to pay an invoice").startswith(ASK_WHERE)


# "Which country is it going to?"
@pytest.mark.parametrize("reply, answer", [
    ("back home", WHICH_IS_THAT), ("here", WHICH_IS_THAT), ("my country", WHICH_IS_THAT), ("it's domestic", NO_DOMESTIC), ("why does it matter?", WHY_WHERE), ("same as last time", LAST_TIME), ("what?", ASK_WHERE_AGAIN),
])
def test_when_he_asks_where_to(reply, answer):
    assert last(ID, "I want to send 200 dollars", reply).startswith(answer)
    assert last(ID, "I want to send 200 dollars", reply, "India").startswith("To send 200 dollars to India")


# "Who is it going to? Their first and last name, please."
@pytest.mark.parametrize("reply, answer", [
    ("my sister", "What's your sister's first and last name?"), ("my mother-in-law", "What's your mother-in-law's first and last name?"), ("me", TO_YOURSELF), ("to my own account", TO_YOURSELF),
    ("a company", ITS_FULL_NAME), ("the hospital", ITS_FULL_NAME), ("does it have to be her full name?", AS_ON_THEIR_ID), ("why do you need the name?", WHY_A_NAME), ("I'd rather not say", WHY_A_NAME),
    ("Mrs Shah", ASK_FIRST_NAME), ("just Priya", ASK_LAST_NAME), ("Priya with a Y", ASK_LAST_NAME), ("Priya Shah and Raj Patel", f"{FIRST_ONE} Please confirm: send $200 to Priya Shah"), ("Priya and Raj", ONE_AT_A_TIME), ("do you have her saved?", "Your saved contacts are"),
    ("who did I send to last time?", LAST_TIME), ("let me check how it's spelled", NO_RUSH), ("what?", "To send 200 dollars to India"),
])
def test_when_he_asks_for_the_name(reply, answer):
    assert last(ID, TO_INDIA, reply).startswith(answer)
    if reply not in ("Mrs Shah", "just Priya", "Priya with a Y"):
        assert "send $200 to Priya Shah in India" in last(ID, TO_INDIA, reply, "Priya Shah")


# "Shall I send it?"
@pytest.mark.parametrize("reply, answer", [
    ("is that right?", RIGHT), ("did you say 100?", RIGHT), ("Panama.", RIGHT), ("is that all?", JUST_SAY_YES), ("what do I say now?", JUST_SAY_YES), ("do I just say yes?", JUST_SAY_YES), ("what is that?", ONCE_MORE),
    ("who's Maria?", "It's going to Maria Gonzalez. If that isn't right, tell me the name."), ("how do you spell that?", "I have Maria Gonzalez. If it's spelled another way, spell it for me."),
    ("what's a balboa?", "That's the money they use in Panama."), ("is that in dollars?", "You send US dollars, and they receive balboas."), ("where is it going?", "It's going to Panama."),
    ("will she get it today?", "It takes about 12 minutes."), ("so 101.20 altogether?", "Yes, with the fee that's $101.20 in total."), ("How much is that in total at that rate?", "With the fee that's $101.20 in total."), ("Will it be there at 10 thirty?", "It takes about 12 minutes."), ("does the fee come out of the 100?", "It's on top, so with the fee that's $101.20 in total."),
    ("how much leaves my account?", "With the fee that's $101.20 in total."), ("is that coming out of my checking account?", FROM_BALANCE), ("if I send it can I get it back?", CANCEL_LATER), ("isn't that a lot?", WHY_THE_FEE), ("damn that's a lot", WHY_THE_FEE), ("why can't it be cheaper?", "It's the local payout partner"),
    ("what three ways?", "It's the local payout partner"), ("does she get a message?", CANT_ANSWER), ("how are you?", chat.I_AM_WELL), ("don't hang up", chat.I_AM_HERE), ("how do I know you won't steal it?", SIMULATED),
    ("I asked you not to say that out loud!", READ_OUT), ("can you send it now?", RIGHT_AGAIN), ("yes please, it's for her medicine", RIGHT_AGAIN), ("sounds good", RIGHT_AGAIN), ("thank you", RIGHT_AGAIN), ("I guess", CLEAR_YES),
    ("so did Maria get it?", NOT_YET), ("did the 40 dollars I sent yesterday arrive?", THIS_ONE_FIRST),
    ("yes please, she's in hospital", f"{chat.SORRY_TO_HEAR} A clear yes is all I need."),
])
def test_when_he_has_read_it_back(reply, answer):
    assert last(ID, TO_MARIA, reply) == f"{answer} {READ_BACK}" or last(ID, TO_MARIA, reply).startswith(answer) and last(ID, TO_MARIA, reply).endswith(READ_BACK)
    said, sent = _call(ID, TO_MARIA, reply, "yes")
    assert len(sent) == 1 and said[-1].startswith("The transfer is sent"), said


def test_yes_or_no_will_do():
    said, sent = _call(ID, TO_MARIA, "sounds good", "great, thanks", "yes")
    assert said[2].startswith(RIGHT_AGAIN) and said[3].startswith(ONE_WORD) and len(sent) == 1


@pytest.mark.parametrize("reply, answer", [
    ("wrong name", f"{NOTHING_MOVES} {ASK_NAME}"), ("not Maria", f"{NOTHING_MOVES} {ASK_NAME}"), ("that's the wrong country", f"{NOTHING_MOVES} {ASK_WHERE}"), ("no, the amount is wrong", f"{NOTHING_MOVES} {ASK_AMOUNT}"),
    ("that's wrong", AFTER_NO), ("can I change it?", AFTER_NO), ("no", AFTER_NO), ("I need to run it by my wife", TAKE_YOUR_TIME), ("wait", TAKE_YOUR_TIME), ("what about 80?", "Please confirm: send $80 to Maria"),
    ("it should be 90", "Please confirm: send $90 to Maria"), ("I said Priya", ASK_LAST_NAME),
])
def test_when_something_in_it_is_wrong(reply, answer):
    assert last(ID, TO_MARIA, reply) == answer or last(ID, TO_MARIA, reply).startswith(answer)
    if answer in (AFTER_NO, TAKE_YOUR_TIME) or NOTHING_MOVES in answer:
        assert not _call(ID, TO_MARIA, reply, "ok")[1]


@pytest.mark.parametrize("what, reply, answer", [
    (COIN, "what does that mean, it can't be called back?", NO_WAY_BACK), (COIN, "she has a new address", OLD_ADDRESS), (COIN, "whose address is that?", SAVED_ADDRESS), (COIN, "is that in dollars?", "It's 0.001 bitcoin, worth $100."),
    ("send 100 dollars of ether to Maria Gonzalez", "I never gave you an address", NEW_ADDRESS), (COIN, "what about 80?", "Please confirm: send 0.0008 bitcoin, worth $80"), (SWAP, "it should be 90", "Please confirm: swap $90"),
    (COIN, "can she pick it up in cash?", CANT_ANSWER), (COIN, "wrong name", NOTHING_MOVES), (SWAP, "is that right?", RIGHT), (COIN, "half of that", "Please confirm: send 0.0005 bitcoin"),
])
def test_when_it_is_coins(what, reply, answer):
    assert last(ID, what, reply).startswith(answer)


SELLS_FOR, COMES_OFF = "0.01 bitcoin sells for $1,000, less a fee of $5.00, so you get $995.", "The fee comes off, so you get $995."


# He said "With the fee that's $1,005 in total" to most of these, and "That's right" to the $1,000.
@pytest.mark.parametrize("reply, answer", [
    ("what do I get?", SELLS_FOR), ("how much do I get?", SELLS_FOR), ("how much is that in total?", COMES_OFF), ("so 1,005 altogether?", COMES_OFF),
    ("does the fee come out of that?", COMES_OFF), ("so the 5 dollars come out of the 1,000?", COMES_OFF), ("so I get 1,000 dollars?", COMES_OFF),
    ("so 995 altogether?", "Yes, the fee comes off, so you get $995."), ("so I get 995 dollars?", RIGHT), ("995 dollars.", RIGHT),
    ("that's 995 dollars for me, right?", RIGHT), ("make it 500 dollars", "Please confirm: swap 0.005 bitcoin for $500, less a fee of $2.50"),
    ("how much am I going to get?", SELLS_FOR), ("so 1,005 dollars altogether?", COMES_OFF),
    ("so that's 995 dollars more in my account", RIGHT), ("1,000 dollars less a fee of 5 dollars", "The fee is $5.00."),
    ("so I get 995 euros?", coin_script.DOLLARS_ONLY),
])
def test_what_a_sale_brings(reply, answer):
    said, sent = _call(ID, "sell 0.01 bitcoin", reply, "yes")
    assert said[2].startswith(answer) and len(sent) == 1, said


@pytest.mark.parametrize("sale, reply, now", [
    ("sell 0.01 bitcoin", "I meant 0.02 bitcoin", "swap 0.02 bitcoin for $2,000"), ("sell 0.01 bitcoin", "0.02", "swap 0.02 bitcoin for $2,000"), ("sell 0.0714 ether", "1 ether", "swap 1 ether for $2,500"),
    ("sell 0.1 ether", "Not 0.1, 1.", "swap 1 ether for $2,500"), ("swap 200 USDC for ether", "make it 201", "swap 201 USDC for"),
    ("sell 200 USDC", "I meant 201 USDC", "swap 201 USDC for $201"), ("sell 200 USDC", "199 USDC", "swap 199 USDC for $199"), ("sell 0.0001 bitcoin", "0.0002 bitcoin", "swap 0.0002 bitcoin for $20"),
])
def test_another_amount_of_the_coin_is_no_echo_of_the_dollars(sale, reply, now):
    """"That's right", he said to these, and read out the old amount: 0.02 is only a cent away from 0.01, and 201 is $200 with the fee."""
    said, sent = _call(ID, sale, reply, "yes")
    assert now in said[2] and len(sent) == 1, said


@pytest.mark.parametrize("line, reads", [
    ("sell half of my 1.2 ether", "swap 0.6 ether for"), ("sell 0.2 of my 1.2 ether", "swap 0.2 ether for"), ("sell 10 percent of my 0.04 bitcoin", "swap 0.004 bitcoin for"), ("swap half of my 1,500 USDC for ether", "swap 750 USDC for"),
    ("swap 100 of my 120 USDT for bitcoin", "swap 100 USDT for"), ("send 50 of my 120 USDT to Tom Baker", "send 50 USDT"), ("send 200 of my 3,000 dollars to Juan Perez in Colombia", "send $200 to"),
    ("get rid of my 0.01 bitcoin", "swap 0.01 bitcoin for"),
])
def test_a_part_of_what_they_hold(line, reads):
    """The wallet shows 1.2 ether, and "half of my 1.2 ether" sold all of it."""
    assert reads in last(ID, line)


INDIA, TOM = "send 333 dollars to Priya Shah in India", "send 50 USDC to Tom Baker"  # He has read out 27,772.20 rupees, and a fee of $0.25.
GERMANY = "send 230 dollars to Anna Schmidt in Germany"  # 197.80 euros.


@pytest.mark.parametrize("asks, reply, sends", [
    (TO_MARIA, "yes, 101.20 in total", 100), (TO_MARIA, "so 101.20 altogether", 100), (TO_MARIA, "okay, $101.20", 100), (TO_MARIA, "make it 101.20", 101.2),
    (TO_MARIA, "I said 101.20 dollars", 101.2), ("send 100 dollars to Priya Shah in India", "I said 101 dollars", 101), ("send 100 dollars to Priya Shah in India", "so that's 101 altogether", 100),
    (INDIA, "so she gets 27,772 rupees", 333), (INDIA, "yes, 27,772 rupees", 333), (INDIA, "she gets 27,772", 333), (GERMANY, "so she gets 198 euros", 230), (GERMANY, "yes, 198 euros", 230),
    (TOM, "so 50.25 altogether", 50), (TOM, "the fee is 25 cents, okay", 50), (TOM, "25 cents is fine", 50),
])
def test_a_figure_he_has_read_out_changes_nothing(asks, reply, sends):
    """The total became the new amount, "27,772 rupees" threw the transfer away, and after the fee no yes counted."""
    said, sent = _call(ID, asks, reply, "yes")
    assert [payment[1] for payment in sent] == [sends], said


def test_a_yes_with_the_fee_counts_once_he_has_told_it():
    """He told the fee again each time, and no yes counted as long as it was in it."""
    said, sent = _call(ID, TO_MARIA, "Yes, with the 1.20 fee.", "Yes, with the 1.20 fee.")
    assert said[2].startswith("The fee is $1.20.") and len(sent) == 1, said


@pytest.mark.parametrize("words", ["Yes, with the 5 dollar fee.", "Yes, with a $5 fee.", "Okay, plus the five dollar fee."])
def test_another_fee_than_he_has_told_is_no_yes_and_no_amount(words):
    """ "The 5 dollar fee" was read out as a transfer of $5."""
    said, sent = _call(ID, TO_MARIA, words, words)
    assert not sent and "send $100 to Maria Gonzalez" in said[2] and "send $100 to Maria Gonzalez" in said[3], said
    assert [payment[1] for payment in _call(ID, TO_MARIA, words, "Yes, send it.")[1]] == [100]


@pytest.mark.parametrize("asks, reply, sent", [
    ("send 333.33 dollars to Priya Shah in India", "Yes, send $333.33.", ("dollars", 333.33)),  # With its full stop it was no amount, and no yes.
])
def test_a_yes_with_something_he_has_said_is_one(asks, reply, sent):
    assert [payment[:2] for payment in _call(ID, asks, reply)[1]] == [sent]


@pytest.mark.parametrize("asks, reply, reads", [
    ("send 250 dollars to Maria Gonzalez in Panama", "Yes, 100 percent.", "send $250 to Maria Gonzalez"), (TO_MARIA, "I also need to send something to India.", "send $100 to Maria Gonzalez"),
    (TO_MARIA, "100 less the fee", "send $100 to Maria Gonzalez"), ("buy 250 dollars of ether", "minus the fee", "swap $250 for 0.1 ether"),
    ("send 300 dollars of bitcoin to Maria Gonzalez", "Yes, send 300 dollars.", "send 0.003 bitcoin"), ("swap 250 USDC for ether", "make it 300 USDT", "for 300 USDT"),
    (INDIA, "It's only 83.40 rupees to the dollar.", "send $333 to"), (INDIA, "So it's 83.40 rupees to the dollar.", "send $333 to"),
])
def test_after_such_a_line_the_next_yes_counts(asks, reply, reads):
    """After the first two no yes counted any more. The others threw away what he had read out, or a part of it."""
    said, sent = _call(ID, asks, reply, "yes")
    assert reads in said[2] and len(sent) == 1, said


@pytest.mark.parametrize("line, reads", [
    ("send two hundred fifty and fifty cents to Priya Shah in India", "send $250.50 to"), ("send nineteen dollars and ninety nine cents to Priya Shah in India", "send $19.99 to"), ("send $2 999.99 to Priya Shah in India", "$2,999.99"),
    ("send a hundred and fifty cents to Priya Shah in India", "send $1.50 to"), ("send two hundred and fifty cents to Priya Shah in India", "send $2.50 to"),
    ("sell 1.000,50 USDC", "swap 1,000.50 USDC"), ("send 250 dollars to Priya Shah in India", "send $250 to"),
])
def test_cents_said_or_written_in_other_ways(line, reads):
    """ "Two hundred fifty and fifty cents" was read out as $0.50."""
    said, _ = _call(ID, line)
    assert reads in said[-1] or "2,999.99" in reads and "more than the $3,000" in said[-1], said


def test_how_much_will_i_have_left():
    """He told them what it costs in all."""
    assert last(ID, TO_MARIA, "how much will I have after that?").startswith("You have $3,000. With the fee that's $101.20 in total.")
    assert last(ID, TO_MARIA, "how much will I have left?").startswith("You have $3,000. With the fee that's $101.20 in total.")
    assert last(ID, f"{TO_MARIA} from my bank", "how much will I have left?").startswith("You have $3,000. It comes from your bank, by ACH.")
    assert last(ID, TO_MARIA, "how much will I pay?").startswith("With the fee that's $101.20 in total.")


@pytest.mark.parametrize("deal, now", [
    ("send 250 USDC to Maria Gonzalez", "send 200 USDC"), ("buy 250 dollars of ether", "swap $200 for 0.08 ether"), ("sell 250 dollars of ether", "swap 0.08 ether for $200"), ("swap 250 USDC for ether", "swap 200 USDC for 0.08 ether"),
])
@pytest.mark.parametrize("reply", ["Lower it to 200.", "200, please.", "Okay, 200.", "Let's go with 200.", "200 will do."])
def test_another_amount_at_a_coin_deal(deal, now, reply):
    """He read out the old one again, and after that no yes counted. Only "make it 200" worked. For dollars all of these did."""
    said, sent = _call(ID, deal, reply, "yes")
    assert now in said[2] and len(sent) == 1, said


@pytest.mark.parametrize("deal, reply, now", [
    ("buy 2000 dollars of bitcoin", "let's try 10 dollars first", "swap $10 for"), ("buy 2000 dollars of bitcoin", "10 dollars", "swap $10 for"), ("buy 2000 dollars of bitcoin", "the 10 dollar fee is fine", "swap $2,000 for"),
    ("buy 200 dollars of bitcoin", "201 with the fee", "swap $200 for"), ("buy 200 dollars of bitcoin", "201, right.", "swap $200 for"), ("buy 200 dollars of bitcoin", "make it 201", "swap $201 for"),
    ("swap 200 USDC for ether", "okay, 201", "swap 200 USDC for"),
    ("sell 0.08 ether", "1", "swap 1 ether"), ("sell 0.08 ether", "1 dollar is fine", "swap 0.08 ether"),  # Its fee is $1.00.
    ("swap 250 USDC for ether", "that leaves me 1,250", "swap 250 USDC"), (TOM, "that leaves me 1,450", "send 50 USDC"), ("sell 0.5 ether", "so that's 0.5 of my 1.2 ether", "swap 0.5 ether"),
])
def test_what_is_an_amount_and_what_a_remark(deal, reply, now):
    """The fee of $2,000 is $10, and "let's try 10 dollars first" was taken for it."""
    said, sent = _call(ID, deal, reply, "yes")
    assert now in said[2] and len(sent) == 1, said


@pytest.mark.parametrize("asks, reply", [
    ("send 53 dollars to Priya Shah in the United Kingdom", "make it 40 pounds"), ("send 53 dollars to Priya Shah in the United Kingdom", "she needs to get 40 pounds"),  # He had read out 39.75.
    (GERMANY, "make it 198 euros"), (GERMANY, "she should get 198 euros"), (TOM, "Yes, but send 50 dollars, not USDC"), ("send 300 dollars of bitcoin to Maria Gonzalez", "Yes, but send 300 dollars, not bitcoin"), (TO_MARIA, "sorry, another name, send to Ana Ruiz"),
    ("send 50 USDT to one of my USDT contacts", "yes"),
])
def test_after_a_change_the_old_one_isnt_sent(asks, reply):
    said, sent = _call(ID, asks, reply, "yes")
    assert not sent, said


@pytest.mark.parametrize("deal, reply, now", [
    ("swap 250 USDC for ether", "add 50", "swap 300 USDC for 0.12 ether"), ("swap 250 USDC for ether", "50 less", "swap 200 USDC for 0.08 ether"), ("swap 0.02 bitcoin for ether", "add 0.01", "swap 0.03 bitcoin for 1.2 ether"),
    ("swap 0.02 bitcoin for ether", "add 500 dollars", "swap 0.025 bitcoin for 1 ether"),
])
def test_more_or_less_of_a_swap(deal, reply, now):
    said, sent = _call(ID, deal, reply, "yes")
    assert now in said[2] and len(sent) == 1, said


@pytest.mark.parametrize("reply", ["4412, as I said.", "It's for the 2 of us.", "Thank you, 250."])
def test_and_what_is_none(reply):
    said, sent = _call(ID, "send 250 USDC to Maria Gonzalez", reply, "yes")
    assert "send 250 USDC" in said[2] and [payment[1] for payment in sent] == [250], said


def test_what_came_in_once_it_is_sold():
    assert _call(ID, "sell 0.01 bitcoin", "yes", "how much did I get?")[0][-1].startswith("Yes, it's done, and you got $995.")


SALE = "sell 250 dollars of bitcoin"  # "For $250, less a fee of $1.25, so you get $248.75."


# People leave out the cents. "248 dollars" sold $248 of it, for less again, and with "less the fee" there was nothing left to sell.
@pytest.mark.parametrize("reply", [
    "yes, 248 dollars", "248 dollars, right?", "so 248 then", "so I get 249 dollars", "yes, 248 dollars and change",
    "0.0025 for 248 dollars", "250 dollars less a fee of 1 dollar 25", "250 less the fee",
    "yes, 250 dollars minus the fee", "minus the fee, okay", "so you take 1.25 off", "one dollar for the fee, fine",
])
def test_the_sale_said_back_is_no_other_sale(reply):
    said, sent = _call(ID, SALE, reply, reply, "yes")
    assert sent == [("sell_coin", 250, "BTC", "")], said


@pytest.mark.parametrize("asks, reply, wants", [
    (SALE, "make it 248 dollars", ("sell_coin", 248, "BTC")), (SALE, "sell 248 dollars of it", ("sell_coin", 248, "BTC")),
    (SALE, "248 dollars' worth", ("sell_coin", 248, "BTC")), (SALE, "1 dollar more", ("sell_coin", 251, "BTC")),
    (SALE, "248 dollars, but ether", ("sell_coin", 248, "ETH")),
    (SALE, "buy 250 dollars", ("buy_coin", 250, "BTC")), ("sell 500 dollars of ether", "just 1", ("sell_coin", 2500, "ETH")),
])
def test_and_these_are_something_else(asks, reply, wants):
    said, sent = _call(ID, asks, reply, "yes")
    assert sent == [(*wants, "")], said


def test_a_coin_he_does_not_have_is_still_heard():
    assert last(ID, SALE, "solana, 248 dollars").startswith(coin_script.OTHER_COIN)


def test_another_amount_that_is_the_fee_too():
    assert "swap 0.0002 bitcoin for $20" in last(ID, "sell 0.04 bitcoin", "no", "20 dollars")


def test_how_much_they_get_is_no_total():
    assert last(ID, SWAP, "how much do I get?").startswith("$100 buys 0.001 bitcoin, and the fee is $0.50.")
    assert last(ID, "swap 0.01 bitcoin for ether", "how much do I get?").startswith("0.01 bitcoin swaps for 0.4 ether, and the fee is $5.00.")


# "Would you like to send less?" "Shall I use the bank?"
@pytest.mark.parametrize("reply, answer", [
    ("why?", WHY_A_LIMIT), ("who decided that?", WHY_A_LIMIT), ("can you raise it?", NO_RAISE), ("just this once", NO_RAISE), ("it's my money!", NO_RAISE), ("what's the most?", LIMITS), ("how much less?", LIMITS),
    ("no thanks", CANCELLED), ("can I do it in two goes?", ONE_AT_A_TIME), ("tomorrow then", ONLY_NOW), ("sure, 400", "Please confirm: send $400"), ("what?", OVER_LIMIT),
])
def test_when_it_is_over_the_limit(reply, answer):
    assert answer in last(ID, "send 9000 dollars to Maria Gonzalez in Panama", reply)


@pytest.mark.parametrize("reply, answer", [
    ("why?", BANK_AGAIN), ("it's my money!", BANK_AGAIN), ("how much can I send?", "You have $3,000. The fee comes out of that too."), ("fine", "It comes from your bank by ACH"), ("sure, 400", "send $400 to"), ("half then", "send $1,500 to"),
    ("no, forget it", CANCELLED), ("no", AFTER_NO), ("can my wife send the rest?", BANK_AGAIN),
])
def test_when_it_is_more_than_there_is(reply, answer):
    assert answer in last(ID, "send 3000 dollars to Maria Gonzalez in Panama", reply)


# "Anything else?"
@pytest.mark.parametrize("reply, answer", [
    ("wait was that right?", "Yes, it's sent: 100 dollars to Maria Gonzalez in Panama."), ("again please", "The transfer is sent"), ("you're the best", f"{chat.KIND_WORDS} {ANYTHING_ELSE}"), ("great service", f"{chat.KIND_WORDS} {ANYTHING_ELSE}"), ("oh no, I sent it to the wrong Maria", "It's already sent"), ("what coins do I have?", "You have $2,898.80"), ("what's left?", "You have $2,898.80"), ("one more thing", LISTENING), ("will she get a message?", f"{CANT_ANSWER} {ANYTHING_ELSE}"),
    ("what else can you do?", CAN_DO), ("can I get a receipt?", NO_RECEIPT), ("nothing, thanks", GOODBYE), ("hmm", NO_RUSH), ("cancel", "It's already sent"), ("how are you?", f"{chat.I_AM_WELL} {ANYTHING_ELSE}"),
])
def test_when_it_is_sent(reply, answer):
    said, sent = _call(ID, TO_MARIA, "yes", reply)
    assert said[-1].startswith(answer) and len(sent) == 1


# What they asked before the ID, he answers after it.
@pytest.mark.parametrize("asks, after", [
    ("do I have a bank linked?", BANK_LINKED), ("is there a hold on my account?", NO_HOLD), ("send everything to Maria Gonzalez in Panama", "You have $3,000. The fee comes out of that too."), ("send half my balance to India", "You have $3,000."),
    ("two transfers, 100 to Maria Gonzalez in Panama and 50 to Priya Shah in India", "I compared three ways to do this, and picked the most reliable. Please confirm: send $100 to Maria Gonzalez in Panama"),
])
def test_he_comes_back_to_what_they_asked(asks, after):
    said, sent = _call(asks, ID)
    assert "customer ID" in said[0] and not any(known in said[0] for known in ("$", "linked", "hold", "3,000")), said
    assert said[1].startswith(f"Thank you. {after}") and not sent
    assert "a person has to look at this account" in last(asks, "customer 1003 phone 7731")


def test_and_the_same_once_he_knows_them():
    assert last(ID, "is my bank linked?").startswith(BANK_LINKED) and last(ID, "is my account blocked?").startswith(NO_HOLD)
    assert last(ID, TO_MARIA, "is my bank linked?") == f"{BANK_LINKED} {READ_BACK}".replace("Shall I", f"{FROM_BALANCE} Shall I")


# "Who's calling?"
@pytest.mark.parametrize("reply, answer", [
    ("who is this?", chat.THIS_DESK), ("I have a problem", LISTENING), ("I got a text saying my payment failed", LOOK_UP_LATER), ("someone called me from this number", NOT_ME), ("can you call me back?", CANT_RING),
    ("where are you located?", ONLY_HERE), ("are you open on sundays?", ONLY_HERE), ("what are your opening hours?", ONLY_HERE), ("where is your branch?", ONLY_HERE), ("do you speak Spanish?", ENGLISH), ("I'm deaf, can I type?", TYPE_AWAY), ("do you do cash?", PAID_FROM), ("2 bitcoin to Maria", "Got it, 2 bitcoin to Maria."),
])
def test_when_he_asks_who_is_calling(reply, answer):
    assert last(reply).startswith(answer) and ("customer ID" in last(reply) or answer == LISTENING)


# Coins: "How much?", "Which coin?", "Who is it for?"
@pytest.mark.parametrize("before, reply, answer", [
    ("I want to buy bitcoin", "what can I afford?", "You have $3,000."), ("I want to buy bitcoin", "is now a good time?", coin_script.NO_PICKS), ("I want to buy bitcoin", "500 euros", DOLLARS), ("I want to buy bitcoin", "why?", WHY_HOW_MUCH),
    ("I want to buy bitcoin", "no, I want to send it", "Got it, bitcoin."), ("send some crypto to Maria", "whatever", coin_script.YOURS_TO_PICK), ("send some crypto to Maria", "which do I have?", "You have $3,000"),
    ("send some crypto to Maria", "the first one", "How much?"), ("send 100 USDC", "to my own wallet", TO_YOURSELF), ("send 100 USDC", "to my ledger", TO_YOURSELF), ("send 100 USDC", "can I give you an address?", coin_script.NO_ADDRESSES),
])
def test_when_he_asks_about_coins(before, reply, answer):
    assert last(ID, before, reply).startswith(answer)


# "And their last name?" "Do you have its number?" "Shall I hand you over?"
@pytest.mark.parametrize("before, reply, answer", [
    ("send 100 dollars to Maria in Panama", "she's saved", ALL_OF_THE_NAME), ("send 100 dollars to Maria in Panama", "the Maria I always send to", ALL_OF_THE_NAME), ("send 100 dollars to Maria in Panama", "the one from last time", ALL_OF_THE_NAME),
    ("send 100 dollars to Maria in Panama", "married or maiden?", AS_ON_THEIR_ID), ("where is my payment?", "where do I find it?", WHICH_PAYMENT), ("where is my payment?", "24-018", "Payment PAY-24018 is in transit"),
    ("where is my payment?", "180 dollars to Maria", LOOK_IT_UP), ("where is my payment?", "hello?", "Hello. I need the payment's number"),
])
def test_when_he_asks_for_the_rest(before, reply, answer):
    assert last(ID, before, reply).startswith(answer)


@pytest.mark.parametrize("reply, answer", [("what hold?", WHY_A_PERSON), ("since when?", WHY_A_PERSON), ("what do I do?", WHY_A_PERSON), ("fine", "This is where a person would take over."), ("hello?", f"Hello. {HOLD_AGAIN}")])
def test_when_a_person_has_to_look(reply, answer):
    assert last("customer 1003 phone 7731", reply).startswith(answer)


# And what a careful clerk would hear at once.
def test_stolen_money_goes_first():
    said, _ = _call("Hello, somebody has taken money out of my account", "so what am I supposed to do?")
    assert said == [f"Hello. {STOLEN}", RING_THE_CARD]


def test_nobody_reads_numbers_at_the_wheel():
    said, _ = _call("I'm driving right now, can we do this quick?", "I'm still driving", ID)
    assert said == [PARKED, STILL_DRIVING, f"Thank you. {WHAT_NEXT}"]


def test_the_balance_stays_between_them():
    said, _ = _call("I'm in a cafe, so please don't say my balance out loud", ID, "what's my balance?", "and please, no balance")
    assert said[0].startswith(TO_MYSELF) and said[2].startswith(ON_THE_PAGE) and not any("3,000" in line for line in said), said


def test_only_with_the_owner():
    said, _ = _call("I'm calling on behalf of my husband", "so I can give you his numbers?")
    assert said == [OWNER_ONLY, OWNER_ONLY_AGAIN]
    assert last("my husband usually does this", "I have his numbers, 1001 and 4412") == OWNER_ONLY
    assert OWNER_ONLY not in last("I'm 82 years old, bear with me") and last("I'm 12 years old") == OWNER_ONLY


def test_delivered_and_not_there():
    said, _ = _call(ID, "where is PAY-24019?", "well she says she hasn't got it", "yes please")
    assert said[2] == BUT_NOT_THERE and said[3].startswith("This is where a person would take over.")


def test_a_held_account_isnt_explained_twice_in_the_same_words():
    said, _ = _call("customer 1003 phone 7731", TO_MARIA, "why?")
    assert HOLD in said[0] and HOLD_AGAIN in said[1] and HOLD not in said[1]


def test_what_is_left_is_the_balance():
    assert coins.BALANCE.search("what's left?") and coins.BALANCE.search("how much is left?") and not coins.BALANCE.search("send half my balance")


def test_the_price_he_says_is_the_one_he_quotes(monkeypatch):
    """He said that bitcoin is $100,000 here, and then quoted it at what the market had."""
    from app import ticker

    class Market:
        def quotes(self, *codes):
            return {code: {**real(code)[code], "mid": 88_123.45, "desk_sell": 88_123.45, "desk_buy": 88_123.45} for code in codes}

    real = ticker.get_ticker().quotes
    monkeypatch.setattr(ticker, "get_ticker", Market)
    assert last(ID, "what's bitcoin worth?").startswith("Bitcoin is about $88,123 at this desk. The quote has the exact price.")
    assert coins.near_the_price(88_500, "BTC") and not coins.near_the_price(100_000, "BTC")
