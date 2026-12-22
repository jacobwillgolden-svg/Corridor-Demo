"""Where the money comes from. Dollars and coins are two pockets, as they are in real life.

Dollars are paid from the balance, or pulled from the caller's linked bank by ACH, which takes days. Coins are paid only
from the coins in the wallet. When something is short, code works out what would cover it, he offers that, and nothing
happens until the caller agrees and then says yes to a read-back.
"""

from __future__ import annotations

import re
from typing import Any

from app import coins
from app.seed import COINS, LEAST_COIN_USD, SWAP_FEE_BPS

BALANCE, BANK = "balance", "bank"
ACH_DAYS = 3
ACH_MINUTES = ACH_DAYS * 24 * 60  # Everything else here is timed in minutes.
USE_THE_BANK = "Shall I use the bank?"
SET_THAT_UP = "Shall I set that up?"

_DAYS = re.compile(rf"\b(?:{ACH_DAYS}|three) (?:business|working) days\b", re.IGNORECASE)
NAMES_BANK = re.compile(
    r"\bach\b|\ba[ .-]c[ .-]h\b|\b(?:my|the|linked) (?:linked )?(?:bank|checking|savings)\b(?: account)?|\bbank (?:account|transfer|debit)\b|\bdirect debit\b",
    re.IGNORECASE,
)
# "Is this the bank?" and "to her bank account" pay nothing by ACH.
PAYS_BY_BANK = re.compile(
    r"\bach\b|\ba[ .-]c[ .-]h\b|\bdirect debit\b|\bbank (?:debit|draft)\b|\b(?:by|via|as a|with a|through a) bank transfer\b|"
    r"(?<!calling )(?<!call )\b(?:from|use|using|with|through|via|out of|off|pull|take|charge|debit|draw)\b[^.?!]{0,25}?\b(?:my|the|our|linked) (?:\w+ )?(?:bank|checking|savings)\b(?: account)?|"
    r"^\W*(?:(?:no|yes|yeah|actually|please)\W+)*(?:my |the )(?:bank|checking|savings)(?: account)?(?:,? (?:please|instead|then))?\W*$",
    re.IGNORECASE,
)
# "Is that coming out of my checking account?" asks where it comes from, and chooses nothing.
ASKS_FROM_WHERE = re.compile(
    r"\b(?:is|does|will|did|are|do) (?:it|that|this|the money|they|you)\b[^.!]*\b(?:from|out of|using)\b[^.!]*\b(?:account|bank|balance|checking|savings|card)\b[^.!]*\?|\b(?:which|what) (?:account|"
    r"pocket)\b[^.!]*\?|\bwhere (?:does|is|will) (?:it|that|the money|this) com(?:e|ing) from\b",
    re.IGNORECASE,
)
NAMES_BALANCE = re.compile(r"\b(?:from|use|with|out of) (?:my|the) (?:dollar )?balance\b", re.IGNORECASE)
TOP_UP = re.compile(
    r"\btop(?:ping)? (?:it |my \w+ )?up\b|\b(?:add|put|load|deposit)\w*\b[^.?!]*\b(?:to|in|into|on) (?:my|the) (?:balance|account)\b|\bdeposit (?:money|cash|funds)\b",
    re.IGNORECASE,
)
NO_TOP_UP = "I can't top up your balance on a call, but I can pay a transfer straight from your bank by ACH."
NO_TOP_UP_HERE = "Nobody can top up a balance on a call here."  # To somebody without a bank on file, or whose account he doesn't know yet.


def how_long(minutes: Any) -> str:
    return f"{ACH_DAYS} business days" if minutes == ACH_MINUTES else f"{minutes} minutes"


def in_minutes(text: str) -> str:
    """"About 3 business days", as the minutes the quote has, so the guard can check it like any other time."""
    return _DAYS.sub(f"{ACH_MINUTES:,} minutes", text)


def offer(quote: dict[str, Any], held: dict[str, float], bank: bool, name: str, left_today: float) -> dict[str, Any]:
    """What would cover it, in words and as the step to take. Nothing, when nothing would."""
    if not quote.get("kind"):
        if not bank:
            return {}
        said = f"With the fee, that's more than the {coins.dollars(held.get('USD', 0.0))} in your balance. I can pull it from your bank by ACH instead, and it takes about {how_long(ACH_MINUTES)}."
        return {"offer": f"{said} {USE_THE_BANK}", "offer_do": {"pay_from": BANK}}
    if quote["kind"] != coins.SEND:
        return {}
    coin, has = quote["coin"], held.get(quote["coin"], 0.0)
    if has >= quote["coin_amount"]:
        return {}  # It's the dollars for the fee that are short.
    price = float(COINS[coin]["price_usd"])
    need = coins.rounded(coin, max(quote["coin_amount"] - has, LEAST_COIN_USD / price))
    if round(has + need, 8) < quote["coin_amount"]:
        need = coins.rounded(coin, need + 10 ** -COINS[coin]["places"])
    worth = need * price
    if worth + quote["amount_usd"] > left_today:
        return {}  # The swap would use up what the send needs.
    fees = round(worth * SWAP_FEE_BPS / 10_000, 2) + float(quote["fee_usd"])
    dollars = held.get("USD", 0.0)
    get = coins.named(coin, need)
    covers = [
        other for other, item in COINS.items()
        if other != coin and held.get(other, 0.0) >= coins.rounded(other, worth / item["price_usd"]) > 0 and dollars >= fees
    ]
    if covers:  # A coin that's worth a dollar first: giving up 380 of those is easy to follow.
        give = max(covers, key=lambda other: (other in coins.DOLLAR_COINS, held[other] * COINS[other]["price_usd"]))
        how = f"swap {coins.named(give, worth / COINS[give]['price_usd'])} for {get}"
        step = {"kind": coins.SWAP, "coin": coin, "coin_amount": need, "from_coin": give}
    elif dollars >= worth + fees:
        how = f"buy {get} with your dollars"
        step = {"kind": coins.BUY, "coin": coin, "coin_amount": need}
    else:
        return {}
    first = f"That's more than the {coins.named(coin, has)} you have." if has else f"You have no {coins.NAMES[coin]} yet, so you'd have to get some first."
    return {
        "offer": f"{first} I can {how} first. {SET_THAT_UP}",
        "offer_do": step,
        "wanted": {"kind": coins.SEND, "coin": coin, "coin_amount": quote["coin_amount"], "name": name},
    }


def back_to(wanted: dict[str, Any]) -> str:
    return f"Shall I set up the {coins.named(wanted['coin'], wanted['coin_amount'])} to {wanted['name']} now?"
