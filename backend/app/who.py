"""Who the caller says they are. The money rules and the script both read it here, so they can't disagree.

Once a caller is verified, the account stays open for them and for nobody else. When they turn out to be another customer,
or somebody else has the phone now, the rules forget the first one, and he asks again.
"""

from __future__ import annotations

import re

from app.policy import caller_digit_stream, digits_misheard

CUST = re.compile(r"(?:\bcust(?:omer)?\b[^\d$]{0,30}?|\bc[\s-]*)(\d{4})(?!\d)", re.IGNORECASE)
ID = re.compile(r"(?:\bcust(?:omer)?\b|\bc(?=[\s-]*\d)|\bid\b|\baccount\b)[^\d$]{0,30}?(\d{4})(?!\d)", re.IGNORECASE)
PHONE = re.compile(r"(?:\blastfour\b|\bphone\b|\bending\b|\bdigits\b)[^\d$]{0,30}?(\d{4})(?!\d)", re.IGNORECASE)
PAYMENT = re.compile(r"\bpay(?:ment)?(?: number)?[-\s#]*(\d{5})\b", re.IGNORECASE)
# "My phone is 917 555 4412", with all of its digits, and "4412 is my phone".
_WHOLE_PHONE = re.compile(r"(?<![\d$.,-])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?(\d{4})(?![\d.,]*\d)(?!\s*(?:dollars?|bucks|usd)\b)")
_NO_NUMBER_AFTER = r"(?![^.?!]{0,20}\d)"  # In "1004 phone 1188" the word goes with the second.
_PHONE_FIRST = re.compile(rf"(?<![\d$.,])(\d{{4}})(?=(?:'s| is| are|,)? (?:for )?(?:my |the )?(?:phone|lastfour|digits|cell|mobile)\b{_NO_NUMBER_AFTER})", re.IGNORECASE)
_ID_FIRST = re.compile(rf"(?<![\d$.,])(1\d{{3}})(?=(?:'s| is|,)? (?:for )?(?:my |the )?(?:customer|cust|id)\b{_NO_NUMBER_AFTER})", re.IGNORECASE)
LIKE_AN_ID = re.compile(r"10\d\d")  # As on the page: CUST-1001. It tells two unnamed numbers apart, and no more.
IN_PAIRS = re.compile(r"(?<![\d$.,:-])(\d{2})[\s:](\d{2})(?![\d.,:]\d|\d)(?!\s*(?:dollars?|bucks|usd|cents?|minutes|hundred)\b)", re.IGNORECASE)
ONLY_ID = re.compile(r"(?:\W|\d|\b(?:and|then|my|the|phone|lastfour|digits|number|is|it|it's|its|that|ends?|ending|in|with|no|uh|um|pin|code|of|last|four|are|cell|mobile)\b)*", re.I)

_DIGIT = (
    r"(?:zero|oh|o|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|double|\d)"
)
_SPOKEN_DIGITS = re.compile(rf"\b{_DIGIT}(?:[\s,-]+{_DIGIT}){{2,}}\b(?![\s-]*(?:hundred|thousand|dollars?|bucks|cents?))", re.IGNORECASE)
# "Take it from my account, 2500 dollars" names no customer.
_CUSTOMER = re.compile(
    r"(?:(?:\bcust(?:omer)?\b|\bid\b)[^\d$]{0,30}?|\bc[\s-]*(?=\d))(\d{4})(?!\d)(?!\s*(?:dollars?|bucks|usd[ct]?)\b)|"
    r"\baccount (?:number |id )?(?:is )?(\d{4})(?!\d)(?!\s*(?:dollars?|bucks|usd[ct]?|to|in|for)\b)",
    re.IGNORECASE,
)
_THEIRS = re.compile(
    r"\b(?:i'm|im|i am|i meant|this is|it's|wrong|use|switch)\b|\bmy (?:(?:other|new|own|real|actual|correct|right|customer|account) )*(?:id|number|account|customer)\b",
    re.IGNORECASE,
)
_BOTH_NUMBERS = re.compile(r"\W*(1\d{3})\W+(?:and\W+)?\d{4}\W*")
_KIN = r"(?:wife|husband|partner|mom|mum|mother|dad|father|son|daughter|brother|sister|parents?|friend|boss|grandma|grandpa|aunt|uncle|cousin)"
_SOMEBODY_ELSE = re.compile(  # Not "it's a different person", which answers a question about who the money is for.
    r"\b(?:i'm|im|i am|you're (?:talking|speaking) (?:to|with)) (?:actually |really |in fact |now )*"
    r"(?:(?:someone|somebody) else|(?:a different|another|not the(?: same)?|not that) (?:customer|person|caller|account holder))\b|"
    r"\b(?:this is|it's) (?:actually |now )?(?:someone|somebody) else (?:now|here|speaking|on the (?:phone|line))\b|"
    r"\b(?:handed|passed|gave) (?:me|him|her|them|my \w+) the (?:phone|call)\b|"
    rf"\b(?:handing|passing|giving) (?:you|the phone|the call) (?:over )?to (?:my|him|her|them|somebody|someone)\b|"
    r"\b(?:isn't|isnt|is not|'s not|not) (?:really |actually )?my (?:own )?account\b|\baccount (?:isn't|is not|'s not) (?:really |actually )?(?:mine|my own)\b|"
    rf"\bon behalf of (?:my {_KIN}|another|somebody|someone|him|her|them)\b|"
    rf"\bmy {_KIN} (?:wants|would like|needs|is going) to (?:talk|speak)\b|\bhere(?:'s| is| comes) (?:my )?{_KIN}\b(?=\W*(?:$|now|to (?:talk|speak)|speaking|on the))|"
    rf"\b(?:i'll|i will|let me|i'm going to|i'm gonna) (?:just )?(?:put|get) (?:my {_KIN}|him|her|them) on\b|\bput(?:ting)? (?:my {_KIN}|him|her|them) on (?:the (?:phone|line))?\b|"
    rf"\b(?:talk|speak) to my {_KIN}\b(?=\W*(?:$|now|instead|please))|\bthis is (?:now )?(?:his|her|their|the caller's) {_KIN}\b|\b(?:it's|this is|the account is|that's) (?:actually )?my {_KIN}'s (?:account|id|card|number)\b",
    re.IGNORECASE,
)


def write_digits(text: str) -> str:
    """'one oh oh one' as 1001, and 'last four' out of the way of the four digits that follow it."""
    text = digits_misheard(re.sub(r"\blast[\s-]+(?:four|4)\b", "lastfour", text, flags=re.IGNORECASE))

    def digits(match: re.Match[str]) -> str:
        found = caller_digit_stream([match.group(0)])
        if len(found) in {10, 11}:
            return found  # A whole phone number.
        return " ".join(re.findall(r"\d{4}", found) if len(found) != 5 else [found]) if len(found) in {4, 5, 8} else match.group(0)

    text = re.sub(r"\bone thousand(?: and)? (?:one|two|three|four)\b(?!\s+(?:dollars?|bucks|hundred))", digits, text, flags=re.IGNORECASE)
    text = re.sub(r"\b(\d{4})(\d{4})\b", r"\1 \2", _SPOKEN_DIGITS.sub(digits, text))
    text = _WHOLE_PHONE.sub(r"lastfour \1", text)
    return _ID_FIRST.sub(r"customer \1", _PHONE_FIRST.sub(r"lastfour \1", text))


def another(text: str, customer: str) -> str:
    """What a verified caller's line says about an account that isn't theirs: "claims", they are somebody else now, "asks",
    they only ask about it, or nothing. `customer` is the number of the ID that was checked."""
    text = (text or "").replace("\u2019", "'")
    if _SOMEBODY_ELSE.search(text):
        return "claims"
    text = IN_PAIRS.sub(r"\1\2", write_digits(text)) if re.search(r"\b(?:id|cust(?:omer)?|phone)\b", text, re.IGNORECASE) else write_digits(text)
    named = _BOTH_NUMBERS.fullmatch(text) or not PAYMENT.search(text) and _CUSTOMER.search(text)
    if not named or customer in named.groups():
        return ""
    if ONLY_ID.fullmatch(re.sub(r"\b(?:cust(?:omer)?|id)\b", " ", text, flags=re.IGNORECASE)):
        return "claims"  # "Customer 1004.", and nothing about it: that is how people say who they are.
    both = len(re.findall(r"(?<![\d$.,])\d{4}(?!\d)", text)) > 1  # An ID and four digits.
    return "claims" if both or _THEIRS.search(text) or PHONE.search(text) else "asks"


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
