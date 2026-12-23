"""Coins the way people ask for them. He asked "send it, buy it, or sell it?" of somebody who had just said so, and bought 100 USDC for dollars
when they wanted ether for it."""

import pytest

from tests.test_corrections import _call

ID = "CUST-1001, 4412"


def _said(*turns):
    return _call(*turns, known=False)[0]


def _reads(line, readback):
    for turns in ((ID, line), (line, ID)):
        said = _said(*turns)
        assert readback in said[-1], (turns, said)


@pytest.mark.parametrize("line, readback", [
    ("buy ether with 100 USDC", "swap 100 USDC for 0.04 ether"), ("buy bitcoin with half my USDC", "swap 750 USDC for 0.0075 bitcoin"), ("move 200 USDC over to bitcoin", "swap 200 USDC for 0.002 bitcoin"),
    ("get me ether for 100 USDC", "swap 100 USDC for 0.04 ether"), ("use 50 USDT to buy bitcoin", "swap 50 USDT for 0.0005 bitcoin"), ("buy ether using 0.01 bitcoin", "swap 0.01 bitcoin for 0.4 ether"),
    ("pay 100 USDC for ether", "swap 100 USDC for 0.04 ether"), ("from USDC to bitcoin, 200", "swap 200 USDC for 0.002 bitcoin"), ("bitcoin to ether, point zero one", "swap 0.01 bitcoin for 0.4 ether"), ("trade 100 USDC for ether", "swap 100 USDC for 0.04 ether"),
])
def test_one_coin_for_another(line, readback):
    _reads(line, readback)


@pytest.mark.parametrize("line, readback", [
    ("get me 100 dollars of ether", "swap $100 for 0.04 ether"), ("I'll take fifty bucks of ether", "swap $50 for 0.02 ether"), ("put 300 dollars into bitcoin", "swap $300 for 0.003 bitcoin"), ("two grand of bitcoin please", "swap $2,000 for 0.02 bitcoin"),
    ("2k of bitcoin please", "swap $2,000 for 0.02 bitcoin"), ("spend 75 dollars on bitcoin", "swap $75 for 0.00075 bitcoin"), ("grab me twenty bucks of bitcoin", "swap $20 for 0.0002 bitcoin"), ("I'd like 90 dollars in bitcoin", "swap $90 for 0.0009 bitcoin"),
    ("get me point zero one bitcoin", "for 0.01 bitcoin"), ("I'd like 100 dollars' worth of ether", "swap $100 for 0.04 ether"), ("pick up 50 dollars of ether for me", "swap $50 for 0.02 ether"), ("I need 100 dollars of bitcoin", "swap $100 for 0.001 bitcoin"),
])
def test_they_want_some(line, readback):
    _reads(line, readback)


@pytest.mark.parametrize("line, readback", [
    ("get rid of half an ether", "swap 0.5 ether for $1,250"), ("dump half my bitcoin", "swap 0.02 bitcoin for $2,000"), ("I need 300 dollars from my ether", "swap 0.12 ether for $300"), ("turn 0.01 bitcoin into cash", "swap 0.01 bitcoin for $1,000"),
    ("sell a quarter of my bitcoin", "swap 0.01 bitcoin for $1,000"), ("sell a third of my ether", "swap 0.4 ether for $1,000"), ("sell 10 percent of my USDC", "swap 150 USDC for $150"), ("sell every bit of my bitcoin", "swap 0.04 bitcoin for $4,000"),
    ("sell the whole lot of my bitcoin", "swap 0.04 bitcoin for $4,000"), ("sell three quarters of my bitcoin", "swap 0.03 bitcoin for $3,000"), ("sell 20% of my bitcoin", "swap 0.008 bitcoin for $800"),
])
def test_they_want_dollars_for_some(line, readback):
    _reads(line, readback)


# "One and a tenth ether" was a tenth of one.
@pytest.mark.parametrize("line, readback", [
    ("send BTC 0.01 to Maria Gonzalez", "send 0.01 bitcoin"), ("send an ether to Maria Gonzalez", "send 1 ether"), ("send a fifth of an ether to Maria Gonzalez", "send 0.2 ether"), ("send one and a tenth ether to Maria Gonzalez", "send 1.1 ether"),
    ("sell an ether", "swap 1 ether for $2,500"), ("I want to sell an ether", "swap 1 ether for $2,500"), ("send 50 u s d c to Maria Gonzalez", "send 50 USDC"), ("send USDC 50 to Maria Gonzalez", "send 50 USDC"),
    ("I owe Maria Gonzalez 60 USDC", "send 60 USDC"), ("Maria Gonzalez needs 60 USDC, send it", "send 60 USDC"), ("60 USDC, Maria Gonzalez", "send 60 USDC"), ("can Maria Gonzalez get 60 USDC from me", "send 60 USDC"),
])
def test_how_much_and_for_whom(line, readback):
    _reads(line, readback)


def test_he_still_asks_when_it_is_not_said():
    for line in ("bitcoin", "I have a question about bitcoin", "100 dollars of bitcoin"):
        said = _said(ID, line)[-1]
        assert "Please confirm" not in said, (line, said)
    assert "How much" in _said(ID, "sell my bitcoin")[-1]
    said = _said(ID, "I need 100 dollars")[-1]
    assert "Please confirm" not in said and "swap" not in said, said


def test_a_remark_during_a_swap():
    """He said "swapping  for bitcoin", with a hole in it."""
    said = _said("swap 100 USDC to bitcoin", "give me 2 minutes", ID)
    assert "swapping  " not in said[1] and "swap 100 USDC for 0.001 bitcoin" in said[2], said


def test_another_address():
    said = _said(ID, "send 0.01 bitcoin to Maria Gonzalez", "send it to a new address")[-1]
    assert "A clear yes is all I need" not in said and "address" in said, said
