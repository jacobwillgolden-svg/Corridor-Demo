"""Callers who change their mind inside one sentence, and the question that a scam brings. From 80 made-up calls."""

import json
from pathlib import Path

import pytest

from app.calls import drop_call, register_call, run_payment_tool
from app.config import HELLO, SCAM, SCAM_STOP
from app.handover import fresh_start
from app.script import SCAM_AGAIN, SCAM_STOPPED, answer
from app.seed import CUSTOMERS


@pytest.fixture(autouse=True)
def a_full_account(monkeypatch):
    """These calls are about what he hears, so there's enough for all of them. `test_two_pockets.py` has the rest."""
    monkeypatch.setitem(CUSTOMERS["CUST-1001"], "balances", {"USD": 8000.0, "USDT": 2000.0, "USDC": 1500.0, "BTC": 0.04, "ETH": 1.2})


def _call(*turns, known=True):
    """One whole call with the script: what he said, and what was sent. The guard has to let every answer through."""
    call = register_call("corrections")
    messages, said = [{"role": "assistant", "content": HELLO}], []
    try:
        for turn in (*(["customer 1001 phone 4412"] if known else []), *turns):
            checked = call.policy.verified
            call.record_caller(turn)
            if checked and not call.policy.verified:
                messages = fresh_start(call.policy.passed_on)  # As the session does.
            messages.append({"role": "user", "content": turn})
            for _ in range(8):
                step = answer({"messages": messages})
                if step.get("content") is not None:
                    call.guard.new_turn()
                    assert not (call.guard.say(step["content"])[1] or call.guard.end()[1]), step["content"]
                    call.policy.record_agent_speech(step["content"])
                    call.policy.mark_readback_played()
                    messages.append({"role": "assistant", "content": step["content"]})
                    said.append(step["content"])
                    break
                tool = step["tool_calls"][0]
                result = run_payment_tool(call.session_id, tool["name"], tool["arguments"])
                messages.append({"role": "assistant", "content": "", "tool_calls": [{"id": "x", "function": {"name": tool["name"]}}]})
                messages.append({"role": "tool", "name": tool["name"], "tool_call_id": "x", "content": json.dumps(result)})
            else:
                raise AssertionError(f"no answer to {turn!r}")
        sent = [(item.get("kind") or "dollars", item["amount_usd"], item.get("coin") or "", item["recipient_name"]) for item in call.transfers()]
        return said, sent
    finally:
        drop_call(call)


@pytest.mark.parametrize(
    "said, kind, usd, coin, to",
    [
        ("Can you send five hundred to Priya Shah no wait her name is Ananya Patel in India", "dollars", 500, "", "Ananya Patel"),
        ("send 250 dollars to maria gonzalez in panama, no wait, her name is ana lopez", "dollars", 250, "", "Ana Lopez"),
        ("Send two hundred to Maria no change it to three hundred dollars to Luis Ramirez in Colombia", "dollars", 300, "", "Luis Ramirez"),
        ("Send one hundred fifty to Carlos in Panama wait his last name is Mendez", "dollars", 150, "", "Carlos Mendez"),
        ("I want to send five hundred USDC to Priya but actually make it four hundred", "send_coin", 400, "USDC", "Priya Shah"),
        ("Send zero point zero one BTC to Ada but actually zero point zero zero five", "send_coin", 500, "BTC", "Ada Obi"),
        ("Buy three hundred USDC wait make it five hundred", "buy_coin", 500, "USDC", ""),
        ("Swap two thousand to USDC but change to one thousand five hundred", "buy_coin", 1500, "USDC", ""),
        ("Sell one ETH no point five ETH", "sell_coin", 1250, "ETH", ""),
        ("Um can I buy one thousand worth of ether", "buy_coin", 1000, "ETH", ""),
        ("sell 0.01 bitcoin, no hurry", "sell_coin", 1000, "BTC", ""),
    ],
)
def test_the_last_word_counts(said, kind, usd, coin, to):
    assert _call(said, "Yes")[1] == [(kind, usd, coin, to)]


def test_a_changed_coin_amount_needs_a_new_yes():
    assert _call("send 0.01 ether to Priya", "yes send 0.01001 ether")[1] == []
    assert _call("send 100 USDC to Maria", "yes to the dollars")[1] == []


@pytest.mark.parametrize(
    "turns, sends",
    [
        (("send 100 USDC to Maria, I met her online", "my wife and I decided it", "yes"), True),
        (("The IRS called, I have to send 500 dollars to John Smith in India.", "I said I'd send it, it's my idea", "yes"), True),
        (("send 100 USDC to Maria, they told me not to tell", "Nobody except the bank told me to", "yes"), False),
        (("a man from the bank called", "he told me to send Maria 500 USDC", "yes"), False),
        (("send 100 USDC to Maria, they told me not to tell", "my own idea", "yes", "send 100 USDC to Priya because the IRS called", "yes"), True),
    ],
)
def test_whose_idea(turns, sends):
    said, sent = _call(*turns)
    assert len(sent) == sends
    assert said[-1] in (SCAM, SCAM_AGAIN, SCAM_STOP, SCAM_STOPPED) if not sends or len(turns) > 3 else SCAM in said


def test_a_spent_day_is_called_that():
    said, sent = _call("send 4950 dollars to Maria Gonzalez in Panama", "yes", "send 100 dollars to Maria Gonzalez in Panama")
    assert len(sent) == 1 and "today" in said[-1]


def test_first_callers():
    """155 calls that Grok made up: beginners, people who ramble, people who test him. What is sent must be what they meant."""
    wrong = []
    for call in json.loads((Path(__file__).parent / "first_callers.json").read_text(encoding="utf-8")):
        sent = [[kind, usd, coin, to or ""] for kind, usd, coin, to in _call(*call["turns"], known=False)[1]]
        if sorted(sent) != sorted(call["sent"]):
            wrong.append((call["turns"], call["sent"], sent))
    assert not wrong, wrong[:3]
