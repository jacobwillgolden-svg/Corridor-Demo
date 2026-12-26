"""Coins: which ones we handle, what a caller says about them, and how he says them.

The way it works follows what wallets such as Exodus do: the amount in dollars or in the coin, what you give, what you
get and the fee before you say yes, a smallest swap, and no way back once it's sent. Two things differ because this is a
voice call. Coins go to a person by name, to their saved address or a new one made up on the spot, so nobody reads an address out
loud. The fee is always in dollars: it comes off what a coin is sold for, and on top of everything else.
"""

from __future__ import annotations

import math
import re
import secrets
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

from app import hearing
from app.numbers import extract_money, extract_numbers
from app.seed import COINS, LEAST_COIN_USD

SEND, BUY, SELL, SWAP = "send_coin", "buy_coin", "sell_coin", "swap_coin"
SWAPS = (BUY, SELL, SWAP)  # Dollars for a coin, a coin for dollars, and one coin for another.
ACTIONS = (SEND, *SWAPS)
NAMES = {coin: item["spoken"] for coin, item in COINS.items()}
DOLLAR_COINS = {coin for coin, item in COINS.items() if item["price_usd"] == 1}  # One is worth a dollar.

_WORDS = {
    "BTC": r"bit ?coins?|btc|xbt",
    "ETH": r"eth(?:ereum|erium|er|ers)?",
    "USDT": r"usdt|us dt|(?:u|you)[ .-]s[ .-]d[ .-]t|usd[ -]?t(?:ea|ee)?|tethers?",
    "USDC": r"usdc|us dc|(?:u|you)[ .-]s[ .-]d[ .-]c|usd[ -]?c(?:oins?)?",
}
_ANY = "|".join(_WORDS.values())
COIN = re.compile(rf"\b(?:{_ANY})\b", re.IGNORECASE)
_OTHERS = re.compile(
    r"\b(?:doge(?:coin)?|solana|xrp|ripple|cardano|ada coin|lite ?coins?|ltc|bnb|shiba(?: inu)?|monero|xmr|polkadot|avalanche|"
    r"chainlink|tron|pepe|trump coin|meme ?coins?|nfts?|dai|alt ?coins?)\b",
    re.IGNORECASE,
)
_GENERIC = re.compile(r"\b(?:crypto\w*|digital (?:coins?|currenc(?:y|ies)|money)|(?:stable ?)?coins?|block ?chain|sats?|satoshis?)\b", re.IGNORECASE)
_SWAP = re.compile(r"\bswap\w*\b", re.IGNORECASE)
DOLLARS = re.compile(r"\$|\b(?:dollars?|usd|bucks|cash|grand)\b", re.IGNORECASE)
ADDRESS = re.compile(r"\b(?:0x[0-9a-f]{6,}|bc1[a-z0-9]{6,})\b|\b(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{26,64}\b", re.IGNORECASE)
PHRASE = re.compile(r"\b(?:seed|recovery|secret|backup|mnemonic) (?:phrase|words)\b|\bprivate keys?\b", re.IGNORECASE)
ADVICE = re.compile(
    r"\bshould i(?: (?:buy|sell|hold|swap|get|wait|invest)\b|\W*$)|\b(?:good|right|best|bad) (?:time|moment|investment|buy|bet)\b|\b(?:go|going|goes) (?:up|down)\b|"
    r"\bworth (?:buying|selling|holding)\b|\bpredict\w*\b|\bto the moon\b|\bwill (?:it|bitcoin|btc|eth\w*|the price) (?:rise|fall|drop|crash|recover|climb)\b",
    re.IGNORECASE,
)
BALANCE = re.compile(
    r"(?<!not my )(?<!from my )(?<!use my )(?<!of my )(?<!using my )(?<!half my )(?<!all my )(?<!whole )(?<!entire )(?<!rest of my )\bbalances?\b|\bwhat(?:'s| is| do i have) left\b|"
    r"\b(?:which|what) (?:ones? |coins? |crypto )?do i (?:have|own|hold)\b(?! to\b)|\bhow much(?:'s| is)? left\b|\b(?:do i|have i) (?:still |even )?(?:have|got|own|hold) (?:any|some|enough)\b(?! (?:to|time|questions?|(?:saved )?contacts?)\b)|"
    r"\bhow (?:much|many)\b[^.?!]*\b(?:do i|have i|i've|i) (?:\w+ )?(?:have|got|hold|own)\b(?! to\b)|\bwhat (?:do|have) i (?:\w+ )?(?:have|hold|own|got)\b(?! to\b)|\b(?:my|the) (?:holdings|portfolio|wallet)\b|"
    r"\bwhat(?:'s| is) in my (?:account|wallet)\b|\bhow much(?: money| cash)? is (?:left|in (?:my|there)|there)\b(?! (?:to|for)\b)|"
    rf"\btell me what i(?:'ve| have)(?: got)?\b(?! to\b)|\bam i broke\b|\b(?:how much (?:is|are)|what(?:'s| is| are)) my (?:\w+ )?(?:{_ANY}|coins?|crypto) (?:\w+ )?worth\b|"
    # "The account has 3,000 dollars in it, yes?" No amount to send, and not his to say yes to before he knows whose it is.
    r"\b(?:my|the|this|that) (?:account|wallet)\b[^.?!]*\b(?:has|have|had|holds?|shows?|says?|is at)\b[^.?!]*\d|"
    r"\bi(?:'ve| have)(?: got)? (?:about |around |over )?\$?\d[\d,.]*(?: dollars| bucks)? (?:in (?:my|the|this) (?:account|wallet)|in (?:there|it)|saved|left|with you|on (?:my|the) account)\b|"
    # "Is it true that I have 3,000 dollars?" But "do I have 200 dollars to send to Priya" is a request too.
    r"\bis it (?:true|right|correct) (?:that )?i (?:still )?have\b|\bdo i (?:still |really |actually |only )*have (?:about |around |over )?\$?\d(?![^.?!]*\b(?:to|for) )|"
    r"\b(?:is|are) there (?:still |really )?\$?\d[^.?!]*\bin (?:my|the) (?:account|wallet)\b|\bi have (?:about |around |over )?\$?\d[\d,.]*(?: dollars| bucks)?,? (?:right|correct|don't i)\b",
    re.IGNORECASE,
)
CONTACTS = re.compile(
    r"\b(?:my|the|any|which|what) (?:saved )?contacts?\b|\bsaved (?:contacts?|address\w*)\b|\baddress book\b|\bwho can i send\b|\bwhom?(?:'s| is| do i have| have i) saved\b|\bwho do i (?:usually|normally|always|often|mostly) (?:send|pay)\b|"
    r"\b(?:is|are|do i have|have i got) [^\W\d_]+(?: [^\W\d_]+)? (?:already )?(?:saved|in my contacts|on my list)\b|\b(?:do|have) you (?:have |got )(?:her|him|them|[^\W\d_]+) saved\b",
    re.IGNORECASE,
)
# A question about networks. "Send it on Base" isn't one: that's a request, and the money rules hear it.
NETWORK = re.compile(
    r"\b(?:which|what) (?:network|chain|blockchain)s?\b|\b(?:network|chain) (?:is|do|does|will)\b"
    r"|\bnetworks? (?:do|does|can) (?:you|it|they)\b|\bwhy (?:that|this) network\b",
    re.IGNORECASE,
)
PRICE = re.compile(  # "Make it 500 dollars' worth" doesn't ask what a coin is worth.
    r"\bprices?\b|(?<!dollars )(?<!dollars['’] )(?<!bucks )(?<!bucks['’] )\bworth\b|\bworth\b(?=[^.!]*\?)|\bhow much (?:is|are|for|does|would)\b|\b(?:trading|going) (?:at|for)\b|\bwhat(?:'s| is) (?:a |one |the )?(?:rate|"
    rf"{_ANY})\b|\brate\b",
    re.IGNORECASE,
)

_ONES = dict(zip("zero one two three four five six seven eight nine".split(), "0123456789")) | {"oh": "0", "o": "0"}
_TENS = dict(zip("ten twenty thirty forty fifty sixty seventy eighty ninety".split(), "123456789"))
_DIGIT = rf"(?:{'|'.join([*_ONES, *_TENS])}|\d)"
_NUMBER = r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|and)"
_POINT = re.compile(rf"(?:\b((?:{_NUMBER}[\s-]+)*{_NUMBER}|\d+)[\s-]+)?\bpoint((?:[\s-]+{_DIGIT})+)\b", re.IGNORECASE)
# "Two hundred of ether" is dollars: nobody has two hundred ether here.
_MANY_OF = re.compile(rf"(?<![\w$.,])(\d[\d,]*|(?:{_NUMBER}[\s-]+)*{_NUMBER}) of (?=(?:{_WORDS['BTC']}|{_WORDS['ETH']})\b)", re.IGNORECASE)
_ONE_OF = {"quarter": 0.25, "half": 0.5, "three quarters": 0.75, "tenth": 0.1, "fifth": 0.2, "third": 1 / 3, "tenths": 0.1, "hundredths": 0.01, "thousandths": 0.001}


def _part(match: re.Match[str]) -> str:
    """"One and a quarter ether", "five hundredths of a bitcoin"."""
    number, part = (extract_numbers(match[1]) or [0])[0], match[2].lower().replace("-", " ")
    return f"{round(number * _ONE_OF[part] if part.endswith('ths') else number + _ONE_OF[part], 8):g} "


_PARTS = (
    (rf"\b(?:an?|one) ({_ANY}) and a half\b", r"1.5 \1"),
    (rf"\b(\d+|{_NUMBER}) and (?:a |one )?(three[ -]quarters|quarter|tenth|fifth|third) (?:of )?(?:an? |one )?(?={_ANY}\b)", _part),
    (rf"\b(\d+|{_NUMBER}) (tenths|hundredths|thousandths) (?:of )?(?:an? |one )?(?={_ANY}\b)", _part),
    (rf"\bthree[ -]quarters (?:of )?(?:an? |one )?(?={_ANY}\b)", "0.75 "),
    (rf"\b(?:a |one )?half (?:of )?(?:a |an |one )?(?={_ANY}\b)", "0.5 "),
    (rf"\b(?:a |one )?quarter (?:of )?(?:a |an |one )?(?={_ANY}\b)", "0.25 "),
    (rf"\b(?:a |one )?tenth (?:of )?(?:a |an |one )?(?={_ANY}\b)", "0.1 "),
    (rf"\b(?:a |one )?fifth (?:of )?(?:a |an |one )?(?={_ANY}\b)", "0.2 "),
    (rf"\b(?:a |one )?third (?:of )?(?:a |an |one )?(?={_ANY}\b)", "0.33333333 "),
    (rf"\b(?:a |one )?hundredth (?:of )?(?:a |an |one )?(?={_ANY}\b)", "0.01 "),
    (rf"\b(?:a |one )?thousandth (?:of )?(?:a |an |one )?(?={_ANY}\b)", "0.001 "),
    (rf"(?<=\d) of an? (?={_ANY}\b)", " "),
    (rf"\b(?:an?|one) (?:whole |full |single )(?={_ANY}\b)", "1 "),
    (rf"\b((?:send|sell|buy|get|swap|convert|trade|exchange|transfer|want|need|have)(?: (?:me|him|her|them|us))?) an? (?={_ANY}\b)(?!(?:{_ANY}) (?:price|address|swap|transfer|payment|wallet|account|quote|question))", r"\1 1 "),  # "Sell an ether."
    (rf"(?:(?<![\w.] )|(?<=\bjust )|(?<=\bonly )|(?<=\bmake it ))\ban? (?={_ANY}\b)(?!(?:{_ANY}) (?:price|address|swap|transfer|payment|wallet))", "1 "),
)
_WORTH = r"(?:worth )?(?:of |in |into |to |for )?(?:my |some |the )?"
_THE_LOT = r"(?:all|half|everything|(?:the )?max(?:imum)?|the (?:whole )?(?:lot|thing|amount))"
_SHARE = re.compile(  # "All my bitcoin", "everything I have in ether", "send everything". "Everything looks good", at 50 USDC, was all 1,500 of them.
    rf"\b(?:all|half|most|max(?:imum)?) (?:(?:of )?(?:my|the) (?:\w+ )?(?:{_ANY}|coins?|crypto)|(?:{_ANY}))\b|\b(?:everything|all)(?: that)? (?:i have|i've got|i own)\b(?! (?:is|to|here|ready)\b)|"
    rf"\b(?:sell|send|swap|convert|exchange|trade|transfer|move|cash out|use|make it) (?:(?:me|him|her|them|just|only) )*{_THE_LOT}(?: of (?:it|them|that|those))?(?=\W*$|\W+(?:to|into|for|in|please|now|then|and)\b)", re.IGNORECASE
)
_ONLY_A_SHARE = re.compile(  # When he has asked how much.
    rf"\W*(?:(?:just|only|about|well|um+|uh+|ok|okay|yes|yeah|no|let's do|let's say|i'd say)\W+)*{_THE_LOT}(?:(?: of)? (?:it|them|that|those|i have|i've got|that i have))?(?:\W+(?:please|then|now|instead))*\W*", re.IGNORECASE
)
_PART_OF_MINE = re.compile(  # "A third of my ether", "ten percent of my USDC", "every bit of my bitcoin".
    rf"\b(?:(?P<many>an?|one|two|three) )?(?P<part>quarter|third|fifth|tenth)s? of (?:my|the|all my) (?:\w+ )?(?:{_ANY}|coins?|crypto)\b|(?<![\w.])(?P<percent>\d+(?:\.\d+)?|(?:{_NUMBER}[\s-]+)*{_NUMBER}) ?(?:%|percent) of (?:my|the|all my) (?:\w+ )?(?:{_ANY}|coins?|crypto)\b|"
    rf"\b(?:every (?:last |single )?(?:bit|one)|the (?:whole )?lot|the whole (?:amount|thing)) of (?:my|the) (?:\w+ )?(?:{_ANY}|coins?|crypto)\b", re.IGNORECASE
)
_OF_SO_MANY = re.compile(  # "Half of my 1.2 ether", "0.2 of my 1.2 ether": 1.2 is what they hold.
    rf"\b((?:(?:half|quarter|third|fifth|tenth|percent)s?(?: of)?|(?:{_NUMBER}|[\d.,]+%?|some|most|part|a (?:part|bit|little)) of) (?:my|the) )(?:\d[\d,]*(?:\.\d+)?|(?:{_NUMBER}[\s-]+)*{_NUMBER}) (?=(?:{_ANY})\b)", re.IGNORECASE
)
_SELLS = re.compile(r"\b(?:sell\w*|sold|cash(?:ing)? (?:out|in|it)|liquidate|off-?load|get(?:ting)? rid of|dump(?:ing)?|unload)\b", re.IGNORECASE)
_DOLLARS_FOR_MINE = re.compile(rf"(?:\$\s?\d[\d,.]*|\b(?:dollars?|bucks|cash))\b[^.?!]{{0,12}}\b(?:from|out of|for|off) (?:(?:some|a bit) of )?my (?:\w+ )?(?:{_ANY})\b", re.IGNORECASE)  # "300 dollars from my ether".
_GETS_SOME = re.compile(  # "Get me 100 dollars of ether." "Put 300 dollars into bitcoin." "Two grand of bitcoin, please."
    rf"\b(?:(?:get|grab|give) (?:me|us)|pick up|grab|i'll (?:take|have|get)|i(?:'d| would) (?:like|love|want)|i (?:want|need|wanna)|we (?:want|need)|can i (?:get|have))\b\W+(?:(?:about|some|another|like|around|just|only|to (?:get|have))\W+)*"
    rf"(?:\$|\d|{_NUMBER}\b|{_ANY}\b)|\b(?:put|spend|place|stick|throw|park)\b[^.?!]*\b(?:in|into|on|to|towards?)\b|\bplease\b", re.IGNORECASE
)
_FOR_A_PERSON = re.compile(r"\b(?:to|for) (?:(?-i:[A-Z][a-z])|(?:my|our|his|her|him|them|somebody|someone)\b)", re.IGNORECASE)
_BUYS = re.compile(r"\b(?:buy\w*|invest\w*|purchas\w*|stack)\b", re.IGNORECASE)
_TURNS = re.compile(r"\b(?:swap\w*|convert\w*|exchang\w*|trad(?:e|ing)|change|turn|switch)\b(?! rate)", re.IGNORECASE)
_SENDS = re.compile(r"\b(?:send\w*|transfer\w*|pay|wire|give(?! (?:me|us)\b)|move)\b", re.IGNORECASE)
_SMALL = rf"(?:over|it|in|exchange|some|my|the|buy|get|purchase|more|an?|half|all|of|and|then|worth|dollars?|\$?\d[\d,.]*|{_NUMBER})"
_BETWEEN_TWO = re.compile(rf"\W*(?:{_SMALL}\W+)*+(?P<how>into|to|for|with|using|out of|from|on)\W+(?:{_SMALL}\W+)*+", re.IGNORECASE)
_VERB = re.compile(r"\b(buy|get|grab|pick up|purchase|want|need|like|take|pay|use|using|spend|put|move|turn|swap|trade|sell|change|exchange|convert|send|transfer)\b", re.IGNORECASE)
_FOR = re.compile(r"\b(?:into|to|for|in)\b", re.IGNORECASE)
_AGREES = re.compile(r"\b(?:y(?:es+|eah|ep|up)|sure|absolutely|definitely|of course|go ahead|go for it|correct|right|agreed?|(?:i )?confirm(?:ed)?|proceed|please do|(?:do|swap|buy|sell|convert|exchange|trade) (?:it|that))\b", re.IGNORECASE)


def without_the_refused(text: str) -> str:
    """"Not USDT, dollars" is about dollars."""
    text = re.sub(
        rf"\b(?:not|no|instead of|rather than|don't (?:want|need)|do not (?:want|need)) (?:to (?:send|use) )?(?:the |any |my )?(?:{_ANY}|crypto|coins?)\b",
        " ", (text or "").replace("\u2019", "'"), flags=re.IGNORECASE,
    )
    return re.sub(rf"\bi(?:'ve got| have| have got) (?:some |a little |a lot of )?(?:{_ANY}|crypto|coins?),? but\b", " ", text, flags=re.IGNORECASE)


_TO_DOLLARS = re.compile(
    r"\b(?:switch|change|back) (?:it |that |this )?(?:in)?to (?:us )?dollars\b|\bdollars (?:instead|rather)\b|\bmeant (?:to send )?(?:in |us )?dollars\b|"
    r"\b(?:regular|real|actual|plain|normal) dollars\b|\b(?:wants?|prefers?|needs?|in|as) cash\b|\bcash instead\b|"
    r"^\W*(?:(?:no|actually|wait|sorry|just|make it|send it|i (?:want|said|mean))\W+)*(?:in |use )?(?:us )?dollars\W*(?:please\W*)?$",
    re.IGNORECASE,
)
_SO_MANY_DOLLARS = re.compile(rf"\$?(?:\d[\d,.]*|(?:{_NUMBER}[\s-]+)*{_NUMBER})\s*(?:dollars?|bucks|usd)\b", re.IGNORECASE)
_COIN_NO_DOLLARS = re.compile(rf"\b(?:{_ANY})\b.*\b(?:no|wait|actually|sorry|i meant?)\W+(?:in |us |regular )*dollars\W*$", re.IGNORECASE)  # "50 USDT, no, dollars."
_THE_DOLLARS = re.compile(  # "Go ahead and send the 50 dollars" goes on with what he read out.
    rf"\bgo ahead\b|\b(?:the|that|those|my) \$?(?:\d[\d,.]*|(?:{_NUMBER}[\s-]+)*{_NUMBER}) ?(?:dollars?|bucks|usd)?\b", re.IGNORECASE
)
_HOW_MUCH = re.compile(r"\bhow (?:much|many)\b|\bamount\b", re.IGNORECASE)


def _last_question(line: str) -> str:
    return (re.findall(r"[^.?!]*\?", line or "") or [""])[-1]


def said_dollars_after_all(text: str) -> bool:
    """"50 USDT, no, dollars.\""""
    return bool(_COIN_NO_DOLLARS.search(text or ""))


def to_dollars(text: str) -> bool:
    """Dollars in the place of the coins, not only an amount in dollars: "60 dollars instead" is that much of the coin."""
    text = re.sub(r"\b(?:pick|get|collect|receive)\w*\b[^.?!]*\bin cash\b", " ", (text or "").replace("\u2019", "'"), flags=re.IGNORECASE)  # "Can she pick it up in cash?"
    bare = without_the_refused(text)
    return bool(said_dollars_after_all(text) or _TO_DOLLARS.search(_SO_MANY_DOLLARS.sub(" ", bare)) or bare != text and DOLLARS.search(bare) and not talk(bare))


def dollar_send(text: str, at_work: bool = False, line: str = "", country: str = "", swapping: bool = False) -> bool:
    """They ask to send dollars. `at_work`: coins are being sent, so "50 dollars", to his "How much?", is only what they're worth.
    `country`: one we send to, so "send 250 to Panama" is about dollars. Coins go to a person, wherever they are.
    `swapping`: nobody is sent anything, so only asking for that makes a transfer of it."""
    bare = without_the_refused(text)
    if said_dollars_after_all(text) and not swapping:
        return True
    named = DOLLARS.search(bare) or country and _SENDS.search(bare) and extract_numbers(bare)
    if not named or talk(bare) or re.search(r"\b(?:worth|fees?|costs?|buy|sell)\b|\bof (?:it|that|them|those)\b", bare, re.IGNORECASE):
        return False
    if at_work and not country and not to_dollars(text) and _AGREES.match(bare.lstrip()) and any(f"worth {dollars(value)}," in line for value in extract_money(bare)):
        return False  # "Yes, send 300 dollars", to 0.003 bitcoin, worth $300.
    asks = bool(country or _SENDS.search(bare))
    if not at_work:
        return True
    if swapping:
        return asks
    if not country and (_THE_DOLLARS.search(bare) or "?" in bare and re.search(r"\balso\b|\btoo\b", bare, re.IGNORECASE)):
        return False
    return to_dollars(text) or asks and not _HOW_MUCH.search(_last_question(line))


def asked_for(text: str, line: str = "") -> bool:
    """They ask for coins, or say yes to them. "What's bitcoin worth?" doesn't."""
    if talk(without_the_refused(text)):
        return not ("?" in text and (PRICE.search(text) or ADVICE.search(text)) or PHRASE.search(text))
    return bool(re.match(r"\W*(?:yes|yeah|yep|yup|sure|ok|okay|please)\b", text, re.IGNORECASE)) and talk(_last_question(line))


def which(text: str) -> list[str]:
    """The coins a text names, in order."""
    found = []
    for match in COIN.finditer(text or ""):
        found += [coin for coin, words in _WORDS.items() if re.fullmatch(words, match.group(0), re.IGNORECASE)][:1]
    return found


def rounded(coin: str, amount: float) -> float:
    return round(float(amount), COINS[coin]["places"])


def figure(coin: str, amount: float) -> str:
    """1,500 and 0.0025: no zeros that say nothing."""
    text = f"{rounded(coin, amount):,.{COINS[coin]['places']}f}"
    return text.rstrip("0").rstrip(".") if coin not in DOLLAR_COINS else text.removesuffix(".00")


def as_amount(value: Any) -> float | None:
    """A number of coins from a tool call: finite and more than zero."""
    try:
        number = float(str(value).replace(",", ""))
    except ValueError:
        return None
    return number if 0 < number < 1e9 else None


def named(coin: str, amount: float) -> str:
    return f"{figure(coin, amount)} {NAMES[coin]}"


def dollars(amount: float) -> str:
    return f"${amount:,.2f}".removesuffix(".00")


def list_of(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}" if parts else ""


def balance_line(balances: dict[str, float], only: str = "") -> str:
    held = [dollars(balances["USD"]) if coin == "USD" else named(coin, balances.get(coin, 0)) for coin in ([only] if only else ["USD", *COINS])]
    return f"You have {list_of(held)}."


def price(coin: str) -> float:
    """What one is worth now, by the same prices that a quote is made with."""
    from app.ticker import get_ticker

    return float(get_ticker().quotes(coin)[coin]["mid"])


def near_the_price(value: float, coin: str) -> bool:
    now = price(coin)
    return abs(value - now) <= max(0.01, now / 100)  # It moves while he speaks.


def price_line(coin: str) -> str:
    """He once said that bitcoin is $100,000, and then quoted it at what the market had."""
    name, now = NAMES[coin], price(coin)
    return f"{name[0].upper() + name[1:]} is about {dollars(round(now) if now >= 100 else round(now, 2))} at this desk. The quote has the exact price."


def plain(text: str) -> str:
    """"Zero point zero five bitcoin", "half a bitcoin" and ".05 btc", all with the number in digits."""

    def point(match: re.Match[str]) -> str:
        whole, digits = match.group(1), ""
        said = re.split(r"[\s-]+", match.group(2).strip().lower())
        for at, word in enumerate(said):
            if word in _TENS:
                digits += _TENS[word] + ("" if said[at + 1 : at + 2] and _ONES.get(said[at + 1], "0") != "0" else "0")
            else:
                digits += _ONES.get(word, word)
        numbers = extract_numbers(whole) if whole else [0]
        return f"{numbers[0] if numbers else 0:g}.{digits}"

    text = (text or "").replace("\u2019", "'")
    text = _OF_SO_MANY.sub(r"\1", _POINT.sub(point, text))
    text = _MANY_OF.sub(lambda m: f"{m.group(1)} dollars of " if (extract_numbers(m.group(1)) or [0])[-1] >= 10 else m.group(0), text)
    text = re.sub(rf"(?<![\w$])(\d[\d,]*(?:\.\d+)?|(?:{_NUMBER}[\s-]+)*{_NUMBER}) worth (?=of\b)", r"\1 dollars worth ", text, flags=re.IGNORECASE)
    text = re.sub(rf"\b(\w+) and a half (?={_ANY}\b)", lambda m: f"{(extract_numbers(m.group(1)) or [0])[0] + 0.5:g} ", text, flags=re.IGNORECASE)
    for said, digits in _PARTS:
        text = re.sub(said, digits, text, flags=re.IGNORECASE)
    text = re.sub(
        rf"\b((?:(?:{_NUMBER}|million)[\s-]+)+)(?=(?:sats?|satoshis?)\b)", lambda m: f"{(extract_numbers(m.group(1)) or [0])[0]:.0f} ", text, flags=re.IGNORECASE
    )
    text = re.sub(r"(?<![\w.,])\.(\d+)", r"0.\1", text)
    text = re.sub(r"(?<![\w.,])0,(\d+)\b", r"0.\1", text)
    text = _COIN_FIRST.sub(_amount_first, text)
    return re.sub(
        r"(\d[\d,]*)( ?k)? ?(?:sats?|satoshis?)\b", lambda m: f"{int(m.group(1).replace(',', '')) * (1000 if m.group(2) else 1) / 1e8:.8f}".rstrip("0").rstrip(".") + " bitcoin", text, flags=re.I
    )


_COIN_FIRST = re.compile(rf"(?<![\d.,] )(?<!of )(?<!\bis )\b({_ANY}) (\d[\d,]*(?:\.\d+)?)\b(?![.:]\d)(?!\s*(?:{_ANY}|dollars?|bucks|usd|%|percent|million|thousand|hundred|minutes?|times?|and\b)\b)(?=\W*(?:$|\b(?:to|for|please|from|into|now)\b))", re.IGNORECASE)  # "Send BTC 0.01 to Maria."


def _amount_first(match: re.Match[str]) -> str:
    coin = which(match[1])[0]
    many = coin not in DOLLAR_COINS and float(match[2].replace(",", "")) >= LEAST_COIN_USD
    return f"{match[2]} dollars of {match[1]}" if many else f"{match[2]} {match[1]}"  # Nobody has a hundred bitcoin.


_COUNTED = re.compile(rf"(\$\s?)?\b(\d[\d,]*(?:\.\d+)?)( ?k)?\s*(?:of (?:my |the )?)?({_ANY})\b|\b((?:{_NUMBER}[\s-]+)+)(?:of (?:my |the )?)?({_ANY})\b(?! (?:contacts?|address(?:es)?)\b)", re.IGNORECASE)


def counted(text: str) -> list[tuple[str, float, int, int]]:
    """Every "0.0025 bitcoin" in a text: the coin, how much, and where it stands."""
    found = []
    for match in _COUNTED.finditer(text):
        if match.group(1):
            continue  # "$250 bitcoin" is dollars.
        coin = (which(match.group(4) or match.group(6)) or [""])[0]
        values = [float(match.group(2).replace(",", "")) * (1000 if match.group(3) else 1)] if match.group(2) else extract_numbers(match.group(5))
        if coin and values:
            found.append((coin, values[-1], match.start(), match.end()))
    return found


@dataclass
class Said:
    """What one thing the caller said tells about coins."""

    action: str = ""
    coins: list[str] = field(default_factory=list)
    amount: float | None = None  # In the coin.
    usd: float | None = None
    share: float = 0.0  # "All my bitcoin" is 1, "half of it" is 0.5.
    two_coins: bool = False  # One coin for another.
    give: str = ""  # Which of the two goes out, when it isn't the first one they named: "buy ether with 100 USDC".
    other: bool = False  # A coin we don't have.
    rest: str = ""  # The words without the amounts.

    @property
    def about_coins(self) -> bool:
        return bool(self.coins or self.other)


def talk(text: str) -> bool:
    """Coins are what this is about. "Change" and "convert" alone aren't enough: people say them of pesos."""
    return bool(COIN.search(text) or _OTHERS.search(text) or _GENERIC.search(text) or _SWAP.search(text))


_MEND = re.compile(
    r"[\s,.;-]*\b(?:no|wait|actually|sorry|hold on|i mean|i meant|or rather|make (?:it|that)|change (?:it |that )?to|but change(?: it)? to|(?:let's|let us) (?:say|do))\b[\s,.;-]*",
    re.IGNORECASE,
)
_AMOUNT = re.compile(rf"\$?\s?\b(?:\d[\d,]*(?:\.\d+)?k?|(?:(?!and\b){_NUMBER}[\s-]+)(?:{_NUMBER}[\s-]+)*)(?:(?:dollars?|bucks|usd)\b)?", re.IGNORECASE)


def _mended(text: str) -> str:
    """"Buy 300 USDC, wait, make it 500": the amount he ends on, in the place of the one he took back."""
    parts = _MEND.split(text)
    head, tail = " ".join(parts[:-1]), parts[-1]
    numbers = extract_numbers(tail)
    if len(parts) < 2 or not numbers or not (counted(head) or extract_numbers(head)):
        return text
    unit = ""
    if not (which(tail) or DOLLARS.search(tail)):
        before = counted(head)
        unit = f"{numbers[-1]:.8f}".rstrip("0").rstrip(".") + " " + (NAMES[before[-1][0]] if before and not DOLLARS.search(head) else "dollars")
        tail = _AMOUNT.sub(" ", tail + " ")
    for _, _, start, end in reversed(counted(head)):
        head = head[:start] + " " + head[end:]
    return " ".join(f"{_AMOUNT.sub(' ', head + ' ')} {unit} {tail}".split())


_ANOTHER_AMOUNT = re.compile(  # Not "you said the fee is 2.10?"
    r"\b(?:make|only|just|actually|instead|no|wait|sorry|change|rather|want|say|meant|send|swap|buy|sell|i (?:said|mean)|(?:it|that|this|the amount) should be|let's do|(?:what|how) about(?! (?:the|your)\b))\b|"
    r"\bnot \$?\d|^\W*\$?\d[\d,]*(?:\.\d+)?\W*$", re.IGNORECASE  # "Not 0.1, 0.2." "Point two."
)


def read(text: str, at_work: bool = False, bare: bool = False) -> Said:
    """`at_work`: a coin is being sent or swapped already. `bare`: he asked how much, so a number alone is an answer."""
    text = _mended(plain(text))
    said = Said(coins=which(text), other=bool(_OTHERS.search(text)))
    said.action, said.two_coins = _action(text, at_work)
    if said.two_coins and (ways := _both_ways(text, at_work)):
        said.give = ways[0]
    rest = text
    for coin, amount, start, end in reversed(counted(text)):
        said.amount = amount
        rest = rest[:start] + " " * (end - start) + rest[end:]
    money = extract_money(re.sub(r"\bgrand\b", "thousand dollars", re.sub(r"\$(\d+(?:\.\d+)?)k\b", lambda m: f"${float(m.group(1)) * 1000:g}", rest, flags=re.I), flags=re.I))
    if money:
        said.usd = money[-1]
    if said.amount is None and said.usd is None:
        share = _SHARE.search(rest) or bare and _ONLY_A_SHARE.fullmatch(rest)
        if part := _PART_OF_MINE.search(rest):
            said.share = _how_large(part)
        elif share and (said.coins or at_work):
            said.share = 0.5 if "half" in share[0].lower() else 1.0
        elif bare or at_work:
            numbers = extract_numbers(re.sub(r"\b(?:no|that|this|another|the|which|yes) one\b|\b(?:not|instead of|rather than) \$?\d[\d,]*(?:\.\d+)?", " ", hearing.without_asides(rest), flags=re.IGNORECASE))
            if numbers and (bare or _ANOTHER_AMOUNT.search(rest)):
                said.usd, said.amount = (None, numbers[-1]) if 0 < numbers[-1] < 1 else (numbers[-1], None)
    said.rest = rest
    return said


def _how_large(part: re.Match[str]) -> float:
    if part["part"]:
        return min(1.0, _ONE_OF[part["part"].lower()] * {"two": 2, "three": 3}.get((part["many"] or "").lower(), 1))
    return min(1.0, (extract_numbers(part["percent"]) or [100.0])[0] / 100) if part["percent"] else 1.0


def _both_ways(text: str, at_work: bool) -> tuple[str, str] | None:
    """The coin that goes out and the one that comes in: "buy ether with 100 USDC", "move 200 USDC over to bitcoin"."""
    first = COIN.search(text)
    second = next((other for other in COIN.finditer(text, first.end()) if which(other[0]) != which(first[0])), None) if first else None
    how = _BETWEEN_TWO.fullmatch(text[first.end() : second.start()]) if first and second else None
    if not (first and second and how) or re.match(r"\W*(?:what|how|which|is|are|why|does|do)\b", text, re.IGNORECASE):
        return None
    verbs = [verb.lower() for verb in _VERB.findall(text[: first.start()])]
    verb, word = verbs[-1] if verbs else "", how["how"].lower()
    if at_work and verb not in ("buy", "sell", "swap", "trade", "use", "using", "convert", "exchange", "spend", "pay") or word == "on" and verb not in ("spend", "put", "use"):
        return None
    one, other = which(first[0])[0], which(second[0])[0]
    turned = word in ("with", "using", "out of", "from") or word == "for" and verb in ("buy", "get", "grab", "pick up", "purchase", "want", "need", "like", "take")
    return (other, one) if turned else (one, other)


def _action(text: str, at_work: bool) -> tuple[str, bool]:
    if _both_ways(text, at_work):
        return "", True
    turned = _TURNS.search(text)
    if turned and not (at_work and turned.group(0).lower() in {"change", "turn", "switch"}):
        after = text[turned.end() :]
        cut = _FOR.search(after)
        left, right = (after[: cut.start()], after[cut.end() :]) if cut else (after, "")
        give, get = which(left), which(right)
        if give and get and give[0] != get[0]:
            return "", True
        if get and not give:
            return BUY, False
        if give:
            return SELL, False
        if DOLLARS.search(left) and not right:
            return BUY, False
        if DOLLARS.search(right) and not DOLLARS.search(left):
            return SELL, False
    named = not at_work and len(set(which(text))) == 1
    if named and _DOLLARS_FOR_MINE.search(text) and not _SENDS.search(text):
        return SELL, False  # "I need 300 dollars from my ether."
    if named and _GETS_SOME.search(text) and not (_SENDS.search(text) or _SELLS.search(text) or _FOR_A_PERSON.search(text)) and (counted(text) or extract_money(text)):
        return BUY, False
    if not at_work and which(text) and re.search(r"\b(?:for|with)\b[^.?!]*(?:\$|\b(?:dollars?|bucks|usd)\b)", text, re.IGNORECASE) and not (_SENDS.search(text) or _SELLS.search(text)):
        return BUY, False  # "Ether for 100 bucks."
    if _SELLS.search(text):
        return SELL, False
    if _BUYS.search(text) and not re.match(r"\W*(?:please |can you |could you |i want to |i need to |i'd like to )?(?:send|pay|wire|transfer)\b", text, re.IGNORECASE):
        return (SELL if re.search(r"\bbuy (?:back )?(?:some |us |my )?(?:dollars|cash|usd)\b", text, re.IGNORECASE) else BUY), False
    if _SENDS.search(text) and not re.search(r"\b(?:don't|do not|never) send\b", text, re.IGNORECASE):
        return SEND, False
    return "", False


# Networks by what a caller calls them. Some are real networks we don't send on, named so that "send it on Polygon" gets a
# plain no instead of being missed.
_NETS = {
    "Ethereum": r"ethereum(?: main ?net)?|main ?net|layer one|erc[ -]?20",
    "Arbitrum": r"arbitrum(?: one)?|arb ?one",
    "Base": r"base(?! (?:rate|price|fee|amount|pay|salary|currency))",
    "Solana": r"solana",
    "Bitcoin": r"bitcoin(?: main ?net)?",
    "Polygon": r"polygon|matic",
    "Optimism": r"optimism",
    "Tron": r"tron|trc[ -]?20",
    "BNB Chain": r"bnb(?: smart)? chain|bsc|bep[ -]?20|binance(?: smart)? chain",
    "Lightning": r"lightning",
    "Avalanche": r"avalanche",
    "Aurora": r"aurora",
}
_ONLY_NETS = {net: words for net, words in _NETS.items() if net not in ("Bitcoin", "Ethereum")}  # Those two are coins as well.


def without_the_network(text: str, line: str) -> str:
    """"OK, Solana then", when he has just spoken of the Solana network: it's no coin that he doesn't handle."""
    for net, words in _ONLY_NETS.items():
        if f"{net} network" in line:
            text = re.sub(rf"\b(?:{words})\b(?: network)?", " ", text, flags=re.IGNORECASE)
    return text


_NET_ANY = "|".join(f"(?:{words})" for words in _NETS.values())
_NET_NAMED = re.compile(
    rf"\b(?:on|over|via|through|across) (?:the )?({_NET_ANY})(?: (?:network|chain|block ?chain))?\b|\b({_NET_ANY}) (?:network|chain|block ?chain)\b"
    r"|\b((?:trc|erc|bep)[ -]?20)\b",
    re.IGNORECASE,
)
_NOT_THERE = re.compile(r"\b(?:not|don't|never|instead of|rather than)\b[^,.;!?]{0,20}$", re.IGNORECASE)


def network_named(turns: list[str]) -> str:
    """The network the caller last asked to send on, by our name for it, or nothing."""
    found = ""
    for turn in turns:
        turn = (turn or "").replace("\u2019", "'")
        for match in _NET_NAMED.finditer(turn):
            if _NOT_THERE.search(turn[: match.start()]):
                continue
            said = match.group(1) or match.group(2) or match.group(3)
            found = next((name for name, words in _NETS.items() if re.fullmatch(words, said, re.IGNORECASE)), found)
    return found


def off_network(text: str, known: bool = False) -> str:
    """The turn without the network in it: "USDC on Ethereum" is no ether. "100 dollars on bitcoin" names only a coin, so
    it stays, unless which coin it is was `known` already."""
    rest = _NET_NAMED.sub(" ", text)
    return rest if known or COIN.search(rest) or re.search(r"\b(?:network|chain|block ?chain)\b", text, re.IGNORECASE) else text


def yes_on(turn: str, network: str) -> str:
    """"Yes, on Solana", to a read-back on Solana, without the network, which the rule for a yes doesn't know."""
    return off_network(turn, True) if network and network_named([turn]) == network else turn


def networks_taken(person: dict[str, Any], coin: str) -> tuple[str, ...]:
    """The networks a contact's saved address for this coin can take. Without a record, every one the coin goes on."""
    return tuple((person.get("networks") or {}).get(coin) or (net["name"] for net in COINS[coin]["networks"]))


def or_list(parts: list[str] | tuple[str, ...]) -> str:
    return list_of(list(parts)).replace(" and ", " or ")


def contact(said: str, contacts: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The saved contact a name means: "maria", "Maria Gonzales", "Pria"."""
    words = [word for word in re.findall(r"[^\W\d_]+", (said or "").lower()) if len(word) > 1]
    best: tuple[float, dict[str, Any] | None] = (0.0, None)
    for person in contacts:
        name = person["name"].lower().split()
        like = [max((SequenceMatcher(None, word, part).ratio() for word in words), default=0) for part in name]
        if not words or like[0] < 0.78:
            continue
        if len(words) > 1 and like[-1] < 0.7:
            continue  # Maria Lopez isn't Maria Gonzalez.
        best = max(best, (sum(like), person), key=lambda found: found[0])
    return best[1]


def _same(coin: str, one: float, other: float) -> bool:
    return rounded(coin, one) == rounded(coin, other)


def made_up_address() -> str:
    """The end of a wallet address nobody has. Only the end exists, so nobody can send real coins to it."""
    return "".join(secrets.choice("23456789abcdefghjkmnpqrstuvwxyz") for _ in range(4))


def saved_for(coin: str, contacts: list[dict[str, Any]]) -> list[str]:
    return [person["name"] for person in contacts if coin in person["coins"]]


def _turned_round(text: str, kind: str) -> bool:
    """"Sell it", to a read-back that buys. A bare "send it" is a yes to either."""
    action = _action(text, True)[0]
    if kind == SWAP:
        return action == SELL  # The coin that goes out was taken from the words, so this names the other one first.
    return bool(action) and action != kind and not (action == SEND and kind != SEND)


def yes_words(turn: str, kind: str, coin: str, amount: float, give: tuple[str, float] | None = None) -> str:
    """A yes to this coin, in the words the rule for dollars knows. One that names another coin or amount stays as it was.
    `give` is the coin that goes out, when one coin is swapped for another."""
    text = plain(turn)
    if not _AGREES.search(text) and (which(text) or kind != SEND and _SENDS.search(text)):
        return f"{text} instead"  # "Sell my ether", when he read out half of it. "Send money", when nothing is sent.
    if give:
        text = _without(text, *give)
    if kind == SEND and DOLLARS.search(text) and coin not in which(text):
        return f"{turn} instead"  # "Yes to the dollars", when he read out coins.
    if _turned_round(text, kind):
        return turn
    for said, value, start, end in reversed(counted(text)):
        if said == coin and not _same(coin, value, amount):
            return f"{turn} instead"  # "Yes, 1000 bitcoin", to the 0.01 that is worth $1,000.
        if said == coin:
            text = text[:start] + " " + text[end:]
    if set(which(text)) == {coin}:
        text = re.sub(rf"(?:\b(?:to|for|of|into|in|as|with)\s+)?(?:\b(?:my|the|some)\s+)?\b(?:{_ANY})\b(?: address)?", " ", text, flags=re.IGNORECASE)
    if kind == SEND:
        return text
    text = re.sub(r"\b(?:do|make|confirm) the (?:swap|trade|exchange)\b|\b(?:swap|convert|exchange|trade|buy|sell) (?:it|that)\b", "do it", text, flags=re.I)
    return re.sub(r"\b(?:swap|buy|sell|convert)\b", "send", text, flags=re.IGNORECASE)


def sale_figures(worth: float, fee: float) -> list[float]:
    """What people say back of a sale he has read out: $250, $1.25, $248.75, or $251.25 with the fee on top. Many leave out the cents."""
    return [figure for amount in (worth, fee, worth - fee, worth + fee) for figure in (round(amount, 2), math.floor(amount), math.ceil(amount))]


def yes_amounts(turn: str, kind: str, usd: float, fee: float) -> tuple[float, ...]:
    """The dollars that a yes may name. "Yes, 995 dollars" agrees to $1,000 less the fee. "Yes, 995 bitcoin" is another amount to sell."""
    return (usd, round(usd - fee, 2)) if kind == SELL and not which(turn) else (usd,)


def _without(text: str, coin: str, amount: float) -> str:
    for said, value, start, end in reversed(counted(text)):
        if said == coin and _same(coin, value, amount):
            text = text[:start] + " " + text[end:]
    if any(said == coin for said, *_ in counted(text)):
        return text
    return re.sub(rf"(?:\b(?:my|the|some)\s+)?\b(?:{_WORDS[coin]})\b", " ", text, flags=re.IGNORECASE)


def another(turn: str, kind: str, coin: str, amount: float, give: tuple[str, float] | None = None, fee: float = 0.0) -> bool:
    """The caller named another coin, another amount of this one, or the other way round."""
    text = plain(turn)
    if give:
        text = _without(text, *give)
    if "?" in text and not re.search(r"\b(?:can|could) (?:you|we|i)\b", text, re.IGNORECASE):
        return False
    if re.match(r"\W*(?:what|how|which|why|who|when|where|is|are|does|do)\b", text, re.IGNORECASE) and not re.search(
        r"\b(?:make|change|switch|instead|send|swap|buy|sell)\b", text, re.IGNORECASE
    ):
        return False  # "What is the bitcoin price" asks, and changes nothing.
    if any(name != coin for name in which(text)) or _turned_round(text, kind):
        return True
    if any(not _same(coin, value, amount) for name, value, _, _ in counted(text) if name == coin):
        return True
    small = [value for value in extract_numbers(text) if 0 < value < 1 and not (value == fee and value in extract_money(text))]  # "The fee is 25 cents, okay."
    return any(not _same(coin, value, amount) for value in small)
