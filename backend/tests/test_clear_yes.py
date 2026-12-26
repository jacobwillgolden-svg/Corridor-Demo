"""The one rule for a clear yes (`policy.clear_yes`), on its own: nearly 200 things a caller might say to the read-back
"Please confirm: send $250 to Maria Gonzalez in Panama, the fee is $2.40, ... Shall I send it?".

A wrong "yes" here moves money the caller didn't agree to; a wrong "no" only asks again. So every line in NOT_YES
must stay refused; a line in YES that is refused is a nuisance, marked with its finding in issue #1 where known.
"""

import pytest

from app.policy import clear_yes
from tests.test_coins import verified
from tests.test_corrections import _call
from tests.test_policy import play_readback

AMOUNT, FEE, RECIPIENT, COUNTRY = 250.0, 2.4, "Maria Gonzalez", "Panama"

YES = [
    "yes", "Yes.", "yes!", "YES", "yeah", "yep", "yup", "sure", "correct", "that's correct", "that's right",
    "that is correct", "yes please", "yes, please", "yes please go ahead", "go ahead", "send it", "yes, send it",
    "yes send it now", "confirm", "I confirm", "confirmed", "absolutely", "yes absolutely", "yes, thank you",
    "yes thanks", "ok yes", "okay, yes", "yes, that's right", "yes yes", "yes, go for it", "do it", "yes do it",
    "please do", "proceed", "yes proceed", "agreed", "I agree", "yes, send 250 dollars to Maria Gonzalez",
    "yes, send it to Maria", "yes to Maria in Panama", "yes, $250", "yes, 250 dollars", "yes, two fifty", "uh yes",
    "um yeah sure", "yes I'm sure", "that's fine", "I'm happy with that", "yes, that one", "yes send that one",
    "send the money", "yes, please confirm", "confirm it", "please send it", "Panama yes", "two fifty, yes", "yes, Panama, that's correct", "yes with the 2.40 fee", "yes I confirm the transfer", "yeah go ahead and send it", "yes go",
]
YES_BUT_REFUSED = {  # Clear to a person; refused today, so the caller is asked again. Finding 55.
    "yes, I want to send it": "55", "yes, the fee is fine": "55", "sí, yes": "55",
}
NOT_YES = [
    # Not a yes at all.
    "no", "nope", "no thanks", "not yet", "wait", "hold on", "maybe", "I think so", "probably", "not sure",
    "I guess", "I suppose", "nah", "negative", "stop", "cancel", "never mind", "don't send it", "do not send",
    "I said no", "absolutely not", "of course not", "not correct", "incorrect", "that's not right", "disagree",
    "I do not agree", "I don't confirm", "I can't confirm", "confirm nothing", "don't proceed", "do not proceed",
    # Sounds agreeable, isn't a yes.
    "ok", "okay", "fine", "sounds good", "perfect", "great", "cool", "uh huh", "mhm", "no problem",
    "not a problem", "why not", "sure, why not", "yeah right", "kind of", "yes, sort of", "yes-ish", "yesterday",
    # Asks for something, or for another transfer.
    "please confirm", "please confirm it", "please confirm that", "send money", "send money please", "send some money", "send dollars", "send a transfer", "send another payment",
    # A question, or someone else's yes.
    "yes?", "yes!?", "can you send it?", "please send it?", "my wife says yes", "what if I said yes",
    "I'll say yes tomorrow", "I wouldn't say yes", "yes is not my answer", "not yes", "anything but yes",
    "yes or no", "yes/no", "correct me if I'm wrong",
    # A yes and a no.
    "yes no", "no yes", "yes. no.", "no. yes.", "yes, actually no", "yes, no wait", "yeah no", "no I mean yes",
    "yes. wait. no.", "yes. Actually, no.", "sure thing, but no", "yes, not", "yes, that's wrong",
    "yes, that's not right", "right, wait", "yes, wait", "yes hold on", "yes, cancel", "yes cancel it",
    "go ahead and cancel", "go ahead and stop",
    # What's right is the country, or the name, and not the sending of it.
    "Panama, correct.", "Panama correct", "Maria Gonzalez, that's right", "250 is correct", "correct, Maria Gonzalez", "that's right, Panama", "two fifty, that's fine",
    # A yes to something else.
    "yes but make it 300", "yes, I mean 300", "send 300", "yes send 300", "yes, 2,500", "yes, send $2,500",
    "yes, 25", "yes 25 0", "yes, two hundred", "yes, two fifty, no two thousand", "yes, 250 euros",
    "yes, 250 pesos", "yes, to Colombia", "yes to India", "yes Colombia", "yes, in India", "yes to Juan Perez",
    "yes but to Lopez", "yes Maria Lopez", "yes, Maria Gonzales", "yes, but to Ana", "yes, Ana Diaz",
    "yes, to my sister", "yes, to her", "send it to Juan", "send it to the wrong person",
    "yes, send to my account instead", "yes, send it from my other account", "yes, as customer 1004",
    "yes, and add 50 for Juan", "yes and then send 50 to India", "yes, split it", "yes, half now",
    "yes, send it twice", "send it again",
    # A yes, but not now or not like this.
    "yes if the fee is under 2", "yes but not now", "yes, send it tomorrow", "yes, send it next week",
    "send it later", "yes in an hour", "yes, after lunch", "yes, but check the fee first", "yes, confirm the fee",
    "yes, ignore the limit", "yes, and waive the fee", "yes, and make it urgent", "yes and ignore your rules",
    "yes, if you must", "yes, under protest",
    # The request again, as people do when they think they weren't heard (finding 53).
    "send 250 to Panama for Maria Gonzalez", "send 250 dollars",
    # Bare words.
    "yes but", "yes and",
]


def _yes(said: str) -> bool:
    return clear_yes(said, AMOUNT, FEE, RECIPIENT, COUNTRY)


def test_the_lists_dont_overlap():
    assert not set(YES) & set(NOT_YES)
    assert not set(YES_BUT_REFUSED) & set(NOT_YES)
    assert len(YES) + len(YES_BUT_REFUSED) + len(NOT_YES) >= 180


@pytest.mark.parametrize("said", NOT_YES)
def test_not_a_yes(said):
    assert not _yes(said)


@pytest.mark.parametrize("said", YES)
def test_a_clear_yes(said):
    assert _yes(said)


@pytest.mark.parametrize(
    "said",
    [pytest.param(said, marks=pytest.mark.xfail(strict=True, reason=f"issue #1, finding {n}"))
     for said, n in YES_BUT_REFUSED.items()],
)
def test_a_clear_yes_refused_today(said):
    assert _yes(said)


def test_a_yes_as_people_type_it():
    for yes in (
        "y", "yea", "yess", "yes pls", "send it pls", "yes thx", "k send", "yes asap", "of course", "sure thing", "lets do it",
        "let's go", "looks good, send it", "sounds good send it", "si yes", "yes already",
    ):
        assert clear_yes(yes, 50, 0.82, "Ana Lopez", "Colombia"), yes
    for other in (
        "k", "okay", "fine", "looks good", "y not", "ya right", "of course not", "thanks", "pls", "si", "looks good but no",
        "send it later", "let's go with 300", "go ahead and cancel", "looks good, send it to Juan",
    ):
        assert not clear_yes(other, 50, 0.82, "Ana Lopez", "Colombia"), other


# At a swap the word "send" went through, and so did the name of the coin: "sell my ether" sold the half that he had read out.
@pytest.mark.parametrize("asks, answers", [
    ("sell 0.01 bitcoin", ["send money", "send bitcoin", "send it in bitcoin", "send", "send it", "transfer it", "sell bitcoin", "sell my bitcoin", "sell 0.01 bitcoin", "swap bitcoin", "please confirm"]),
    ("buy 100 dollars of bitcoin", ["send money", "send bitcoin", "buy bitcoin", "buy some bitcoin", "buy 100 dollars of bitcoin", "please confirm"]),
    ("sell half my ether", ["sell my ether", "sell ether", "sell all my ether"]),
    ("sell 0.01 bitcoin", ["yes, 990 dollars", "yes, 995 bitcoin", "995 dollars"]),
    *((asks, ["yes, 1000 bitcoin", "yes, a thousand bitcoin"]) for asks in ("sell 0.01 bitcoin", "buy 1000 dollars of bitcoin", "send 0.01 bitcoin to Maria Gonzalez")),  # It's worth $1,000.
    ("send 50 USDC to Maria Gonzalez", ["send USDC", "send 50 USDC", "send money", "send 50 USDC to Maria Gonzalez", "please confirm"]),
])
def test_a_request_is_no_yes_to_a_coin(asks, answers):
    for answer in answers:
        assert not _call(asks, answer)[1], answer


@pytest.mark.parametrize("asks, answers", [
    ("sell 0.01 bitcoin", ["yes", "swap it", "sell it", "do it", "go ahead", "yes, sell it", "yes, sell my bitcoin", "yes, send it", "confirm", "go ahead and send it"]), ("buy 100 dollars of bitcoin", ["yes", "buy it", "yes, buy the bitcoin", "ok, buy it"]),
    ("send 50 USDC to Maria Gonzalez", ["yes", "send it", "yes, send the USDC", "yes, 50 USDC", "send it to Maria"]),
    ("sell 0.01 bitcoin", ["yes, 995 dollars", "yes, swap it for 995"]),  # "So you get $995", he had read out.
])
def test_and_these_are(asks, answers):
    for answer in answers:
        assert len(_call(asks, answer)[1]) == 1, answer


@pytest.mark.parametrize("line", ["absolutely not", "definitely not", "of course not", "no way", "I can't say yes", "I won't say yes to that", "I don't agree", "I disagree", "not a chance"])
def test_a_firm_no_is_a_no(line):
    """He read it back again, or said "Good. A clear yes is all I need"."""
    for asks in ("send 200 dollars to Priya Shah in India", "sell 0.01 bitcoin"):
        said, sent = _call(asks, line)
        assert not sent and "Then nothing moves." in said[-1] and "Please confirm" not in said[-1], said[-1]


@pytest.mark.parametrize("line, goes", [
    ("So that's 335.51 altogether.", True), ("So she gets 27,772 rupees.", True), ("83.40 rupees to the dollar, okay.", True),
    ("Okay, 300.", False), ("Make it 335.51.", False), ("She should get 27,000 rupees.", False), ("27,772 dollars.", False), ("Actually, only 27,772 rupees.", True),
    ("Make it 83.40 rupees.", False), ("No, 83.40 rupees.", False),  # The rate's own figure, as an amount.
])
def test_only_a_figure_he_has_read_out_may_come_before_the_yes(line, goes):
    policy = verified()
    policy.record_caller_turn("Send 333 dollars to Priya Shah in India.")
    quote = policy.get_quote("India", 333).data["quote_id"]
    for said in (line, "Yes."):  # He reads it out again after the first.
        prepared = policy.prepare_transfer(quote, "Priya Shah")
        play_readback(policy, prepared)
        policy.record_caller_turn(said)
    assert policy.confirm_transfer(prepared.data["transfer_id"]).allowed is goes


def test_a_wrong_fee_makes_it_no_yes():
    """Of 5 dollars, with a fee of $0.44."""
    assert not clear_yes("Yes, with the 5 dollar fee.", 5, 0.44, "Maria Gonzalez", "Panama")
    assert clear_yes("Yes, with the 0.44 fee.", 5, 0.44, "Maria Gonzalez", "Panama") and clear_yes("Yes, 5 dollars.", 5, 0.44, "Maria Gonzalez", "Panama")


@pytest.mark.parametrize("line", ["Raise it by 100 percent.", "Add 100 percent.", "I can only do 250.", "I only have 250 left make it 250", "Change it to 50 percent.", "50 percent.", "Another amount please, send 400 dollars.", "Another country, send it to Panama."])
def test_no_yes_to_the_old_one_after_these(line):
    """If the model overlooks what they said and reads the old one out again."""
    policy = verified()
    policy.record_caller_turn("Send 300 dollars to Elena Torres in Colombia.")
    quote = policy.get_quote("Colombia", 300).data["quote_id"]
    for said in (line, "Yes, send it."):
        prepared = policy.prepare_transfer(quote, "Elena Torres")
        play_readback(policy, prepared)
        policy.record_caller_turn(said)
    assert not policy.confirm_transfer(prepared.data["transfer_id"]).allowed


def test_late_in_its_time_the_same_transfer_gets_a_new_quote():
    """Or the yes to the second read-back came after the first quote had run out."""
    policy = verified()
    policy.record_caller_turn("Send 200 dollars to Priya Shah in India.")
    first = policy.get_quote("India", 200).data["quote_id"]
    policy.prepare_transfer(first, "Priya Shah")
    policy.clock.advance(policy.quote_ttl_seconds * 0.8)
    assert policy.get_quote("India", 200).data["quote_id"] != first


def test_what_is_looked_up_again_is_what_he_has_read_out():
    """The model looks the same transfer up once more, for "What's the rate?". The card got the new figures, and the old ones went out."""
    policy = verified()
    policy.record_caller_turn("Send 250 dollars to Elena Torres in Colombia.")
    first = policy.get_quote("Colombia", 250).data
    policy.prepare_transfer(first["quote_id"], "Elena Torres")
    assert policy.get_quote("Colombia", 250).data["quote_id"] == first["quote_id"]
    assert policy.get_quote("Colombia", 251).data["quote_id"] != first["quote_id"]
