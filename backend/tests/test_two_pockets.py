"""Dollars come from the balance or the bank. Coins come only from the wallet. He says what's short and what would cover it."""

import pytest

from app import coins, funding, shown
from tests.test_coins import balances, prepare, verified
from tests.test_corrections import _call
from tests.test_policy import play_readback

ELENA = "send 4000 dollars to Elena Torres in Colombia"
BIG = "send 500 USDT to Maria"
SENT_4000 = ("dollars", 4000, "", "Elena Torres")
SWAPPED_380 = ("swap_coin", 380, "USDT", "")
SENT_500 = ("send_coin", 500, "USDT", "Maria Gonzalez")


@pytest.mark.parametrize("turns, sent", [
    ((ELENA,), []),
    ((ELENA, "yes please"), []),  # Yes to the bank isn't yes to the transfer.
    ((ELENA, "yes please", "yes, send it"), [SENT_4000]),
    ((ELENA, "use the bank", "yes"), [SENT_4000]),
    ((ELENA, "no thanks", "yes"), []),
    ((ELENA, "make it 100", "yes"), [("dollars", 100, "", "Elena Torres")]),
    ((BIG,), []),
    ((BIG, "yes"), []),
    ((BIG, "yes", "yes swap it"), [SWAPPED_380]),  # And yes to the swap isn't yes to the send.
    ((BIG, "yes", "yes swap it", "yes"), [SWAPPED_380]),
    ((BIG, "yes", "yes swap it", "yes", "yes, send it"), [SWAPPED_380, SENT_500]),
    ((BIG, "yes", "yes", "no thanks"), [SWAPPED_380]),
    ((BIG, "no", "send 50 USDT to Maria", "yes"), [("send_coin", 50, "USDT", "Maria Gonzalez")]),
])
def test_each_step_needs_its_own_yes(turns, sent):
    lines, moved = _call(*turns)
    assert moved == sent, lines


@pytest.mark.parametrize("turns, bank", [
    (("send 300 dollars to Elena Torres in Colombia",), False),
    (("send 300 dollars to Elena Torres in Colombia from my bank account",), True),
    (("send 300 dollars to Elena Torres in Colombia", "can you take it from my bank by ACH instead?"), True),
    (("send 300 dollars to Elena Torres in Colombia by ACH", "use my balance"), False),
    (("send 300 dollars to Elena Torres in Colombia by ACH", "no, from my balance"), False),
    (("send 300 dollars to Elena Torres in Colombia by ACH", "switch back to my balance"), False),
    (("send 300 dollars to Elena Torres in Colombia", "switch it to my bank"), True),
    (("send 300 dollars to Elena Torres in Colombia", "from my bank, not my balance"), True),
    (("send 300 dollars to Elena Torres in Colombia", "use the bank, not the balance"), True),
    (("send 300 dollars to Elena Torres in Colombia", "take it from my savings account"), True),
])
def test_the_read_back_says_when_the_bank_pays(turns, bank):
    lines, _ = _call(*turns)
    assert lines[-1].endswith("Shall I send it?")
    assert ("It comes from your bank by ACH, and takes about 3 business days." in lines[-1]) is bank


TO_ELENA = "send 300 dollars to Elena Torres in Colombia"
BY_BANK = "A bank transfer leaves your balance alone: it comes from your bank by ACH, for the same fee, and takes about 3 business days."


@pytest.mark.parametrize("question, answer", [
    ("If I pay by bank transfer, does it come out of my balance?", BY_BANK), ("does a bank transfer come out of my balance", BY_BANK), ("Does the bank transfer leave my balance alone?", BY_BANK),
    ("Please tell me whether ACH comes out of my balance.", BY_BANK), ("What happens to my balance if I use the bank?", BY_BANK), ("How long does a bank transfer take?", BY_BANK),
    ("So the bank transfer doesn't come out of my balance, right?", BY_BANK), ("Should I use my bank or my balance?", ""), ("Is it faster from my balance?", ""),
    ("Is it from my bank or from my balance?", ("It comes from your bank, by ACH.", "It comes out of your dollar balance.")),
])
@pytest.mark.parametrize("by_bank", [True, False])
def test_a_question_about_a_way_to_pay_chooses_none(question, answer, by_bank):
    """It was paid from the balance after the first two of these, and he said so to nobody."""
    lines, moved = _call(f"{TO_ELENA} by ACH" if by_bank else TO_ELENA, question, "yes")
    assert lines[-2].startswith(answer[not by_bank] if isinstance(answer, tuple) else answer)
    assert ("It comes from your bank by ACH" in lines[-2]) is by_bank
    assert moved == [("dollars", 300, "", "Elena Torres")]


@pytest.mark.parametrize("line, way", [
    ("Can you take it from my bank instead?", funding.BANK), ("Could we use my balance, please?", funding.BALANCE), ("Is it okay to pay from my balance?", funding.BALANCE), ("Can this come out of my bank?", funding.BANK), ("It should come from my bank", funding.BANK), ("On second thought, use my bank", funding.BANK), ("Why don't you take it from my bank?", funding.BANK),
    ("not the bank, use my balance", funding.BALANCE), ("Don't take it from my balance, use my bank.", funding.BANK), ("Use my balance instead of my bank", funding.BALANCE), ("take it from my balance, not from my bank", funding.BALANCE),
    ("from my bank and not from my balance", funding.BANK), ("I don't want to use my balance", funding.BANK), ("no use my balance", funding.BALANCE), ("no, from my balance", funding.BALANCE), ("my bank account, please", funding.BANK),
    ("Use my bank, does that take longer?", funding.BANK), ("Does ACH take three days? Then use my balance.", funding.BALANCE), ("Take it from my balance. How long does that take?", funding.BALANCE), ("I'd like to pay by bank transfer. Does it come out of my balance?", funding.BANK),
    ("add 500 dollars to my balance from my bank", ""), ("Can you tell me if it comes out of my balance?", ""), ("Can you check that it's not from my balance?", ""), ("No ACH, please", ""), ("Can I still use my balance if I pay by bank transfer?", ""), ("What's my balance?", ""), ("send it to her bank account", ""),
])
def test_which_way_to_pay_a_line_chooses(line, way):
    assert funding.chosen(line) == way


@pytest.mark.parametrize("line, way", [
    ("Send 250 dollars from my bank to Juan Perez, who lives in Colombia.", funding.BANK), ("Send 250 dollars to Juan Perez, who lives in Colombia, from my bank. What's the fee?", funding.BANK),
    ("Can you send 250 dollars to Juan Perez by ACH, how much is the fee?", funding.BANK), ("If it's okay, I'd like to pay by bank transfer, when you have a minute.", funding.BANK),
    ("Listen, my mother needs it, so take it from my bank, whatever it costs.", funding.BANK), ("Take it from my balance, I know what's in there.", funding.BALANCE),
    ("Don't take it from my balance if you can use my bank.", funding.BANK), ("Before you send it, do you take it from my balance?", ""), ("So when I pay by bank transfer you take it from my balance?", ""),
    ("Send 300 dollars from my business checking account to Juan Perez.", funding.BANK), ("I will pay from my bank.", funding.BANK), ("How about my bank?", funding.BANK), ("Will you take it from my bank, please?", funding.BANK),
    ("Use the money in my checking account.", funding.BANK), ("Make sure it comes from my bank.", funding.BANK), ("Make sure it doesn't come from my balance.", funding.BANK), ("Make sure it comes from my balance.", funding.BALANCE),
    ("The money should come from my bank.", funding.BANK), ("I need it to come from my bank.", funding.BANK), ("Get it from my bank.", funding.BANK),
    ("From my account balance, please.", funding.BALANCE), ("No, my balance.", ""), ("My balance?", ""), ("It comes from my bank, is that right?", ""),
    ("No bank, please.", ""), ("My bank is fine with it.", ""), ("I called my bank again.", ""), ("I want my bank statement.", ""), ("I'd like my balance first.", ""), ("What's my balance again.", ""),
    ("Can she get it from the bank?", ""), ("So my mother can get it from the bank?", ""), ("It must go through my bank first, right?", ""), ("Can you get it from my bank?", funding.BANK),
    ("How do I pay from my bank?", ""), ("Can you explain how you take money from my bank?", ""), ("You take it from my balance, right?", ""), ("Do I have to use my balance?", ""),
])
def test_an_order_is_an_order_whatever_else_the_line_says(line, way):
    """"Who lives in Colombia" made a question of the whole line, and the balance paid."""
    assert funding.chosen(line) == way


def test_no_my_balance():
    """Of a transfer from the bank that chooses the other way to pay. Of one from the balance it asks what's in it."""
    lines, moved = _call(f"{TO_ELENA} from my bank", "No, my balance.", "yes")
    assert lines[-2].endswith("It comes out of your dollar balance. Shall I send it?") and moved == [("dollars", 300, "", "Elena Torres")]
    lines, moved = _call(TO_ELENA, "No, my balance.", "yes")
    assert lines[-2].startswith("You have $3,000") and moved == [("dollars", 300, "", "Elena Torres")]


def test_who_asks_for_their_balance_hears_it():
    lines, moved = _call(f"{TO_ELENA} from my bank", "I'd like my balance first", "yes")
    assert lines[-2].startswith("You have $3,000") and "It comes from your bank by ACH" in lines[-2]


def test_who_has_named_the_bank_hears_which_pocket_pays():
    """A choice he hears wrongly mustn't stay unsaid."""
    ours = "It comes out of your dollar balance. Shall I send it?"
    assert _call("Is this the bank?", TO_ELENA)[0][-1].endswith(ours)
    assert ours not in _call(TO_ELENA)[0][-1]
    assert ours not in _call(f"{TO_ELENA} from my bank")[0][-1]
    lines, moved = _call(f"{TO_ELENA} from my bank", "yes", TO_ELENA.replace("300", "200"), "yes")
    assert ours not in lines[-2] and len(moved) == 2  # What was said before the last transfer is about that one.
    assert _call("buy 100 dollars of bitcoin from my bank")[0][-1].endswith("It comes out of your dollar balance. Shall I swap it?")
    assert "dollar balance" not in _call("buy 100 dollars of bitcoin")[0][-1]
    for other in ("with my credit card", "from my Acme account", "by card"):  # Nothing here can pay with those.
        assert _call(f"{TO_ELENA} {other}")[0][-1].endswith(ours), other


def test_the_bank_leaves_the_balance_alone():
    policy = verified()
    before = balances(policy).copy()
    quote = policy.get_quote("Colombia", 4000, pay_from="bank").data
    prepared = policy.prepare_transfer(quote["quote_id"], "Elena Torres")
    play_readback(policy, prepared)
    policy.record_caller_turn("Yes, send it.")
    sent = policy.confirm_transfer(prepared.data["transfer_id"])
    assert sent.allowed and sent.data["eta_minutes"] == funding.ACH_MINUTES
    assert balances(policy) == before


def test_a_read_back_for_the_balance_is_no_yes_for_the_bank():
    policy = verified()
    prepared = policy.prepare_transfer(policy.get_quote("Colombia", 300).data["quote_id"], "Elena Torres")
    play_readback(policy, prepared)
    policy.get_quote("Colombia", 300, pay_from="bank")
    policy.record_caller_turn("Yes, send it.")
    assert not policy.confirm_transfer(prepared.data["transfer_id"]).allowed


def test_no_bank_no_offer():
    policy = verified()
    policy.customer["bank"] = False
    refused = policy.prepare_transfer(policy.get_quote("Colombia", 4000).data["quote_id"], "Elena Torres")
    assert refused.reason == "not enough in the account" and "offer" not in refused.data
    refused = policy.prepare_transfer(policy.get_quote("Colombia", 300, pay_from="bank").data["quote_id"], "Elena Torres")
    assert refused.reason == "no linked bank"


@pytest.mark.parametrize("held, says, step", [
    ({"USD": 3000, "USDT": 120, "USDC": 1500}, "That's more than the 120 USDT you have. I can swap 380 USDC for 380 USDT first.", "swap_coin"),
    ({"USD": 3000, "BTC": 0.04}, "You have no USDT yet, so you'd have to get some first. I can swap 0.005 bitcoin for 500 USDT first.", "swap_coin"),
    ({"USD": 3000}, "You have no USDT yet, so you'd have to get some first. I can buy 500 USDT with your dollars first.", "buy_coin"),
    ({"USD": 20}, "", ""),  # Nothing covers it, so nothing is offered.
    ({"USD": 0, "USDC": 1500}, "", ""),  # No dollars for the fees.
])
def test_what_would_cover_it(held, says, step):
    policy = verified()
    policy.crm._customers["CUST-1001"]["balances"] = held
    _, refused = prepare(policy, "send_coin", "USDT", 500, "Maria Gonzalez")
    assert not refused.allowed and refused.reason == "not enough in the account"
    assert str(refused.data.get("offer", "")).startswith(says) and refused.data.get("offer_do", {}).get("kind", "") == step


@pytest.mark.parametrize("coin, amount, has, usdc, says", [
    ("ETH", 1.3, 1.2, 1500, "I can swap 294.88 USDC for 0.1 ether first."), ("ETH", 1.3, 1.2, 280, "I can buy 0.1 ether with your dollars first."),
    ("BTC", 0.0401, 0.04, 1500, "I can swap 10.17 USDC for 0.000116 bitcoin first."),  # The least one can swap is 10 dollars' worth.
])
def test_what_he_offers_goes_by_the_price_of_the_day(monkeypatch, coin, amount, has, usdc, says):
    """He offered 250 USDC for 0.1 ether, and then read out 294.88. The offer went by the made-up prices, and the quote by the real ones."""
    monkeypatch.setattr(coins, "price", lambda code: {"BTC": 87_654.32, "ETH": 2_948.77}.get(code, 1.0))
    quote = {"kind": coins.SEND, "coin": coin, "coin_amount": amount, "amount_usd": 100.0, "fee_usd": 1.0}
    assert says in funding.offer(quote, {"USD": 3000, coin: has, "USDC": usdc}, True, "Priya Shah", 10_000)["offer"]


def test_no_swap_is_offered_that_would_use_up_the_day():
    lines, moved = _call("send 0.05 bitcoin to Maria")
    assert "swap" not in lines[-1] and not moved


@pytest.mark.parametrize("turns, kind, usd, coin, gives", [
    (("swap 0.01 bitcoin for ether", "yes"), "swap_coin", 1000, "ETH", "0.01 bitcoin for 0.4 ether"),
    (("swap my bitcoin for ether", "0.01 bitcoin", "yes swap it"), "swap_coin", 1000, "ETH", "0.01 bitcoin for 0.4 ether"),
    (("swap 100 dollars of bitcoin into USDT", "make it 200", "yes"), "swap_coin", 200, "USDT", "0.002 bitcoin for 200 USDT"),
    (("swap all my USDC for USDT", "yes"), "swap_coin", 1500, "USDT", "1,500 USDC for 1,500 USDT"),
    (("swap 0.01 bitcoin for ether", "no, for USDC", "yes"), "swap_coin", 1000, "USDC", "0.01 bitcoin for 1,000 USDC"),
])
def test_one_coin_for_another(turns, kind, usd, coin, gives):
    lines, moved = _call(*turns)
    assert moved == [(kind, usd, coin, "")], lines
    assert gives in " ".join(lines)


def test_a_swap_moves_both_coins():
    policy = verified()
    before = balances(policy).copy()
    quote = policy.get_quote(kind="swap_coin", coin="USDT", coin_amount=380, from_coin="USDC").data
    prepared = policy.prepare_transfer(quote["quote_id"], "")
    play_readback(policy, prepared)
    policy.record_caller_turn("Yes, swap the USDC for USDT.")
    assert policy.confirm_transfer(prepared.data["transfer_id"]).allowed
    assert balances(policy) == pytest.approx({**before, "USDC": before["USDC"] - 380, "USDT": before["USDT"] + 380, "USD": before["USD"] - 1.90})


@pytest.mark.parametrize("said", ["add 500 dollars to my balance", "can I top up my account?", "I want to deposit money"])
def test_topping_up(said):
    lines, moved = _call(said)
    assert funding.NO_TOP_UP in lines[-1] and not moved


@pytest.mark.parametrize("said, counts", [
    ("Yes, swap the USDC for USDT.", True), ("yes swap it", True), ("Yes, swap 380 USDC.", True), ("yes, swap the USDT for USDC", False),
    ("yes, sell it", False), ("yes, 500", False), ("yes, the bitcoin", False), ("yes but use ether", False),
])
def test_what_is_a_yes_to_a_swap(said, counts):
    policy = verified()
    quote = policy.get_quote(kind="swap_coin", coin="USDT", coin_amount=380, from_coin="USDC").data
    prepared = policy.prepare_transfer(quote["quote_id"], "")
    play_readback(policy, prepared)
    policy.record_caller_turn(said)
    assert policy.confirm_transfer(prepared.data["transfer_id"]).allowed is counts


def test_the_page_is_told_what_was_offered():
    short = {"allowed": False, "reason": "not enough in the account"}
    for step, offer in (({"pay_from": "bank"}, "bank"), ({"kind": "swap_coin"}, "swap"), ({"kind": "buy_coin"}, "buy")):
        assert shown.step("prepare_transfer", {**short, "offer_do": step})["result"]["offer"] == offer
    assert "offer" not in shown.step("prepare_transfer", short)["result"]
