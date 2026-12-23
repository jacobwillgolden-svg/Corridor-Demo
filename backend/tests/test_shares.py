"""All of it, or half: when it's an amount, and when somebody only says that everything looks good.

"Everything looks good", at the read-back of 50 USDC, made it 1,500, all that they had. With a yes after it that's what went out.
The remarks are from somebody who had never seen the code.
"""

import re

import pytest

from tests.test_corrections import _call

ID = "customer 1001 phone 4412"
ASKS = {"send 50 USDC to Maria Gonzalez": ("50 USDC", 50), "sell 0.01 bitcoin": ("0.01 bitcoin", 1000), "buy 100 dollars of bitcoin": ("$100", 100), "swap 100 USDC into bitcoin": ("100 USDC", 100)}

REMARKS = """yes, everything looks good|everything is correct|everything's fine|everything seems right|everything checks out|that's everything|is everything right?|is everything included?|did you check everything?|all correct|
all looks good|it all looks good|that all sounds right|it's all good|it's all there|all good, send it|all fine, go ahead|all set|all ready|all in all, yes|not at all|is it safe at all?|that's all correct|that's all right|yes, all of that is right|
all of that is correct|I agree with everything|I heard all of it|I understand everything|I didn't get all of that|I missed half of that|I only heard half of that|I didn't catch the first half|say it all again|repeat all that|what's it all worth?|
how much in all?|thanks for everything|I hope it all goes well|she needs it all|it's all she has|it's for all of us|all the best|all the time|we're all here|all I want is to help her|that's all I can afford|that's all I need|is that all you need?|
do you need everything?|I have it all here|I've got everything here|it's all on my screen|all four digits?|I wrote it all down|all I have is the ID|all my papers are here|I've told you all that already|everything takes so long|can we do it all in one go?|
half the time it works|half of the numbers are missing|give me half a minute|I'm only half awake|it's half past nine here|will it take half an hour?|I'll be back in half an hour|half past five|my better half|half my friends use it|half of my salary|
all at once|all day|all my friends use it|my whole family uses it|double check it|can you double check?""".replace("\n", "").split("|")

HALF = """half|just half|only half|make it half|make that half|half please|half of it|half of that|only half of it|no, half|actually half|let's do half|let's say half|send half of it|half the amount|half that amount|half as much|cut it in half|halve it|
half is enough|half would be fine""".replace("\n", "").split("|")


@pytest.mark.parametrize("asks", ASKS)
def test_a_remark_changes_no_amount(asks):
    said_so, worth = ASKS[asks]
    for remark in REMARKS:
        said, sent = _call(asks, remark, "yes")
        assert all(transfer[1] == worth for transfer in sent), (remark, sent)
        for line in said[1:]:
            assert "Please confirm" not in line or said_so in line, (remark, line)


@pytest.mark.parametrize("remark", REMARKS[::3])
def test_and_none_before_the_id(remark):
    line = _call("send 50 USDC to Maria Gonzalez", remark, ID, known=False)[0][-1]
    assert "send 50 USDC" in line, line


@pytest.mark.parametrize("asks, half", [("send 50 USDC to Maria Gonzalez", "send 25 USDC"), ("sell 0.01 bitcoin", "swap 0.005 bitcoin"), ("buy 100 dollars of bitcoin", "swap $50 for"), ("swap 100 USDC into bitcoin", "swap 50 USDC for"), ("send 200 dollars to Priya Shah in India", "send $100 to")])
def test_half_is_half_of_that(asks, half):
    """Of the amount at hand, and not of all they have."""
    for line in HALF:
        assert half in _call(asks, line)[0][-1], line


@pytest.mark.parametrize("turns, share", [
    (("sell all my bitcoin",), "swap 0.04 bitcoin for"), (("sell half of my bitcoin",), "swap 0.02 bitcoin for"), (("sell all the bitcoin I have",), "swap 0.04 bitcoin for"), (("I want to sell some bitcoin", "all of it"), "swap 0.04 bitcoin for"),
    (("I want to sell some bitcoin", "everything"), "swap 0.04 bitcoin for"), (("I want to sell some bitcoin", "half"), "swap 0.02 bitcoin for"), (("sell 0.01 bitcoin", "sell all of it"), "swap 0.04 bitcoin for"),
    (("sell 0.01 bitcoin", "no, sell all my bitcoin"), "swap 0.04 bitcoin for"), (("sell the max of my bitcoin",), "swap 0.04 bitcoin for"), (("what's my bitcoin balance?", "sell half of it"), "swap 0.02 bitcoin for"), (("send everything I have in ether to Ada Obi",), "send 1.2 ether"),
])
def test_all_or_half_of_what_they_have(turns, share):
    assert share in _call(*turns)[0][-1]
