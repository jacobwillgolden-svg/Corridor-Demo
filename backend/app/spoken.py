"""How figures are read aloud."""

from __future__ import annotations

import re

_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen"
).split()
_TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()


def _words(number: int) -> str:
    if number < 20:
        return _SMALL[number]
    if number < 100:
        return _TENS[number // 10] + (f" {_SMALL[number % 10]}" if number % 10 else "")
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred")):
        if number >= size:
            rest = number % size
            return f"{_words(number // size)} {name}" + (f" {_words(rest)}" if rest else "")
    return str(number)


def _number(match: re.Match[str]) -> str:
    whole, part = match.group(1).replace(",", ""), match.group(2) or ""
    if len(whole) > 12 or len(whole) > 1 and whole[0] == "0":
        return " ".join(_SMALL[int(digit)] for digit in whole + part)
    return _words(int(whole)) + (" point " + " ".join(_SMALL[int(digit)] for digit in part) if part else "")


def _money(match: re.Match[str]) -> str:
    whole, cents = int(match.group(1).replace(",", "")), int((match.group(2) or "").ljust(2, "0")[:2])
    said = [f"{_words(whole)} dollar{'' if whole == 1 else 's'}"] if whole or not cents else []
    if cents:
        said.append(f"{_words(cents)} cent{'' if cents == 1 else 's'}")
    return " and ".join(said)


def in_words(text: str) -> str:
    """Every figure as words: "$2.40" is two dollars and forty cents, and PAY-24018 is said by digit. Gemini's voice
    once read a fee of "$0.25" as 25 dollars."""
    text = re.sub(r"\$\s?(\d(?:[\d,]*\d)?)(?:\.(\d+))?", _money, text)
    text = re.sub(r"\b(?:payment )?PAY[- ]?(\d+)\b", lambda m: f"payment {' '.join(m.group(1))}", text, flags=re.IGNORECASE)
    text = re.sub(r"\bCUST[- ]?(\d+)\b", lambda m: f"customer {' '.join(m.group(1))}", text)
    return re.sub(r"(\d(?:[\d,]*\d)?)(?:\.(\d+))?", _number, text)
