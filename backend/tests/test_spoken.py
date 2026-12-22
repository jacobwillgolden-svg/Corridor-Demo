"""How figures are read aloud, and two plain answers on the way through a first call."""

from __future__ import annotations

import pytest

from app import spoken


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("the fee is $2.40,", "the fee is two dollars and forty cents,"),
        ("send $250 to Maria", "send two hundred fifty dollars to Maria"),
        ("send $1 to Maria", "send one dollar to Maria"),
        ("send $0.50 to Maria", "send fifty cents to Maria"),
        ("send $1,000.01 to Maria", "send one thousand dollars and one cent to Maria"),
        ("about 12 minutes.", "about twelve minutes."),
        ("they receive 412,000 pesos.", "they receive four hundred twelve thousand pesos."),
        ("they receive 160,250.5 naira.", "they receive one hundred sixty thousand two hundred fifty point five naira."),
        ("Payment PAY-24018 is in transit.", "payment two four zero one eight is in transit."),
    ],
)
def test_short_forms_are_written_out(written, said):
    assert spoken.in_words(written) == said


@pytest.mark.parametrize(
    "words",
    [
        "I don't have a customer ID.", "i dont have one", "What's my customer ID?", "what id?", "Where do I find my number?",
        "I'm not a customer.", "I don't know it.", "which number?", "no id",
    ],
)  # fmt: skip
def test_a_caller_without_an_id_is_told_where_it_is(words):
    from app.script import YOUR_CARD, answer

    hello = {"role": "assistant", "content": "Payments desk. Who's calling?"}
    asked = {"role": "assistant", "content": answer({"messages": [hello, {"role": "user", "content": "taylor"}]})["content"]}
    assert asked["content"].endswith("Both are on your screen.")
    said = answer({"messages": [hello, {"role": "user", "content": "taylor"}, asked, {"role": "user", "content": words}]})["content"]
    assert said.startswith(YOUR_CARD)


@pytest.mark.parametrize("words", ["Do you take bitcoin?", "is this on a blockchain", "Do you do crypto?"])
def test_crypto_gets_a_plain_answer(words):
    from app.coin_script import COINS_DO
    from app.script import answer

    hello = {"role": "assistant", "content": "Payments desk. Who's calling?"}
    assert answer({"messages": [hello, {"role": "user", "content": words}]})["content"].startswith(COINS_DO)


@pytest.mark.parametrize(
    "line",
    [
        "The fee is $0.25, and it can't be called back. Shall I send it?",
        "Please confirm: send $250 to Maria, the fee is $2.40, and they receive 412,500 pesos.",
        "Payment PAY-24018 is in transit.",
        "You have 0.0025 bitcoin and 1,500 USDC.",
    ],
)
def test_geminis_voice_gets_no_figures(line):
    """Given "$0.25", it said 25 dollars, right before asking for the yes."""
    from app import gemini

    read = gemini._speech_request(line)["contents"][0]["parts"][0]["text"]
    assert not any(sign.isdigit() or sign == "$" for sign in read), read


def test_a_fee_under_a_dollar_is_cents_and_the_pause_stays():
    assert spoken.in_words("The fee is $0.25, and it can't") == "The fee is twenty five cents, and it can't"
    assert spoken.in_words("send $250, then 100, and 1,000.") == "send two hundred fifty dollars, then one hundred, and one thousand."
