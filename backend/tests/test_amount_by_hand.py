"""A tap on the amount in the price card puts "Make it 300 dollars." into the text box, and it reaches him as the caller's own words.
The card counts on three things: a new quote for exactly that figure, read back, and a yes that sends it and nothing else."""

import pytest

from app.adapters.payments import MemoryPaymentsAdapter
from app.calls import register_call
from app.clock import FakeClock
from app.config import QUOTE_TTL_SECONDS
from tests import test_corrections
from tests.test_backup import Caller

ID = "My customer ID is CUST-1001 and the last four is 4412."
ABROAD = "Send 1,600 dollars to Dana Levi in Israel."
BITCOIN = "Buy 200 dollars of bitcoin."
# As the card writes them: with a comma for the thousands, and cents only where there are any.
FIGURES = [("300", 300), ("300.50", 300.5), ("1,250.50", 1250.5), ("2,000", 2000), ("75", 75), ("10.01", 10.01)]


@pytest.mark.parametrize("figure, usd", FIGURES)
@pytest.mark.parametrize("asked, sends", [(ABROAD, ("dollars", "", "Dana Levi")), (BITCOIN, ("buy_coin", "BTC", ""))])
def test_the_new_amount_is_read_back_and_a_yes_sends_it(asked, sends, figure, usd):
    said, sent = test_corrections._call(asked, f"Make it {figure} dollars.", "Yes.")
    assert f"${figure} " in said[-2] and said[-2].endswith("?")
    kind, coin, to = sends
    assert sent == [(kind, usd, coin, to)]


def test_the_figure_of_the_fee_itself():
    """He takes it for the fee, and reads the amount there was again. So does the card, which has no new quote."""
    said, sent = test_corrections._call(ABROAD, "Make it 12.40 dollars.", "Yes.")
    assert f"send ${sent[0][1]:,.0f} to Dana Levi" in said[-2], "a yes sends what he read out last"


@pytest.mark.parametrize("asked", [ABROAD, BITCOIN])
def test_after_the_price_has_run_out(asked, monkeypatch):
    clock = FakeClock()

    def late(session_id):
        call = register_call(session_id)
        call.policy.clock = clock
        call.policy.payments = call.payments = MemoryPaymentsAdapter(clock=clock)
        hears = call.record_caller

        def later(turn):
            if turn.startswith("Make it"):
                clock.advance(QUOTE_TTL_SECONDS + 1)
            return hears(turn)

        call.record_caller = later
        return call

    monkeypatch.setattr(test_corrections, "register_call", late)
    said, sent = test_corrections._call(asked, "Make it 300 dollars.", "Yes.")
    assert "$300 " in said[-2]
    assert [usd for _, usd, _, _ in sent] == [300]


def test_a_price_asked_before_the_id():
    said, sent = test_corrections._call("Quote 1,600 dollars to Israel for Dana Levi.", "Make it 300 dollars.", ID, "Yes.", known=False)
    assert "To send 300 dollars to Israel, the fee is $2.65" in said[1] and "send $300 to Dana Levi in Israel" in said[2]
    assert [usd for _, usd, _, _ in sent] == [300]


async def test_the_page_gets_the_new_quote():
    caller = Caller(live=False)
    await caller.turn()
    for line in (ID, ABROAD, "Make it 300 dollars."):
        await caller.says(line)
    quotes = [event["result"] for event in caller.seen("tool") if event["name"] == "get_quote"]
    assert [quote["amount_usd"] for quote in quotes] == [1600, 300]
    assert quotes[1]["receive_amount"] == round(300 * quotes[1]["rate"], 2)
    assert caller.seen("tool")[-1]["name"] == "prepare_transfer", "the card asks for a yes only after a new read-back"
    await caller.says("Yes, send it.")
    assert [item["amount_usd"] for item in caller.session.state.transfers()] == [300]
    await caller.hang_up()
