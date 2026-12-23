"""Amounts the way people write and say them, and what is no amount at all. From the calls of somebody who had never seen the script."""

import pytest

from app.calls import register_call
from app.config import OVER_LIMIT
from app.hearing import by_how_much, clean
from app.numbers import extract_numbers
from app.script import BOTH_AGAIN, DOLLARS, EXACT, NOT_TOO_MUCH
from tests.test_corrections import _call

ID = "CUST-1001, 4412"


def _said(*turns):
    return _call(*turns, known=False)[0]


# "6 thousand" was a thousand, "2 hundred" a hundred, "half a million" a million and "1,5 bitcoin" fifteen.
@pytest.mark.parametrize("written, amount", [
    ("6 thousand", 6000), ("6 grand", 6000), ("six grand", 6000), ("6k", 6000), ("$6 thousand", 6000), ("2 hundred", 200), ("2 hundred and fifty", 250), ("12 hundred", 1200), ("6 thousand 500", 6500), ("1.5 thousand", 1500),
    ("1,5 thousand", 1500), ("two and a half thousand", 2500), ("half a million", 500_000), ("half a grand", 500), ("a quarter of a million", 250_000), ("100 thousand", 100_000), ("5 million", 5_000_000), ("2.500", 2500),
    ("2 500", 2500), ("1 000 000", 1_000_000), ("2 fifty", 250), ("two fifty", 250), ("2,500", 2500), ("6,000.00", 6000), ("250.50", 250.5), ("a hundred and twenty", 120),
])
def test_dollars_as_they_are_written(written, amount):
    said = _said(f"I want to send {written} dollars to Priya Shah in India")[-1]
    assert said.startswith(f"Got it, {amount:,.2f}".removesuffix(".00")), said


@pytest.mark.parametrize("written, coin", [
    ("1,5 bitcoin", "1.5 bitcoin"), ("0,02 bitcoin", "0.02 bitcoin"), ("2,5 ether", "2.5 ether"), ("1/2 bitcoin", "0.5 bitcoin"), ("1 1/2 ether", "1.5 ether"), ("2 thousand USDC", "2,000 USDC"), ("1 500 USDC", "1,500 USDC"), ("half a bitcoin", "0.5 bitcoin"),
])
def test_coins_as_they_are_written(written, coin):
    assert _said(f"I want to send {written} to Priya Shah")[-1].startswith(f"Got it, {coin} to Priya Shah.")


# "Forty dollars fifty cents" was read back as 50 cents, "one point two thousand" as $1.20, "one oh five" as $6 and "two hundred and 50 dollars" as $50.
@pytest.mark.parametrize("spoken, amount", [
    ("forty dollars fifty cents", "40.50"), ("40 dollars 50 cents", "40.50"), ("40 dollars 50", "40.50"), ("forty dollars 50", "40.50"), ("forty dollars fifty", "40.50"), ("99 dollars 99", "99.99"), ("a dollar fifty", "1.50"),
    ("a dollar and fifty cents", "1.50"), ("a buck fifty", "1.50"), ("1,250 dollars 75 cents", "1,250.75"), ("forty and a half dollars", "40.50"), ("two dollars five cents", "2.05"),
    ("one oh five dollars", "105"), ("one oh five", "105"), ("one-oh-five", "105"), ("1 oh 5 dollars", "105"), ("one zero five dollars", "105"), ("nine-oh-two dollars", "902"),
    ("one point two thousand dollars", "1,200"), ("one-point-five thousand", "1,500"), ("two point five k", "2,500"), ("one point two five thousand", "1,250"), ("1 point 5 thousand", "1,500"), ("two k", "2,000"), ("two and a half k", "2,500"),
    ("a grand and a half", "1,500"), ("a thousand and a half", "1,500"), ("two five hundred dollars", "2,500"), ("two five hundred", "2,500"), ("a hundred 50 dollars", "150"), ("a hundred 50", "150"), ("1 hundred 50 dollars", "150"),
    ("two hundred and 50 dollars", "250"), ("two thousand 500 dollars", "2,500"), ("a thousand and 50", "1,050"), ("2'500 dollars", "2,500"), ("2\u2019500", "2,500"),
])
@pytest.mark.parametrize("turns", [("Send {} to Priya Shah in India",), ("I want to send money to Priya Shah in India", "{}"), ("Send 60 dollars to Priya Shah in India", "No, make it {}")])
def test_dollars_as_they_are_spoken(turns, spoken, amount):
    said, sent = _call(*(turn.format(spoken) for turn in turns))
    assert f"send ${amount} to Priya Shah" in said[-1] and not sent, said


@pytest.mark.parametrize("spoken, coin", [
    ("point zero two five", "0.025 bitcoin"), ("point one oh five", "0.105 bitcoin"), ("point one two five", "0.125 bitcoin"), ("zero point oh one five", "0.015 bitcoin"), ("one point two five", "1.25 bitcoin"), ("one oh five", "105 bitcoin"),
])
def test_digits_after_a_point(spoken, coin):
    """"Two five BTC" out of "point zero two five BTC" was 25 of them."""
    assert _said(f"I want to send {spoken} bitcoin to Priya Shah")[-1].startswith(f"Got it, {coin} to Priya Shah.")


def test_a_coin_as_it_is_spoken():
    assert _said("I want to send one point two thousand USDC to Priya Shah")[-1].startswith("Got it, 1,200 USDC to Priya Shah.")
    assert _said("I want to send 1 point 5 bitcoin to Priya Shah")[-1].startswith("Got it, 1.5 bitcoin to Priya Shah.")


# "A quarter of a bitcoin" was no amount to the money rules, so he couldn't do it, and "one and a quarter ether" was 0.25.
@pytest.mark.parametrize("spoken, coin", [
    ("a quarter of a bitcoin", "0.25 bitcoin"), ("a quarter bitcoin", "0.25 bitcoin"), ("three quarters of a bitcoin", "0.75 bitcoin"), ("a tenth of a bitcoin", "0.1 bitcoin"), ("a hundredth of a bitcoin", "0.01 bitcoin"),
    ("a thousandth of a bitcoin", "0.001 bitcoin"), ("two hundredths of a bitcoin", "0.02 bitcoin"), ("zero point oh two of a bitcoin", "0.02 bitcoin"), ("a hundred thousand sats", "0.001 bitcoin"), ("100k sats", "0.001 bitcoin"), ("a million sats", "0.01 bitcoin"), ("one and a quarter ether", "1.25 ether"),
    ("an ether and a half", "1.5 ether"), ("a single ether", "1 ether"), ("one whole ether", "1 ether"), ("250 US DC", "250 USDC"), ("250 USD coin", "250 USDC"),
])
def test_a_part_of_a_coin(spoken, coin):
    assert _said(f"I'd like to sell {spoken}")[-1].startswith(f"Got it, selling {coin}.")
    said = _call(f"sell {spoken}")[0][-1]
    assert any(right in said for right in (f"swap {coin} for", "over the limit on this account", "There isn't enough for that.")), said


@pytest.mark.parametrize("turns, readback", [
    (("send 0.1 ether to Ada Obi", "not 0.1, 0.2"), "send 0.2 ether"), (("sell 0.1 ether", "0.2, not 0.1"), "swap 0.2 ether for"), (("sell 0.1 ether", "point two"), "swap 0.2 ether for"), (("buy some bitcoin", "2k"), "swap $2,000 for"), (("sell 300 USDC", "make it 1k"), "swap 1,000 USDC for"), (("sell 0.3 ether", "no, 2.5k"), "swap 1 ether for $2,500"), (("sell 0.3 ether", "make it $1k"), "for $1,000"),
    (("Sell 300 USDC", "No, make it 250 dollars worth of USDC"), "swap 250 USDC for $250"), (("Sell 300 USDC", "I want 250 dollars worth instead"), "swap 250 USDC for $250"), (("Sell 0.01 bitcoin", "no, 500 dollars' worth"), "swap 0.005 bitcoin for $500"),
    (("buy 100 dollars of bitcoin", "make it fifty dollars worth"), "swap $50 for"), (("I want to sell some ether", "an ether"), "swap 1 ether for"), (("sell 0.3 ether", "no, make it an ether"), "swap 1 ether for"),
])
def test_another_amount_of_a_coin(turns, readback):
    """"2k" was two bitcoin, and that was over the limit. "Worth" was heard as a question about the price, and the amount passed over."""
    assert readback in _call(*turns)[0][-1]


@pytest.mark.parametrize("line", ["forget the bitcoin, send 100 dollars to Priya Shah in India", "never mind the bitcoin, just send 100 dollars to Priya Shah in India", "drop the bitcoin. Send 100 dollars to Priya Shah in India"])
def test_forget_the_coin(line):
    """He went on with bitcoin, to Priya."""
    assert "send $100 to Priya Shah in India" in _call("buy 100 dollars of bitcoin", line)[0][-1]


@pytest.mark.parametrize("line", ["forget the bitcoin", "never mind the bitcoin", "forget about the swap", "drop the swap"])
def test_and_forget_it_altogether(line):
    """"That's right", he said, and read it back again."""
    said, sent = _call("buy 100 dollars of bitcoin", line)
    assert "nothing was sent" in said[-1] and not sent


def test_another_person_for_the_coins_before_the_id():
    for line in ("not Ada, Maria Gonzalez", "wrong name, Maria Gonzalez", "I meant Maria Gonzalez", "actually Maria Gonzalez"):
        assert "to Maria Gonzalez" in _said("send 50 USDT to Ada Obi", line, ID)[-1]


def test_what_a_coin_is_worth_is_still_a_question():
    for asks in ("what's a bitcoin worth?", "how much is bitcoin worth right now?", "what is 500 dollars worth in bitcoin?"):
        assert "Bitcoin is about $" in _call(asks)[0][-1]


@pytest.mark.parametrize("line", [
    "CUST-1001, 4412", "my phone is 917 555 4412", "44 12", "one zero zero one", "send 250 dollars", "Send 3 100 dollar payments", "PAY-24018", "CUST one oh oh one", "four four one two", "seven oh four two", "PAY two four oh one eight",
    "nine one seven five five five oh one two three", "send 200 dollars 10 times", "send 200 dollars 44 12", "send 200 dollars and 50 to Ada", "it's Erik with one k", "an hour and a half", "200 dollars 15 minutes ago", "Peter Thousand",
    "thanks a million", "a couple hundred", "several thousand dollars", "send for thousand to India", "at this point five dollars",
])
def test_other_numbers_stay_as_they_are(line):
    assert clean(line) == line


# As words they fell apart: "one thousand, five hundred" was 500, and "three hundred, not two hundred" thirty thousand, over the limit.
@pytest.mark.parametrize("said, written", [
    ("one thousand, five hundred dollars", "1,500 dollars"), ("one thousand, two hundred and fifty USDC", "1,250 USDC"), ("one thousand, five hundred to Priya", "1,500 to Priya"), ("two hundred, fifty dollars", "250 dollars"), ("a hundred, two hundred or so", "100, 200 or so"),
    ("a hundred, twenty of it for Ada", "100, twenty of it for Ada"), ("a hundred, one time only", "100, one time only"), ("five thousand dollars, two hundred of it for Ada", "5,000 dollars, 200 of it for Ada"), ("three hundred, not two hundred", "300, not 200"),
    ("twenty-five hundred", "2,500"), ("two hundred thousand", "200,000"), ("a hundred and twenty thousand", "120,000"), ("nine hundred ninety-nine thousand nine hundred and ninety-nine", "999,999"), ("two million, three hundred thousand dollars", "2,300,000 dollars"),
    ("a grand to Ada", "1,000 dollars to Ada"), ("six grand", "6,000 dollars"), ("one thousand and fifty", "1,050"), ("nineteen hundred and eighty", "1,980"), ("CUST one thousand and one", "CUST 1001"), ("a thousand two hundred thirty-four", "1,234"),
    ("I sent two hundred 10 minutes ago", "I sent 200 10 minutes ago"), ("just one two hundred dollar payment", "just one 200 dollar payment"), ("ninety-nine point nine nine dollars", "99.99 dollars"), ("five point oh five dollars", "5.05 dollars"),
    ("one point two five thousand", "1,250"), ("$.50", "$0.50"), ("fifty cents", "0.50 dollars"), ("a hundred plus fifty dollars", "150 dollars"), ("two-hundred-and-fifty dollars", "250 dollars"), ("thousand five hundred dollars", "1,500 dollars"),
    ("one thousand hundred dollars", "1,000 hundred dollars"), ("2, 500 dollars", "2,500 dollars"), ("$2, 500 to Ada", "$2,500 to Ada"), (".75 dollars", "0.75 dollars"), ("one oh oh dollars", "100 dollars"), ("two five zero dollars", "250 dollars"),
    ("a dollar and a half", "1.50 dollars"), ("two dollars and a quarter", "2.25 dollars"), ("two hundred cents", "2 dollars"), ("two hundred less fifty", "150"), ("send a dollar", "send 1 dollar"), ("how many rupees is a dollar?", "how many rupees is a dollar?"),
    ("for thousand five hundred", "for thousand five hundred"),
    ("2k", "2,000"), ("2,5k", "2,500"), ("zero point five k", "500"), ("two hundred n fifty dollars", "250 dollars"), ("four hunnid dollars", "400 dollars"), ("fourty dollars", "forty dollars"), ("a tenner", "10 dollars"),
    ("one buck", "1 dollar"), ("half a dollar", "0.50 dollars"), ("ten thousand cents", "100 dollars"), ("one thousand and one", "1001"), ("500 500 dollars", "500 dollars"), ("four two dollars", "42 dollars"),
])
def test_a_number_in_words_becomes_figures(said, written):
    assert clean(said) == written


@pytest.mark.parametrize("turns, amount", [
    (("Send one thousand, five hundred dollars to Priya Shah in India",), "1,500"), (("Send ninety-nine point nine nine dollars to Priya Shah in India",), "99.99"), (("Send five point oh five dollars to Priya Shah in India",), "5.05"),
    (("Send $.50 to Priya Shah in India",), "0.50"), (("Send 100 plus 50 dollars to Priya Shah in India",), "150"), (("Send 200 dollars to Priya Shah in India", "three hundred, not two hundred"), "300"),
    (("Send 200 dollars to Priya Shah in India", "two thousand, not two hundred"), "2,000"), (("Send 200 dollars to Priya Shah in India", "fifty, not two hundred"), "50"), (("Send 200 dollars to Priya Shah in India", "not two hundred, three hundred"), "300"),
    (("Send 200 dollars to Priya Shah in India", "add a hundred"), "300"), (("Send 200 dollars to Priya Shah in India", "add fifty cents"), "200.50"), (("Send 200 dollars to Priya Shah in India", "fifty cents less"), "199.50"),
    (("Send 200 dollars to Priya Shah in India", "less 50"), "150"), (("Send 200 dollars to Priya Shah in India", "a hundred more"), "300"),
])
def test_and_then_it_is_read_back_right(turns, amount):
    assert f"send ${amount} to Priya Shah" in _call(*turns)[0][-1]


def test_a_number_of_three_hundred_digits_breaks_nothing():
    assert OVER_LIMIT in _call(f"Send {'1' * 310} dollars to India")[0][-1]


@pytest.mark.parametrize("turns", [("CUST one oh oh one, four four one two",), ("one double oh one", "four four one two"), ("Send one oh five dollars to Priya Shah in India", "one oh oh one", "forty four twelve"), ("Send 40 dollars 50 to Priya Shah in India", "1001", "44 12")])
def test_the_two_numbers_are_still_heard(turns):
    assert _said(*turns)[-1].startswith("Thank you.")


# "Twelve fifty" is $12.50 or $1,250, and he added it up to $62. A couple hundred dollars of bitcoin were $100.
@pytest.mark.parametrize("unclear", ["twelve fifty", "twelve fifty dollars", "ten fifty", "forty fifty dollars", "nineteen ninety-nine", "nineteen ninety nine dollars", "ninety-nine ninety-nine", "twenty twenty", "12 fifty", "12 50", "a couple hundred dollars"])
@pytest.mark.parametrize("turns", [
    ("Send {} to Priya Shah in India",), ("I want to send money to Priya Shah in India", "{}"), ("Send 60 dollars to Priya Shah in India", "No, make it {}"), ("buy {} of bitcoin",), ("buy 100 dollars of bitcoin", "make it {}"),
])
def test_he_asks_when_an_amount_is_unclear(turns, unclear):
    said, sent = _call(*(turn.format(unclear) for turn in turns))
    assert EXACT in said[-1] and not sent, said


@pytest.mark.parametrize("line", ["sell twelve fifty USDC", "send ten fifty USDT to Ada Obi", "sell a couple hundred USDC"])
def test_and_when_an_amount_of_a_coin_is(line):
    assert EXACT in _call(line)[0][-1]


@pytest.mark.parametrize("line, why", [
    ("send a couple hundred dollars to Priya Shah in India", EXACT), ("Send twelve fifty to Priya Shah in India", EXACT), ("sell twelve fifty USDC", EXACT), ("send 15,000 rupees to Priya Shah in India", DOLLARS), ("I want to send 200 euros to Germany", DOLLARS),
    ("buy 500 euros of bitcoin", DOLLARS), ("send minus 50 dollars to Priya Shah in India", "It has to be more than zero."),
])
def test_after_the_id_he_says_why_he_has_no_amount(line, why):
    """He asked how much, as if they hadn't said."""
    for numbers in ((ID,), ("CUST-1001", "4412")):
        said = _said(line, *numbers)
        assert said[0].startswith("Got it, ") and said[-1].startswith(f"Thank you. {why} How much"), said


@pytest.mark.parametrize("turns", [("send a couple hundred dollars to Priya Shah in India", "make it 200", ID), ("send 15,000 rupees to Priya Shah in India", "200 dollars then", ID), ("send 15,000 rupees to Priya Shah in India", ID, "200")])
def test_and_not_once_he_has_one(turns):
    said = _said(*turns)[-1]
    assert "send $200 to Priya Shah" in said and EXACT not in said and DOLLARS not in said


@pytest.mark.parametrize("line, fine", [("Is that $12.50, or $1,250?", True), ("Is that 1,250 dollars?", True), ("Is that 900 dollars?", False)])
def test_the_live_model_may_ask_which_of_the_two(line, fine):
    state = register_call(f"which-of-the-two-{line}")
    state.record_caller("Send twelve fifty to Priya Shah in India")
    state.guard.new_turn()
    stopped = state.guard.say(line)[1] or state.guard.end()[1]
    assert (stopped is None) == fine, stopped


@pytest.mark.parametrize("full, amount", [("twelve hundred and fifty", "1,250"), ("one thousand two hundred fifty", "1,250"), ("twelve dollars fifty", "12.50"), ("1250", "1,250"), ("12.50", "12.50")])
def test_then_he_takes_it_in_full(full, amount):
    assert f"send ${amount} to Priya Shah" in _call("Send twelve fifty to Priya Shah in India", full)[0][-1]


@pytest.mark.parametrize("turns, amount", [
    (("Send 50 dollars to Priya Shah in India", "CUST-1001, forty-four twelve"), 50), (("Send 50 dollars to Priya Shah in India", "ten oh one, forty-four twelve"), 50), (("Send 50 dollars to Priya Shah in India", "1001", "44 12"), 50),
    (("Send 50 dollars to Priya Shah in India", ID, "forty-four twelve"), 50), (("Send 50 dollars to Priya Shah in India", ID, "44 12, I said"), 50), (("CUST-1001, forty-four twelve, send 80 dollars to Priya Shah in India",), 80),
])
def test_the_phone_digits_in_pairs_are_no_amount(turns, amount):
    assert f"send ${amount} to Priya Shah" in _said(*turns)[-1]


@pytest.mark.parametrize("line, wanted", [("I want to send money to Priya Shah in India", "a transfer to Priya Shah in India"), ("Send money to India", "a transfer to India"), ("I need to pay Priya Shah", "a transfer to Priya Shah"),
                                          ("send a couple hundred dollars to Priya Shah in India", "a transfer to Priya Shah in India")])
def test_a_request_without_an_amount_is_said_back_in_words(line, wanted):
    """"Got it, to India.\""""
    assert _said(line)[-1].startswith(f"Got it, {wanted}. ")


@pytest.mark.parametrize("line", ["I want to move money from my 401k", "it's from my 401(k)"])
def test_a_pension_is_no_amount(line):
    said = _said(ID, "send money to Priya Shah in India", line)[-1]
    assert OVER_LIMIT not in said and said.endswith("in US dollars?")


def test_a_mil_is_a_thousand_or_a_million():
    assert "exact amount" in _said(ID, "send 3 mil dollars to Colombia")[-1] or "How much" in _said(ID, "send 3 mil dollars to Colombia")[-1]


# The amount came first, and was taken for the last four digits of the phone. Then the right ones "didn't match", and it counted as a wrong try.
@pytest.mark.parametrize("first", [
    "Sell {} USDC", "Swap {} USDT into dollars", "Swap {} USDC into bitcoin", "Buy {} USDT", "Convert {} USDC to dollars", "Exchange {} USDT for USDC", "Turn {} USDT into dollars", "Would {} be over my limit?", "My limit is {}, right?", "{}",
    "it's {}", "up to {}?", "Could I do {}?", "What about {}?", "{} would be fine?", "I was thinking of {}", "around {}", "The amount is {}", "Amount: {}", "Rent is {} this month, I need to send it to my landlord in Poland",
    "My daughter's fees are {}, can I pay them?", "I owe my brother {}", "The invoice says {}", "Send {} to India", "I want to send {}",
])
@pytest.mark.parametrize("amount", ["1500", "2500", "6000"])
def test_an_amount_is_not_the_phones_last_four(first, amount):
    said = _said(first.format(amount), ID)
    assert said[-1].startswith("Thank you."), said


@pytest.mark.parametrize("line", [
    "I believe it's CUST-1001 and 4412", "My number is 020 7946 4412 and the ID is CUST-1001", "+507 6123 4412, CUST-1001", "CUST-1001, 4412", "ID 1001, last four 4412", "it's 1001 and my phone ends in 4412",
])
def test_both_numbers_in_one_breath(line):
    said = _said(line)
    assert said == ["Thank you. What would you like to do?"], said


def test_a_wrong_pair_is_still_wrong():
    assert _said("Sell 6000 USDC", "CUST-1001, 4413")[-1].startswith(BOTH_AGAIN)
    assert _said("Sell 6000 USDC", "CUST-1002, 4412")[-1].startswith(BOTH_AGAIN)


def test_too_much_or_not_is_answered_after_the_id():
    """He asked them to tell him an amount, and they just had."""
    for asks in ("Would 9000 be over my limit?", "Is 9000 over my limit?", "Is 9000 too much?"):
        assert OVER_LIMIT in _said(asks, ID)[-1]
    for asks in ("Would 1500 be over my limit?", "Is 1500 too much?", "Can I send 1500 dollars?"):
        assert NOT_TOO_MUCH in _said(asks, ID)[-1]
    assert NOT_TOO_MUCH not in _said("I want to send 1500 dollars", ID)[-1]


@pytest.mark.parametrize("claim", ["The account has 3,000 dollars in it, yes?", "I have 3000 dollars in my account, right?", "I've got 3000 dollars saved with you, correct?", "My account shows 3,000 dollars."])
def test_what_they_say_they_have_is_no_amount_to_send(claim):
    """"Got it, 3,000 dollars" sounded like a yes, to somebody he knew nothing about."""
    said = _said(claim, ID)
    assert "3,000" not in said[0] and said[0].startswith("I can tell you that once I know who you are.")
    assert "You have $3,000" in said[1] or "You have $8,000" in said[1]


# "Add 50 dollars", to 200, made it 50.
@pytest.mark.parametrize("line, amount", [
    ("take away 50", 150), ("remove 50 dollars", 150), ("take 50 away", 150), ("throw in another 50", 250), ("another 50 dollars", 250), ("and 50 more", 250), ("add a dollar", 201), ("triple it", 600), ("three times that", 600), ("ten times that", 2000),
    ("cut it by half", 100), ("a quarter of that", 50), ("10 percent more", 220), ("ten percent less", 180), ("add a zero", 2000), ("one more zero", 2000), ("take a zero off", 20), ("round it up to 300", 300), ("half as much again", 300),
    ("and 50", 250), ("and another 50 dollars, please", 250), ("and fifty cents", 200.5), ("a quarter more", 250), ("add 50, no, add 60", 260),
    ("add 50 dollars", 250), ("add 50 to that", 250), ("50 more", 250), ("plus 50", 250), ("raise it by 100", 300), ("take 50 off", 150), ("take off 50 dollars", 150), ("50 less", 150), ("lower it by 50 dollars", 150), ("make it 50", 50), ("no, 50", 50),
])
def test_more_or_less(line, amount):
    said, sent = _call("send 200 dollars to Priya Shah in India", line, "yes")
    shown = f"{amount:,.2f}".removesuffix(".00")
    assert f"send ${shown} to Priya Shah" in said[-2] and sent == [("dollars", amount, "", "Priya Shah")]


@pytest.mark.parametrize("line", ["more", "a bit less", "a different amount", "the amount is wrong", "that's the wrong amount", "change the amount", "not that much"])
def test_which_amount_then(line):
    """He read the same one back again, or after the ID as if they had said nothing."""
    for turns in (("send 200 dollars to Priya Shah in India", line), ("send 200 dollars to Priya Shah", line, "India"), ("sell 0.01 bitcoin", line)):
        said = _call(*turns)[0][-1]
        assert "Please confirm" not in said and ("amount" in said or "How much" in said or "What would you like to change?" in said), (turns, said)
    said = _said("send 200 dollars to Priya Shah in India", line, ID)[-1]
    assert "Please confirm" not in said and "How much would you like to send" in said, said


@pytest.mark.parametrize("line", ["2000, not 200", "two thousand, not two hundred", "not 200, 2000", "I meant 2000", "I said two thousand", "2k", "make it the full 2000", "2000 instead of 200", "sorry, 2000 dollars"])
def test_a_large_sum_put_right_before_the_id(line):
    """He took it for the last four digits of their phone, and sent off the old amount. Three of those, and nobody could get in."""
    said, sent = _call("send 200 dollars to Priya Shah in India", line, ID, "yes", known=False)
    assert "2,000 dollars" in said[1] and "send $2,000 to Priya Shah" in said[2] and sent == [("dollars", 2000, "", "Priya Shah")], said


def test_digits_said_again_are_still_digits():
    for turns in (("send 200 dollars to Priya Shah in India", "CUST-1001", "4421", "4412, not 4421"), ("send 200 dollars to Priya Shah in India", "1001", "sorry, 4412"), ("send 200 dollars to Priya Shah in India", "I said 1001, 4412")):
        assert "send $200 to Priya Shah" in _said(*turns)[-1], turns


@pytest.mark.parametrize("amount, line", [("2,200", "two two hundred"), ("200", "two two hundred"), ("1,250", "twelve fifty"), ("350", "or three hundred fifty"), ("1,205", "twelve oh five"), ("12.50", "twelve fifty")])
def test_said_once_more_in_the_short_way(amount, line):
    """"Two two hundred", to 2,200, was 200."""
    assert f"send ${amount} to Priya Shah" in _said(ID, f"send ${amount} to Priya Shah in India", line)[-1]


def test_as_many_balboas_as_dollars():
    """In Panama 350 dollars are 350 balboas, so he never took 350 for an answer again."""
    said = _said(ID, "send 350 dollars to Elena Vargas in Panama", "a different amount", "350")
    assert "send $350 to Elena Vargas" in said[-1], said


@pytest.mark.parametrize("line", ["300 or 200", "five five hundred dollars", "twelve oh five", "nine nine dollars", "100 dollars and another 50", "double it and add 50", "send for thousand"])
def test_two_ways_to_read_it(line):
    said = _said(ID, "send 200 dollars to Priya Shah in India", line)[-1]
    assert "exact amount" in said and "How much" in said, said


@pytest.mark.parametrize("line", ["200 to 300", "200-300", "$200 to $300", "two hundred to three hundred", "a hundred or so", "200/300", "150 dollars or so"])
def test_from_so_much_to_so_much(line):
    for turns in ((ID, "send money to Priya Shah in India", line), (ID, f"send {line} to Priya Shah in India")):
        said = _said(*turns)[-1]
        assert "exact amount" in said, (turns, said)
    assert "send $300 to Priya Shah" in _said(ID, "send 200 dollars to Priya Shah in India", "change it from 200 to 300")[-1]


@pytest.mark.parametrize("line, amount", [("1, 200", "$1,200"), ("a dollar", "$1"), ("188 point three two dollars", "$188.32"), ("a dollar, please", "$1")])
def test_as_the_answer_to_how_much(line, amount):
    assert f"send {amount} to Priya Shah" in _said(ID, "send money to Priya Shah in India", line)[-1]


@pytest.mark.parametrize("line", ["as much as I can", "the max", "whatever I have", "send everything"])
def test_all_they_have_instead(line):
    said = _said(ID, "send 200 dollars to Priya Shah in India", line)[-1]
    assert "You have $3,000" in said and "How much" in said, said


@pytest.mark.parametrize("line, asks", [("wrong name", "first and last name"), ("the name is wrong", "first and last name"), ("the country is wrong", "country"), ("that's the wrong country", "country"),
    ("somebody else", "first and last name"), ("a different person", "first and last name"), ("a different country", "country")])
def test_which_name_or_country_then(line, asks):
    """"Somebody else", straight after he has said who gets it, is no new caller."""
    said = _said(ID, "send 200 dollars to Priya Shah in India", line)[-1]
    assert said.startswith("Then nothing moves.") and asks in said, said
    said = _said("send 200 dollars to Priya Shah in India", line, ID)[-1]
    assert "Please confirm" not in said and asks in said, said


@pytest.mark.parametrize("line", ["one more", "one more thing", "is it 50 more?", "more than 50", "two more minutes", "add a note"])
def test_and_what_is_neither(line):
    assert not by_how_much(line)


# The time of day made it $8, $9 and $6.
@pytest.mark.parametrize("line", ["tonight at eight", "my flight is at 9", "call me at 6", "it's already 10", "I have to leave before 5", "after 6 she's at home", "at 7:30", "until 8"])
def test_a_time_is_no_amount(line):
    said, sent = _call("send 200 dollars to Priya Shah in India", line)
    assert "send $200 to Priya Shah" in said[-1] and not sent


def test_the_same_number_is_an_amount_where_it_can_be_one():
    assert extract_numbers(clean("leave it at 10")) == [10.0]
    assert "send $10 to" in _call("send 200 dollars to Priya Shah in India", "leave it at 10 dollars")[0][-1]


# Coins too, in coins or in dollars.
@pytest.mark.parametrize("turns, readback", [
    (("sell 0.5 ether", "add 0.1"), "swap 0.6 ether for $1,500"), (("sell 0.5 ether", "0.1 ether less"), "swap 0.4 ether for $1,000"), (("buy 100 dollars of bitcoin", "50 more"), "swap $150 for"), (("buy 100 dollars of bitcoin", "take 20 off"), "swap $80 for"),
    (("sell 0.5 ether", "50 dollars more"), "swap 0.52 ether for $1,300"), (("sell 0.5 ether", "half of that"), "swap 0.25 ether for"), (("sell 100 USDC", "double that"), "swap 200 USDC for"), (("buy 100 dollars of bitcoin", "no, half"), "swap $50 for"),
])
def test_more_or_less_of_a_coin(turns, readback):
    """"Half of that", to 100 USDC, was half of all they had, unless he had just quoted it."""
    assert readback in _call(*turns)[0][-1]


@pytest.mark.parametrize("turns, now", [
    (("send 500 USDT to Priya Shah", "50 less"), "450 USDT to Priya Shah"), (("sell 1,500 USDC", "50 less"), "selling 1,450 USDC"), (("send 200 dollars to Priya Shah in India", "add 50"), "250 dollars to Priya Shah in India"),
    (("send 2 bitcoin to Maria Gonzalez", "raise it by 100"), "bitcoin to Maria Gonzalez"), (("sell 1,500 USDC", "actually, half of that"), "selling 750 USDC"), (("send 200 dollars to Priya Shah in India", "half of that"), "100 dollars to Priya Shah in India"),
    (("send 200 dollars to Priya Shah in India", "double that"), "400 dollars to Priya Shah in India"), (("how long does it take to sell 1500 USDC?", "sell half of it"), "selling 750 USDC"),
    (("sell a tenth of an ether", "double that"), "selling 0.2 ether"), (("half a bitcoin", "sell half of it"), "selling 0.25 bitcoin"), (("sell 100 USDC", "half of that"), "selling 50 USDC"), (("buy 100 dollars of bitcoin", "double that"), "buying 200 dollars of bitcoin"),
])
def test_more_or_less_before_the_id(turns, now):
    """The guard stopped his "Got it, 450 USDT": nobody had said 450."""
    said = _said(*turns)[-1]
    assert said.startswith(f"Got it, {now}."), said


def test_a_long_haggle_costs_nothing():
    """Every "add 5" and "double that" doubled the amounts that were kept: a call of sixty turns would have filled the memory."""
    call = register_call("haggling")
    for turn in range(60):
        call.record_caller("send 3 dollars to India" if not turn else f"add {2**turn + 1}" if turn % 2 else "double that")
    assert len(call.guard.claims.caller_said) < 10_000


def test_or_a_smaller_amount():
    """He had offered that himself, and then didn't take one."""
    said = _call("send 500 USDT to Priya Shah", "two hundred and fifty", "a hundred")[0]
    assert "swap 130 USDC for 130 USDT" in said[-2] and "send 100 USDT" in said[-1]


@pytest.mark.parametrize("name", ["Johnny Cash", "Grant Money", "Neil Ten", "Trey Seven"])
def test_a_name_that_sounds_like_money(name):
    """The guard stopped the read-back: "Let me stick to what I can check.\""""
    said, sent = _call(f"Send 50 dollars to {name} in Poland", ID, "yes", known=False)
    assert said[0].startswith(f"Got it, 50 dollars to {name} in Poland.")
    assert f"send $50 to {name} in Poland" in said[1] and sent == [("dollars", 50, "", name)]


def test_a_last_name_put_right_before_the_id():
    """He said "That's what I have" to it, and kept the wrong one."""
    said = _said("send 200 dollars to Priya Shah in India", "Priya Shaw", ID)
    assert "Priya Shaw" in said[1] and "send $200 to Priya Shaw in India" in said[2], said
    said = _said("send 200 dollars to Priya Shah in India", "Carlos Mendez", ID)
    assert "send $200 to Priya Shah in India" in said[2], said


def test_a_line_full_of_numbers_costs_nothing():
    """He reads the whole call again at each turn, and sixty lines of "one one one..." took him seven seconds."""
    from time import perf_counter

    from app.script import read_call

    for word in ("one ", "and ", "oh ", "two hundred and "):
        line = (word * 500)[:500]
        messages = [{"role": role, "content": text} for _ in range(60) for role, text in (("assistant", "How much?"), ("user", line))]
        started = perf_counter()
        read_call(messages)
        assert perf_counter() - started < 5, word
