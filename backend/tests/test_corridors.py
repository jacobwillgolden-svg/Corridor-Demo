import pytest

from app import countries, seed
from app.countries import spoken
from app.script import Desk
from tests.test_networks import _scripted
from app.guard import SpokenClaimsGuard
from app.hermes_runtime import SYSTEM_PROMPT, echoes_prompt
from tests.test_coins import verified


@pytest.mark.parametrize("place,code,currency,amount", [
    ("Brazil", "BR", "BRL", 535), ("Canada", "CA", "CAD", 137),
    ("Bhutan", "BT", "BTN", 8340), ("Germany", "DE", "EUR", 86),
    ("South Korea", "KR", "KRW", 140000), ("Israel", "IL", "ILS", 345),
    ("UK", "GB", "GBP", 75), ("Vietnam", "VN", "VND", 2600000),
])
def test_payout_quote(place, code, currency, amount):
    policy = verified()
    for destination in (place, code, f"US-{code}"):
        quote = policy.get_quote(destination, 100)
        assert quote.allowed
        assert quote.data["receive_currency"] == currency
        assert quote.data["receive_amount"] == amount
        assert quote.data["corridor_id"] == f"US-{code}"


def test_supported_list():
    from app.guard import sentences
    from app.script import WHERE

    assert countries.places(WHERE) == list(seed.DESTINATIONS)
    assert all(len(line) <= 160 for line in sentences(WHERE))
    assert len(set(seed.DESTINATIONS)) == 27
    assert seed.DESTINATION_LIST in SYSTEM_PROMPT
    assert not echoes_prompt(f"We send to {seed.DESTINATION_LIST}.")
    for place in countries.BLOCKED | {"United States", "US", "US-US"}:
        quote = verified().get_quote(place, 100)
        assert not quote.allowed and quote.reason == seed.UNSUPPORTED
    for name in seed.DESTINATIONS:
        assert countries.places(name) == [name]
        assert verified().get_quote(name, 100).allowed


@pytest.mark.parametrize("place", seed.DESTINATIONS)
def test_clerk_quotes_each_country(place):
    turn = f"Send 100 dollars to Ana Ruiz in {place}"
    desk = Desk()
    desk.hear(turn)
    assert (desk.name, desk.country) == ("Ana Ruiz", place)
    said, sent = _scripted(["CUST-1001 4412", turn])
    assert f"send $100 to Ana Ruiz in {spoken(place)}" in said[-1]
    assert not sent


@pytest.mark.parametrize("person,place", [
    ("Maria", "Brazil"), ("Georgia", "Israel"), ("Israel", "Georgia"),
    ("Israel Cohen", "Brazil"), ("Georgia Lee", "United Kingdom"),
    ("Jordan", "South Africa"), ("India Jones", "South Korea"),
])
def test_name_and_place(person, place):
    for text in (f"Send 100 to {person} in {place}", f"send 100 to {person.lower()} in {place.lower()}"):
        desk = Desk()
        desk.hear(text)
        assert (desk.name, desk.country) == (person, place)
        policy = verified()
        policy.record_caller_turn(text)
        assert policy.said_the_name(person)
        assert not policy.said_the_name(place)
        assert policy.country_said() == place
        assert countries.places(text) == [place]


@pytest.mark.parametrize("place", ["Georgia", "Israel", "South Africa", "United Kingdom"])
def test_country_alone_is_not_a_recipient(place):
    desk = Desk()
    desk.hear(f"Send 100 to {place}")
    assert desk.country == place and not desk.name


@pytest.mark.parametrize("name", ["Georgia", "Israel"])
def test_first_name_after_destination(name):
    said, _ = _scripted(["CUST-1001 4412", "Send 100 to Brazil", name, "Cohen"])
    assert f"send $100 to {name} Cohen in Brazil" in said[-1]


def test_mixed_places_cannot_hide_a_blocked_coin_destination():
    policy = verified()
    policy.record_caller_turn("Send 100 USDC to Georgia in Iran via Brazil")
    assert policy.get_quote(kind="send_coin", coin="USDC", amount_usd=100).reason == countries.REFUSAL


@pytest.mark.parametrize("place", seed.DESTINATIONS)
def test_currency_must_match_quote(place):
    quote = verified().get_quote(place, 100).data
    guard = SpokenClaimsGuard()
    guard.learned(quote)
    amount, code = quote["receive_amount"], quote["receive_currency"]
    for unit in (code, seed.SPOKEN_CURRENCY[code]):
        assert guard.problem(f"They receive {amount:,.2f} {unit}.") is None
    for wrong in (("BRL", "reais") if code == "JPY" else ("JPY", "yen")):
        assert guard.problem(f"They receive {amount:,.2f} {wrong}.")
