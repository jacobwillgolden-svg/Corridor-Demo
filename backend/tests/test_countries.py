import pytest

from app import countries, explainers
from app.guard import SpokenClaimsGuard, sentences
from app.hermes_runtime import echoes_prompt
from app.calls import last_word
from tests.test_coins import balances, verified
from tests.test_networks import _scripted
from tests.test_policy import play_readback


@pytest.mark.parametrize("name,note", countries.NOTES.items())
def test_country_answer(name, note):
    question = f"Is bitcoin legal in {name}?"
    assert explainers.find(question).line == note.line
    assert note.line in explainers.background(question)
    assert _scripted([question]) == ([note.line], [])
    for sentence in sentences(note.line):
        assert SpokenClaimsGuard().problem(sentence) is None
    assert not echoes_prompt(note.line)


def test_why_and_unknown_country():
    questions = ["why can’t I send BTC to china", "Is crypto legal in Peru?"]
    assert _scripted(questions) == ([countries.NOTES["China"].line, countries.NO_NOTES], [])
    assert countries.NO_NOTES in explainers.background(questions[1])
    assert explainers.background("Send 100 USDC to Maria in Panama") == ""
    assert explainers.background("Send 100 dollars to Panama") == ""


@pytest.mark.parametrize("question,name", [
    ("Can I send USDT to the U.K.?", "United Kingdom"),
    ("Is crypto allowed in the USA?", ""),
    ("How about bitcoin in the UAE?", ""),
    ("What's the law on stablecoins in Türkiye?", ""),
    ("Is BTC banned in South Korea?", ""),
    ("Can I send BTC to Mexico?", ""),
    ("Is crypto legal in Atlantis?", ""),
])
def test_spoken_places(question, name):
    line = countries.NOTES[name].line if name else countries.NO_NOTES
    assert _scripted([question]) == ([line], [])
    assert line in explainers.background(question)


@pytest.mark.parametrize("name", [
    "Australia", "Bhutan", "Germany", "Indonesia", "Israel", "Pakistan", "Philippines",
    "Poland", "Rwanda", "South Korea", "Switzerland", "Turkey", "Ukraine", "Vietnam",
])
def test_no_unchecked_notes(name):
    assert name not in countries.NOTES
    assert _scripted([f"Can I send BTC to {name}?"]) == ([countries.NO_NOTES], [])


def test_source_only_destinations():
    names = {"Argentina", "Brazil", "Canada", "France", "Georgia", "Japan", "Singapore",
             "South Africa", "United Kingdom"}
    for name in names:
        note = countries.NOTES[name]
        assert note.line == f"{countries.NO_NOTES} {countries.CREDIT}"
        assert note.check_url == countries.SOURCE_URL
        assert note.check_url in explainers.background(f"Is crypto allowed in {name}?")


def test_no_country_answer_for_other_questions_or_orders():
    for turn in ("What networks do you use for USDT in India?", "Can you send fifty USDC to Ada in Nigeria?",
                 "What's the fee for sending bitcoin to Panama?", "Can you send us some BTC?"):
        assert not countries.answer(turn)


@pytest.mark.parametrize("place", sorted(countries.BLOCKED) + ["DPRK", "North-Korea", "mainland China"])
def test_refuse_coin_destinations(place):
    policy = verified()
    policy.record_caller_turn(f"Send 50 USDC to Maria in {place}")
    refused = policy.get_quote(kind="send_coin", coin="USDC", amount_usd=50, destination="Panama")
    assert not refused.allowed and refused.reason == countries.REFUSAL
    assert policy.current_quote is None
    line = last_word("get_quote", refused.as_tool_payload())
    assert line == countries.refusal(countries.blocked(place))
    assert _scripted([f"Send 50 USDC to Maria in {place}"]) == ([line], [])


def test_destination_from_tool_or_saved_address():
    policy = verified()
    args = dict(kind="send_coin", coin="ETH", amount_usd=100)
    assert not policy.get_quote(destination="Iran", **args).allowed
    assert not policy.get_quote(destination="CN", **args).allowed
    policy.crm.save_address("CUST-1001", "Ana Ruiz", "ETH", "ab12", "Cuba", "Ethereum")
    quote = policy.get_quote(**args).data
    assert not policy.prepare_transfer(quote["quote_id"], "Ana Ruiz").allowed
    assert not policy.new_addresses and not policy.prepared


def test_block_after_quote_and_after_readback():
    policy = verified()
    before = balances(policy)
    quote = policy.get_quote(kind="send_coin", coin="BTC", amount_usd=100).data
    policy.record_caller_turn("To Ana Ruiz in China")
    assert not policy.prepare_transfer(quote["quote_id"], "Ana Ruiz").allowed
    policy.record_caller_turn("Actually to Ana Ruiz in Colombia")
    prepared = policy.prepare_transfer(quote["quote_id"], "Ana Ruiz")
    assert prepared.allowed
    play_readback(policy, prepared)
    policy.record_caller_turn("She's in North Korea.")
    policy.record_caller_turn("Yes.")
    refused = policy.confirm_transfer(prepared.data["transfer_id"])
    assert refused.reason == countries.REFUSAL and not policy.prepared
    assert balances(policy) == before and not policy.confirmed_transfer


def test_country_rules_do_not_block_a_swap_or_change_dollar_routes():
    policy = verified()
    policy.record_caller_turn("Is crypto banned in China?")
    assert policy.get_quote(kind="send_coin", coin="USDC", amount_usd=100).allowed
    assert policy.get_quote(kind="buy_coin", coin="BTC", amount_usd=100, destination="China").allowed
    assert policy.get_quote("Panama", 100).allowed
    assert not policy.get_quote("China", 100).allowed
