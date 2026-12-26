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
FROM_BALANCE = "It comes out of your dollar balance."

_DAYS = re.compile(rf"\b(?:{ACH_DAYS}|three) (?:business|working) days\b", re.IGNORECASE)
NAMES_BANK = re.compile(
    r"\bach\b|\ba[ .-]c[ .-]h\b|\b(?:my|the|our|linked) (?:\w+ )?(?:bank|checking|savings)\b(?: account)?|\bbank (?:account|transfer|debit)\b|\bdirect debit\b",
    re.IGNORECASE,
)
NAMES_ANOTHER_SOURCE = re.compile(rf"{NAMES_BANK.pattern}|\b(?:my|the|a|by|with|on|from) (?:\w+ )?(?:card|visa|mastercard)\b|\b(?:from|via|through|by) bank\b|\bmy (?!dollar\b|own\b)\w+ account\b", re.IGNORECASE)  # Not the balance.
_BANK = (  # "My business checking account", but not "my bank statement".
    r"(?:(?:(?:my |the |our |linked )(?:(?!balance)\w+ )?|own )?(?:bank|checking|savings)(?: account| transfer)?(?! (?:statement|cards?|details?|number|balance|manager|app)\b)|(?:my |the )(?:linked account|account (?:at|with) (?:my |the )bank))"
)
_BALANCE = r"(?:my |the )?(?:dollar |usd |account )?balance"


def _as_chosen(way: str, verbs: str = "", more: str = "") -> re.Pattern[str]:
    """A way to pay as people name it who choose it: "from my bank", "charge the balance", "the bank is fine"."""
    return re.compile(
        r"(?<!call )(?<!calling )\b(?:(?:from|use|using|with|through|via|by|as|out of|off(?: of)?|against|charge|debit|hit|draw|take|pull|prefer|(?:charge|bill|put) (?:it|this|that) (?:to|on)|"
        r"(?:switch|change|go back|set)(?: (?:it|this|that))?(?: back)? to|make (?:it|this|that)|(?:how|what) about)(?: a(?= bank transfer))?"
        rf"{verbs})(?: just)?(?: (?:the |my )?(?:money|cash|funds|dollars) (?:in|on|at))? {way}\b|"
        rf"(?<!no )\b{way}(?:(?: is|'s)? (?:fine|ok|okay|good|better|alright|all right)(?! with\b)| works| it is|,? (?:then|instead|of course|after all))\b{more}",
        re.IGNORECASE,
    )


# "Is this the bank?" and "to her bank account" pay nothing by ACH, and "I'd like to do a bank transfer" only means sending.
PAYS_BY_BANK = _as_chosen(
    _BANK, "|(?:want|like|do)(?! bank transfer)", r"|(?<!no )\b(?:ach|a[ .-]c[ .-]h|direct debit|bank (?:debit|draft))\b|"
    rf"^\W*(?:(?:no(?! bank)|yes|yeah|ok|okay|um|uh|so|actually|please|nope|nah)\W+)*(?!bank transfer){_BANK}(?:,? please)?\W*$"
)
NAMES_BALANCE = _as_chosen(_BALANCE)  # "I'd like my balance" asks what's in it.
ONLY_MY_BALANCE = re.compile(rf"\W*(?:no|nope|nah|actually|sorry|wait)\W+{_BALANCE}(?:,? please)?\W*", re.IGNORECASE)  # So does this, unless the bank is to pay.
# "Is that coming out of my checking account?" asks where it comes from, and chooses nothing.
ASKS_FROM_WHERE = re.compile(
    r"\b(?:is|does|will|did|are|do) (?:it|that|this|the money|they|you)\b[^.!]*\b(?:from|out of|using)\b[^.!]*\b(?:account|bank|balance|checking|savings|card)\b[^.!]*\?|"
    r"\b(?:which|what) (?:account|pocket)\b[^.!]*\?|\bwhere (?:does|is|will) (?:it|that|the money|this) com(?:e|ing) from\b",
    re.IGNORECASE,
)
# A question about a way to pay chooses none. "Can you take it from my bank?" asks for it, but not "Can you tell me if it comes from my bank?"
_ASKS_FOR_IT = re.compile(
    r"(?<!how )(?<!why )\b(?:(?:can|could|may|shall) (?:you|i|we)|would you)\b(?! (?:still|lose|be)\b)|\b(?:can't|couldn't) (?:you|i|we)\b|\bwhy (?:not|don't)\b|\bhow about\b|"
    r"\bwhat about (?=(?:from|using)\b)|\b(?:can|could) (?:it|this|that)(?: one)? (?:come|be|go)\b|\b(?:wondering if|any chance) (?:you|i|we) (?:can|could)\b|\bis there a way to\b|"
    r"\b(?:(?:don't )?mind|please|instead|make sure|as long as|i hope)\b|\b(?:ok|okay|all right|alright|fine|possible) (?:to|if)\b",
    re.IGNORECASE,
)
_WANTS_TO_KNOW = re.compile(r"\b(?:whether|tell me|told me|heard|explain|understand|confirm|check|ask(?:ing)?|know (?:about|if|what|how))\b", re.IGNORECASE)
_ASKS = re.compile(
    r"\?|\b(?:if(?! (?:(?:that|it)'s )?(?:possible|ok|okay|fine)\b)|what\w*|how|why|which|where|when|who|i thought|comes|goes|takes|uses|leaves|isn't|doesn't|won't)\b|"
    r"^\W*(?:(?:so|and|but|okay|ok|wait|yes|yeah|no|sorry)\W+)*(?:does|do(?! it)|will|would|is|are|am|did|should|must|suppose|say)\b",
    re.IGNORECASE,
)
# What goes in front of the verb tells an order from a question: "Send it from my bank to Juan, who lives in Colombia" and "If I send it from my bank".
_ORDER = re.compile(
    r"(?<!\bi )(?<!\bwe )\b(?:send|use|take|pull|charge|debit|draw|pay|wire|do it|(?<!bank )(?<!\ba )(?<!the )(?<!this )(?<!my )transfer)\b|"
    r"\b(?:(?:should|has to|must|needs to|(?:want|like|need) (?:it|that|this|the money) to|make it|let it) (?:come|go)|put it through)\b", re.IGNORECASE
)
_ASKED = re.compile(
    r"\b(?:if|when\w*|what\w*|how|why|where|which|who|once|after|before|suppose|say|imagine|assuming|thought|can \w+ still|(?:can|could) (?:it|this|that)|do(?! it)|(?:does|did|is|are|am|was|(?<!\bi )(?<!\bwe )will)(?:n't)?|(?:should|must) (?:i|we|you|it|the|my)|"
    r"(?<!i )would(?:n't)?|won't|(?:it|that|this|you|they)'ll|(?:you|we|they) don't)\b|\b(?:you|they|people|always|usually) (?=\w+$)",
    re.IGNORECASE,
)
_NOT_THAT = re.compile(r"\b(?:not|never|\w+n't|instead of|rather than|than|forget|scratch|skip)\b", re.IGNORECASE)
_NEW_CLAUSE = re.compile(r",|\b(?:so|but|just|and(?= (?:i'd|i want|i need|please)\b))\b", re.IGNORECASE)
TOP_UP = re.compile(
    r"\btop(?:ping)? (?:it |my \w+ )?up\b|\b(?:add|put|load|deposit)\w*\b[^.?!]*\b(?:to|in|into|on) (?:my|the) (?:balance|account)\b|\bdeposit (?:money|cash|funds)\b",
    re.IGNORECASE,
)
# Not "Did my bank transfer arrive?", nor "Can I make a bank transfer to India?", which only means sending.
_A_BANK_TRANSFER = re.compile(r"(?<!my )(?<!make a )\b(?:ach|a[ .-]c[ .-]h|direct debits?|bank transfers?)\b|\bif (?:i|you) (?:pay|use|choose)\b[^.?!]*\bbank\b", re.IGNORECASE)
BY_BANK = f"A bank transfer leaves your balance alone: it comes from your bank by ACH, for the same fee, and takes about {ACH_DAYS} business days."
NO_TOP_UP = "I can't top up your balance on a call, but I can pay a transfer straight from your bank by ACH."
NO_TOP_UP_HERE = "Nobody can top up a balance on a call here."  # To somebody without a bank on file, or whose account he doesn't know yet.


def _only_asks(text: str) -> bool:
    return bool(_WANTS_TO_KNOW.search(text) or _ASKS.search(text) and not _ASKS_FOR_IT.search(text))


def _clause(sentence: str, at: int) -> int:
    """Where the clause begins that has this in it."""
    return max((mark.end() for mark in _NEW_CLAUSE.finditer(sentence, 0, at)), default=0)


def _only_asked(sentence: str, at: int) -> bool:
    """Whether the sentence asks about the way to pay named there, and doesn't choose it."""
    verbs = [verb for verb in _ORDER.finditer(sentence) if verb.start() <= at and not ("?" in sentence and re.search(r"(?:come|go|through)$", verb[0], re.IGNORECASE))]
    if not verbs:
        return _only_asks(sentence)
    start = _clause(sentence, verbs[-1].start())
    lead = sentence[start : verbs[-1].end()]
    asks_for_it = _ASKS_FOR_IT.search(lead) or re.search(r"\bplease\b", sentence, re.IGNORECASE)
    return bool(_WANTS_TO_KNOW.search(sentence, start, at) or _ASKED.search(lead) and not asks_for_it)


def chosen(text: str) -> str:
    """The way to pay that a line chooses, or nothing. The last one counts. There are two, so "not from my balance" is the bank."""
    way = ""
    for sentence in re.split(r"(?<=[.?!])\s+", text.replace("\u2019", "'")):
        if TOP_UP.search(sentence):
            continue
        said, before = _ASKS_FOR_IT.sub(lambda asks: " " * len(asks[0]), sentence), 0  # "Can't you" is no "not".
        named = [(found.start(), BANK, BALANCE) for found in PAYS_BY_BANK.finditer(sentence)] + [(found.start(), BALANCE, BANK) for found in NAMES_BALANCE.finditer(sentence)]
        for at, this, other in sorted(named):
            if not _only_asked(sentence, at):
                way = other if _NOT_THAT.search(said, max(before, _clause(sentence, at)), at) else this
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
    prices = {code: coins.price(code) for code in COINS}  # The ones the quote will have, and they move a little until then.
    price = prices[coin]
    need = coins.rounded(coin, max(quote["coin_amount"] - has, 1.02 * LEAST_COIN_USD / price))
    if round(has + need, 8) < quote["coin_amount"]:
        need = coins.rounded(coin, need + 10 ** -COINS[coin]["places"])
    worth = need * price
    if worth + quote["amount_usd"] > left_today:
        return {}  # The swap would use up what the send needs.
    fees = round(worth * SWAP_FEE_BPS / 10_000, 2) + float(quote["fee_usd"])
    dollars = held.get("USD", 0.0)
    get = coins.named(coin, need)
    covers = [
        other for other in COINS
        if other != coin and held.get(other, 0.0) >= coins.rounded(other, worth / prices[other]) > 0 and dollars >= fees
    ]
    if covers:  # A coin that's worth a dollar first: giving up 380 of those is easy to follow.
        give = max(covers, key=lambda other: (other in coins.DOLLAR_COINS, held[other] * prices[other]))
        how = f"swap {coins.named(give, worth / prices[give])} for {get}"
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
