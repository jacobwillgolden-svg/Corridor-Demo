"""USDT is handled as the other coins are, and isn't mixed up with USDC."""

import pytest

from app import coins, gemini
from app.own_voice import as_said
from tests.test_corrections import _call


@pytest.mark.parametrize("said, coin", [
    ("send 100 USDT to Maria", "USDT"), ("send 100 U-S-D-T to Maria", "USDT"), ("100 u s d t", "USDT"), ("U.S.D.T. please", "USDT"),
    ("some tether", "USDT"), ("100 USD T", "USDT"), ("send 100 USDC to Maria", "USDC"), ("U-S-D-C", "USDC"), ("100 usd coin", "USDC"),
    ("some ether", "ETH"),
])
def test_which_coin_it_is(said, coin):
    assert coins.which(said) == [coin]


def test_a_stablecoin_could_be_either():
    assert coins.which("send a stablecoin") == [] and coins.talk("send a stablecoin")
    assert "Which coin" in " ".join(_call("I want to send some stablecoins to Maria")[0])


def test_dollars_are_still_dollars():
    assert coins.which("send 100 USD to Maria") == [] and coins.which("250 dollars to Panama") == []


@pytest.mark.parametrize("turns, sent", [
    (("send 100 USDT to Maria", "yes"), ("send_coin", 100, "USDT", "Maria Gonzalez")),
    (("send fifty tether to Ada", "yes"), ("send_coin", 50, "USDT", "Ada Obi")),
    (("buy 300 USDT", "yes"), ("buy_coin", 300, "USDT", "")),
    (("sell 100 tether", "yes"), ("sell_coin", 100, "USDT", "")),
    (("send 100 USDC to Maria", "no, USDT", "yes"), ("send_coin", 100, "USDT", "Maria Gonzalez")),
    (("send 100 USDT to Maria", "yes, the USDC"), None),
])
def test_it_is_sent_and_swapped(turns, sent):
    lines, moved = _call(*turns)
    assert moved == ([sent] if sent else []), lines


def test_it_is_said_by_letter():
    assert as_said("You have 50 USDT and 20 USDC.") == "You have fifty U S D T and twenty U S D C."
    assert gemini._speech_request("50 USDT.")["contents"][0]["parts"][0]["text"] == "fifty U-S-D-T."
