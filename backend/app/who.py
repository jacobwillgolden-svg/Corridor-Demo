"""Who the caller says they are. The money rules and the script both read it here, so they can't disagree.

Once a caller is verified, the account stays open for them and for nobody else. When they turn out to be another customer, by the
numbers they say here or by the words in `handover`, the rules forget the first one, and he asks again.
"""

from __future__ import annotations

import re

from app import hearing
from app.policy import caller_digit_stream, digits_misheard

CUST = re.compile(r"(?:\bcust(?:omer)?\b[^\d$]{0,30}?|\bc[\s-]*)(\d{4})(?!\d)", re.IGNORECASE)
ID = re.compile(r"(?:\bcust(?:omer)?\b|\bc(?=[\s-]*\d)|\bid\b|\baccount\b)[^\d$]{0,30}?(\d{4})(?!\d)", re.IGNORECASE)
PHONE = re.compile(r"(?:\blastfour\b|\b(?:tele)?phone\b|\bmobile\b|\bending\b|\bdigits\b)[^\d$]{0,30}?(\d{4})(?!\d)", re.IGNORECASE)
PAYMENT = re.compile(  # "PAY-24018", and "my reference number is 24018".
    r"\b(?:pay(?:ment)?(?: number)?|(?:payment|transfer|reference|tracking|confirmation)(?: (?:number|no\.?|reference|code|id)){1,2}(?:'s| is)?)[-\s#:]*(\d{5})\b(?!\s*(?:dollars?|bucks|usd)\b)", re.IGNORECASE
)
# "My phone is 917 555 4412", with all of its digits, and "4412 is my phone".
_WHOLE_PHONE = re.compile(r"(?<![\d$.,-])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?(\d{4})(?![\d.,]*\d)(?!\s*(?:dollars?|bucks|usd)\b)")
_LONG_PHONE = re.compile(r"(?<![\d$.,+-])(?:\+\d{1,3}|0\d{1,4})(?:[\s.-]?\(?\d{2,5}\)?){1,4}(?![\d.,]*\d)")  # "020 7946 4412", "+507 6123 4412".
_NO_NUMBER_AFTER = r"(?![^.?!]{0,20}\d)"  # In "1004 phone 1188" the word goes with the second.
_PHONE_FIRST = re.compile(rf"(?<![\d$.,])(\d{{4}})(?=(?:'s| is| are|,)? (?:for )?(?:my |the )?(?:phone|lastfour|digits|cell|mobile)\b{_NO_NUMBER_AFTER})", re.IGNORECASE)
_ID_FIRST = re.compile(rf"(?<![\d$.,])(1\d{{3}})(?=(?:'s| is|,)? (?:for )?(?:my |the )?(?:customer|cust|id)\b{_NO_NUMBER_AFTER})", re.IGNORECASE)
LIKE_AN_ID = re.compile(r"(?<![\d$.,])10\d\d(?![\d.,]*\d)")  # As on the page: CUST-1001. It tells two unnamed numbers apart, and no more.
IN_PAIRS = re.compile(r"(?<![\d$.,:-])(\d{2})[\s:](\d{2})(?![\d.,:]\d|\d)(?!\s*(?:dollars?|bucks|usd|cents?|minutes|hundred)\b)", re.IGNORECASE)
ONLY_ID = re.compile(r"(?:\W|\d|\b(?:and|then|my|the|phone|lastfour|digits|number|is|it|it's|its|that|ends?|ending|in|with|no|uh|um|pin|code|of|last|four|are|cell|mobile|love|dear|honey|darling|mate|sir|madam|ma'am|please|thanks|sorry|oh|here|you|go|so|there|okay|ok|yes)\b)*", re.I)

_DIGIT = (
    r"(?:zero|oh|o|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|double|\d)"
)
_SPOKEN_DIGITS = re.compile(  # Never cut between "ninety" and "nine".
    rf"\b{_DIGIT}(?:[\s,-]+{_DIGIT}){{2,}}\b(?![\s-]*(?:hundred|thousand|dollars?|bucks|cents?))(?!(?<=ty)[\s-]+(?:one|two|three|four|five|six|seven|eight|nine)\b)", re.IGNORECASE
)
# "Take it from my account, 2500 dollars" names no customer.
_CUSTOMER = re.compile(
    r"(?:(?:\bcust(?:omer)?\b|\bid\b)[^\d$]{0,30}?|\bc[\s-]*(?=\d))(?<!\bsince )(\d{4})(?!\d)(?!\s*(?:dollars?|bucks|usd[ct]?)\b)|"
    r"\baccount (?:number |id )?(?:is )?(\d{4})(?!\d)(?!\s*(?:dollars?|bucks|usd[ct]?|to|in|for)\b)",
    re.IGNORECASE,
)
_ABOUT_THEM = re.compile(  # A question about another customer, or money for one, and not "I'm customer 1004".
    r"\b(?:check|look(?:ing)? (?:up|at|into)|see|tell me|show me|about|does|did|has|how much (?:does|is in)|whose|who is|who's|is there|do you (?:have|know)|info\w*|details|send|sending|transfer|pay|wire|give|"
    r"move)\b[^.?!]{0,50}$", re.IGNORECASE
)
_I_AM_ONE = re.compile(r"\b(?:i'm|im|i am|i meant|i mean|this is|it's|mine|my|use|wrong|switch|open|log|sorry|actually|not)\b[^.?!]{0,30}$", re.IGNORECASE)
_I_AM_CUSTOMER = re.compile(r"\b(?:i'm|i am|im|this is|new|next|now) customer (?:number |id |no\.? )?([\w-]+)", re.IGNORECASE)
_BOTH_NUMBERS = re.compile(r"(?:(?<=(?i:cust)-)|(?<![\d$.,-]))(1\d{3})\W{1,4}(?:and\W+|phone\W+|lastfour\W+)?(\d{4})(?![\d,.]*\d)(?!\s*(?:dollars?|bucks|usd))")
_MINE_ENDS_IN = re.compile(r"\bmy (?:\w+ )?(?:number|phone|mobile|cell)\b[^.?!\d]{0,14}\bend(?:s|ing)(?: (?:in|with))? (\d{4})(?!\d)", re.IGNORECASE)
_BARE = re.compile(r"(?:\W|\b(?:sorry|oops|no|not|wait|now|and|so|ok|okay|please|it's|its|i'm|im|i am|mine|is|my|number|wrong|one|customer|cust|id|instead|here|the|for|use|actually|then|rather|than|do|we|let's|on|account|switch|to|open|change|try|log|in|as|me|make)\b)*", re.IGNORECASE)


def write_digits(text: str) -> str:
    """'one oh oh one' as 1001, and 'last four' out of the way of the four digits that follow it."""
    text = digits_misheard(re.sub(r"\blast[\s-]+(?:four|4)\b", "lastfour", text, flags=re.IGNORECASE))

    def digits(match: re.Match[str]) -> str:
        found = caller_digit_stream([match.group(0)])
        if len(found) in {10, 11}:
            return found  # A whole phone number.
        return " ".join(re.findall(r"\d{4}", found) if len(found) != 5 else [found]) if len(found) in {4, 5, 8} else match.group(0)

    text = re.sub(r"\bone thousand(?: and)? (?:one|two|three|four)\b(?!\s+(?:dollars?|bucks|hundred))", digits, text, flags=re.IGNORECASE)
    text = re.sub(r"\b(10\d\d)(\d{4})\b", r"\1 \2", _SPOKEN_DIGITS.sub(digits, text))  # Not the account number 12345678.
    text = _WHOLE_PHONE.sub(r"lastfour \1", _LONG_PHONE.sub(_last_four, text))
    return _ID_FIRST.sub(r"customer \1", _PHONE_FIRST.sub(r"lastfour \1", text))


def _last_four(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match[0])
    return f"lastfour {digits[-4:]}" if len(digits) > 8 else match[0]


def another(text: str, customer: str, phone: str = "", line: str = "") -> str:
    """What a verified caller's numbers say about an account that isn't theirs: "claims", they are that customer now, "asks", they only
    ask about it, or nothing. `customer` and `phone` are the numbers that were checked, `line` what he had just said."""
    text = hearing.without_account_numbers(PAYMENT.sub(lambda said: " " * len(said[0]), (text or "").replace("\u2019", "'")))
    text = IN_PAIRS.sub(r"\1\2", write_digits(text)) if re.search(r"\b(?:id|cust(?:omer)?|phone)\b", text, re.IGNORECASE) else write_digits(text)
    for both in _BOTH_NUMBERS.finditer(text):
        if (customer != both[1] or phone and both[2] != phone) and not _ABOUT_THEM.search(text[: both.start()]):
            return "claims"
    asks, whose = "", re.search(r"\bwho(?:'s| is)? (?:it|is it|this|for|should)\b|\bnames?\b", line, re.IGNORECASE)
    for named in _CUSTOMER.finditer(text):
        number, before = named[1] or named[2], text[: named.start()]
        if number == customer or named[2] and whose and re.search(r"[^\W\d_]{2}", before) and not LIKE_AN_ID.fullmatch(number):
            continue  # "Ravi Kumar, account 5678", when he asked who gets it.
        if _I_AM_ONE.search(before) or not _ABOUT_THEM.search(before) and "?" not in text[named.end() :][:3]:
            return "claims"  # "Customer 1004.", "customer 1004 here": that is how people say who they are.
        asks = "asks"
    if phone and (mine := _MINE_ENDS_IN.search(text)) and mine[1] != phone:
        return "claims"
    if phone and (theirs := PHONE.search(text)) and theirs[1] != phone and not re.search(r"\b(?:her|his|their|recipient's|\w+'s)\W+$", text[: theirs.start()], re.IGNORECASE):
        return "claims"
    how_much = re.search(r"\bhow much\b|\bamount\b|\bsend less\b|\bswap less\b", line, re.IGNORECASE)
    for alone in LIKE_AN_ID.finditer(text):  # "Mine is 1004." "Not 1001, 1004."
        if not how_much and alone[0] != customer and _BARE.fullmatch(f"{text[: alone.start()]} {text[alone.end() :]}".replace(customer, " ")):
            return "claims"
    if (numbered := _I_AM_CUSTOMER.search(text)) and numbered[1] != customer and re.search(r"\d", numbered[1]):
        return "claims"
    return asks


def starts_a_call(text: str) -> bool:
    """"Hello, what's my balance?", after he has said goodbye: he can't know who that is."""
    return bool(re.match(r"\W*(?:hi|hello|hey|hiya|good (?:morning|afternoon|evening|day))\b", text or "", re.IGNORECASE))


def says_an_amount(text: str) -> bool:
    """A number that isn't the ID or the phone's digits: "sorry, make it 250"."""
    from app.numbers import extract_numbers

    text = IN_PAIRS.sub(r"\1\2", write_digits(text or ""))
    if ONLY_ID.fullmatch(re.sub(r"\b(?:cust(?:omer)?|id)\b", " ", text, flags=re.IGNORECASE)):
        return False
    for number in (CUST, ID, PHONE):
        if found := number.search(text):
            text = text[: found.start(1)] + "    " + text[found.end(1) :]
    return bool(extract_numbers(text))
