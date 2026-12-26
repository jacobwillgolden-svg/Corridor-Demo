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
    r"(?<!no )\b(?:ach|a[ .-]c[ .-]h)\b|\bdirect debit\b|\bbank (?:debit|draft)\b|\b(?:by|via|as a|with a|through a) bank transfer\b|"
    r"(?<!calling )(?<!call )\b(?:from|use|using|with|through|via|out of|off|pull|take|charge|debit|draw)\b(?:(?!balance)[^.?!]){0,25}?\b(?:my|the|our|linked) (?:\w+ )?(?:bank|checking|savings)\b(?: account)?|"
    r"^\W*(?:(?:no|yes|yeah|actually|please)\W+)*(?:my |the )(?:bank|checking|savings)(?: account)?(?:,? (?:please|instead|then))?\W*$",
    re.IGNORECASE,
)
# "Is that coming out of my checking account?" asks where it comes from, and chooses nothing.
ASKS_FROM_WHERE = re.compile(
    r"\b(?:is|does|will|did|are|do) (?:it|that|this|the money|they|you)\b[^.!]*\b(?:from|out of|using)\b[^.!]*\b(?:account|bank|balance|checking|savings|card)\b[^.!]*\?|"
    r"\b(?:which|what) (?:account|pocket)\b[^.!]*\?|\bwhere (?:does|is|will) (?:it|that|the money|this) com(?:e|ing) from\b",
    re.IGNORECASE,
)
NAMES_BALANCE = re.compile(r"\b(?:from|use|using|with|out of) (?:my |the )?(?:dollar )?balance\b|\bbalance instead\b", re.IGNORECASE)
# A question about a way to pay chooses none. "Can you take it from my bank?" asks for it, but not "Can you tell me if it comes from my bank?"
_ASKS_FOR_IT = re.compile(
    r"\b(?:(?:can|could|may|shall) (?:you|i|we)|would you)\b(?! (?:still|lose|be)\b)|\b(?:can't|couldn't) (?:you|we)\b|\bwhy (?:not|don't)\b|\bhow about\b|\bwhat about (?=(?:from|using)\b)|"
    r"\b(?:can|could) (?:it|this|that)(?: one)? (?:come|be|go)\b|\b(?:wondering if|any chance) (?:you|i|we) (?:can|could)\b|\bis there a way to\b|"
    r"\b(?:mind|please|instead)\b|\b(?:ok|okay|all right|alright|fine|possible) (?:to|if)\b",
    re.IGNORECASE,
)
_WANTS_TO_KNOW = re.compile(r"\b(?:whether|tell me|explain|confirm|check|ask|know about)\b", re.IGNORECASE)
_ASKS = re.compile(
    r"\?|\b(?:if(?! possible)|what\w*|how|why|which|where|when|who|i thought)\b|^\W*(?:(?:so|and|but|okay|ok|wait|yes|yeah|no|sorry)\W+)*"
    r"(?:does|do(?! it)|will|would|is|are|am|did|should|must|(?:it|this|that)(?! (?:should|has to|must|needs to))|the|suppose|say)\b",
    re.IGNORECASE,
)
# "Use my bank, does that take longer?" is an order and a question. "If I use my bank, does that take longer?" is only a question.
_PARTS = re.compile(r"(?<=[.?!])\s+|(?<=,)\s+(?=(?:does|is|will|would|that|how)\b)", re.IGNORECASE)
_ORDERS = re.compile(r"\W*(?:(?:ok|okay|yes|yeah|no|then|please|actually)\W+)*(?:use|take|pull|charge|pay|i want|i'd|i'll|let's)\b", re.IGNORECASE)
_NOT_THAT = re.compile(r"\b(?:not|never|\w+n't|instead of|rather than|than)\b", re.IGNORECASE)
TOP_UP = re.compile(
    r"\btop(?:ping)? (?:it |my \w+ )?up\b|\b(?:add|put|load|deposit)\w*\b[^.?!]*\b(?:to|in|into|on) (?:my|the) (?:balance|account)\b|\bdeposit (?:money|cash|funds)\b",
    re.IGNORECASE,
)
# Not "Did my bank transfer arrive?", nor "Can I make a bank transfer to India?", which only means sending.
_A_BANK_TRANSFER = re.compile(r"(?<!my )(?<!make a )\b(?:ach|a[ .-]c[ .-]h|direct debits?|bank transfers?)\b|\bif (?:i|you) (?:pay|use|choose)\b[^.?!]*\bbank\b", re.IGNORECASE)
BY_BANK = f"A bank transfer leaves your balance alone: it comes from your bank by ACH, for the same fee, and takes about {ACH_DAYS} business days."
NO_TOP_UP = "I can't top up your balance on a call, but I can pay a transfer straight from your bank by ACH."
NO_TOP_UP_HERE = "Nobody can top up a balance on a call here."  # To somebody without a bank on file, or whose account he doesn't know yet.


def _only_asks(sentence: str) -> bool:
    if sentence.endswith(",") and not _ORDERS.match(sentence):
        return True
    return bool(_WANTS_TO_KNOW.search(sentence) or _ASKS.search(sentence) and not _ASKS_FOR_IT.search(sentence))


def chosen(text: str) -> str:
    """The way to pay that a line chooses, or nothing. The last one counts. There are two, so "not from my balance" is the bank."""
    way = ""
    for sentence in _PARTS.split(text.replace("\u2019", "'")):
        if _only_asks(sentence) or TOP_UP.search(sentence):
            continue
        sentence, before = _ASKS_FOR_IT.sub(" ", sentence), 0
        named = [(said.start(), BANK, BALANCE) for said in PAYS_BY_BANK.finditer(sentence)] + [(said.start(), BALANCE, BANK) for said in NAMES_BALANCE.finditer(sentence)]
        for at, this, other in sorted(named):
            way = other if _NOT_THAT.search(sentence, max(before, sentence.rfind(",", 0, at)), at) else this
            before = at
    return way


def asks_about_bank(text: str) -> bool:
    return bool(_only_asks(text) and _A_BANK_TRANSFER.search(text)) and not chosen(text)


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
