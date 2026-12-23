from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation

MAX_USD = Decimal("100000.00")

_ONES = {
    "zero": 0,
    "oh": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_SCALES = {"hundred": 100, "thousand": 1000, "million": 1_000_000, "billion": 1_000_000_000}
_NUM_WORD = set(_ONES) | set(_TENS) | set(_SCALES) | {"and", "point"}

_DIGIT = re.compile(r"\$?\d{1,3}(?:,\d{3})+(?:\.\d+)?|\$?\d+(?:\.\d+)?")
_WORD = re.compile(r"[A-Za-z]+")
_IDISH = re.compile(r"\b(?:Q|PAY|PREP|TX|CUST)-[A-Z0-9]+\b", re.IGNORECASE)
_MONEY_WORD = (
    r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|"
    r"forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|and|point)"
)
_CURRENCY_WORD = (
    r"(?:dollars?|usd|bucks|balboas?|pab|pesos?|cop|naira|ngn|rupees?|inr)"
)
_CURRENCY_HINT = re.compile(
    rf"dollar|usd|\$|cent|buck|balboa|pab|peso|cop|naira|ngn|rupee|inr",
    re.IGNORECASE,
)
_DOLLAR_CENTS = re.compile(
    rf"""
    (?:
        \$?(?P<d1>\d+(?:\.\d+)?|\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?)
        |
        (?P<w1>(?:{_MONEY_WORD}[\s-]+)*{_MONEY_WORD})
    )
    \s*(?:{_CURRENCY_WORD})?
    (?:
        \s+and\s+
        (?:
            (?P<d2>\d{{1,2}})
            |
            (?P<w2>(?:{_MONEY_WORD}[\s-]+)*{_MONEY_WORD})
        )
        \s*cents?
        |
        (?:(?<=dollars)|(?<=dollar))\s+  # "Two dollars forty."
        (?P<w3>(?:ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|
        sixty|seventy|eighty|ninety)(?:[\s-](?:one|two|three|four|five|six|seven|eight|nine))?)\b
        (?!\s*(?:{_CURRENCY_WORD}|cents?|percent|minutes?|hours?|seconds?|hundred|thousand)\b)
    )?
    """,
    re.IGNORECASE | re.VERBOSE,
)
_CENTS_ONLY = re.compile(
    rf"(?:(?P<d>\d{{1,2}})|(?P<w>(?:{_MONEY_WORD}[\s-]+)*{_MONEY_WORD}))\s*cents?",
    re.IGNORECASE,
)
_TWO_FIFTY = re.compile(
    rf"\b(one|two|three|four|five|six|seven|eight|nine)\s+"
    rf"(ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|"
    rf"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\s+{_CURRENCY_WORD}\b",
    re.IGNORECASE,
)
_TWO_FORTY = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|nine)\s+"
    r"(ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|"
    r"twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\b",
    re.IGNORECASE,
)


def _flush_words(tokens: list[str]) -> float | None:
    if not tokens or all(token in {"and", "point"} for token in tokens):
        return None
    total = 0
    current = 0
    point_digits: list[str] = []
    seen_point = False
    used = False
    before = ""
    for at, token in enumerate(tokens):
        before = tokens[at - 1] if at else ""
        if token == "and":
            continue
        if token == "point":
            seen_point = True
            used = True
            continue
        if seen_point:
            if token not in _ONES and token not in _TENS:
                break
            point_digits.append(str(_ONES[token] if token in _ONES else _TENS[token] // 10))  # "Point twenty five" is .25.
            used = True
            continue
        if token in _ONES:
            # "One ten" is 110.
            current = current * 100 + _ONES[token] if _ONES[token] > 9 and 0 < current < 10 and before in _ONES else current + _ONES[token]
            used = True
        elif token in _TENS:
            # "One fifty" is 150.
            current = current * 100 + _TENS[token] if 0 < current < 10 and before in _ONES else current + _TENS[token]
            used = True
        elif token in _SCALES:
            scale = _SCALES[token]
            if current == 0:
                current = 1
            if scale == 100:
                current *= 100
            else:
                total += current * scale
                current = 0
            used = True
    if not used:
        return None
    value = float(total + current)
    if point_digits:
        value += float("0." + "".join(point_digits))
    return value


def _words_value(text: str) -> float | None:
    words = [m.group(0).lower() for m in _WORD.finditer(text or "")]
    return _flush_words(words)


def _digit_value(text: str) -> float | None:
    raw = (text or "").replace("$", "").replace(",", "")
    try:
        return float(raw)
    except ValueError:
        return None


_CUES = (
    ("fee", re.compile(r"\b(fee|charge|cost|costs)\b", re.IGNORECASE)),
    ("send_amount", re.compile(r"\b(send|sending|transfer)\b", re.IGNORECASE)),
    ("receive_amount", re.compile(r"\b(receive[sd]?|recipient|get|gets)\b", re.IGNORECASE)),
    ("total", re.compile(r"\b(total|pay)\b", re.IGNORECASE)),
    ("rate", re.compile(r"\brate\b", re.IGNORECASE)),
    ("duration", re.compile(r"\b(arriv\w*|eta|minute|minutes|hour|hours|land|tomorrow)\b", re.IGNORECASE)),
)


_THOUSANDS = re.compile(r"(?<![\d,.])\d{1,3}(?:,\d{3})+(?!\d|,\d)(?:\.\d+)?")


def _no_thousands(text: str) -> str:
    """'$1,000' as '$1000 '. The length is kept, so positions still fit the text that was said."""
    return _THOUSANDS.sub(lambda m: m.group(0).replace(",", "") + " " * m.group(0).count(","), text)


def scan_money(text: str) -> list[dict]:
    """Money values with the nearest cue and any spoken currency."""
    if not text:
        return []
    text = _no_thousands(text)
    mentions: list[dict] = []
    spans: list[tuple[int, int, float]] = []
    fee_context = bool(re.search(r"\b(fee|charge|cost)\b", text, re.IGNORECASE))
    for match in _DOLLAR_CENTS.finditer(text):
        raw = match.group(0)
        if not _CURRENCY_HINT.search(raw) and not match.group("d2") and not match.group("w2"):
            continue
        major = _digit_value(match.group("d1")) if match.group("d1") else _words_value(match.group("w1") or "")
        if major is None:
            continue
        minor = 0.0
        if match.group("d2"):
            minor = float(match.group("d2")) / 100.0
        elif match.group("w2") or match.group("w3"):
            cents = _words_value(match.group("w2") or match.group("w3"))
            if cents is None:
                continue
            minor = cents / 100.0
        spans.append((match.start(), match.end(), round(major + minor, 2)))
    for match in _TWO_FIFTY.finditer(text):
        left = _ONES.get(match.group(1).lower())
        right = _words_value(match.group(2))
        if left is None or right is None:
            continue
        value = float(left * 100 + right)
        spans = [(start, end, old) for start, end, old in spans if not (start <= match.start() < end or match.start() <= start < match.end())]
        spans.append((match.start(), match.end(), value))
    if fee_context:
        for match in _TWO_FORTY.finditer(text):
            if any(start <= match.start() < end for start, end, _value in spans):
                continue
            left = _ONES.get(match.group(1).lower())
            right = _words_value(match.group(2))
            if left is None or right is None:
                continue
            spans.append((match.start(), match.end(), round(left + (right or 0) / 100.0, 2)))
    for start, end, value in spans:
        clause_start = max(text.rfind(",", 0, start), text.rfind(";", 0, start)) + 1
        clause_end_candidates = [pos for pos in (text.find(",", end), text.find(";", end)) if pos != -1]
        clause_end = min(clause_end_candidates) if clause_end_candidates else len(text)
        clause = text[clause_start:clause_end]
        local_start = start - clause_start
        window_left = clause[:local_start]
        window_right = clause[local_start + (end - start) :]
        kind = None
        best = 10**9
        for name, cue in _CUES:
            found_left = list(cue.finditer(window_left))
            if found_left:
                distance = len(window_left) - found_left[-1].end()
                if distance < best:
                    best = distance
                    kind = name
            found_right = list(cue.finditer(window_right))
            if found_right:
                distance = found_right[0].start() + 8
                if distance < best:
                    best = distance
                    kind = name
        currency = None
        nearby = text[max(0, start - 8) : end + 16].lower()
        own = re.match(rf"\W*{_CURRENCY_WORD}\b", text[end:], re.IGNORECASE)
        if own or re.search(rf"{_CURRENCY_WORD}\W*$", text[start:end], re.IGNORECASE):  # "25,200 rupees for 300 dollars."
            nearby = text[start : end + (own.end() if own else 0)].lower()
        if "$" in text[max(0, start - 1) : start + 1] or "dollar" in nearby or "usd" in nearby:
            currency = "USD"
        elif "balboa" in nearby or "pab" in nearby:
            currency = "PAB"
        elif "peso" in nearby or "cop" in nearby:
            currency = "COP"
        elif "naira" in nearby or "ngn" in nearby:
            currency = "NGN"
        elif "rupee" in nearby or "inr" in nearby:
            currency = "INR"
        mentions.append({"value": value, "kind": kind, "currency": currency, "start": start, "end": end})
    return mentions


def where_said(text: str, number: float) -> tuple[int, int] | None:
    """Where in the sentence this number is, as digits or in words."""
    for match in re.finditer(rf"\$?\d[\d,]*(?:\.\d+)?|\b(?:{_MONEY_WORD}[\s-]+)*{_MONEY_WORD}\b", text, re.IGNORECASE):
        if any(close_enough(number, value) for value in extract_numbers(match.group(0))):
            return match.span()
    return None


def one_way(text: str) -> str:
    """The same sentence with "two dollars 30 cents" as $2.30 and "a quarter of an hour" as 15 minutes."""
    for said, minutes in ((r"three[- ]quarters of an hour", 45), (r"(?:a )?quarter of an hour|quarter[- ]hour", 15), (r"half an hour|half[- ]hour", 30)):
        text = re.sub(rf"\b(?:{said})\b", f"{minutes} minutes", text, flags=re.IGNORECASE)

    def joined(match: re.Match[str]) -> str:
        major, cents = (float(part) if part[:1].isdigit() else _words_value(part) for part in match.groups())
        return match.group(0) if major is None or cents is None or cents > 99 else f"${major:g}.{int(cents):02d}"

    ones = rf"\d+|(?:{_MONEY_WORD}[\s-]+)*{_MONEY_WORD}"
    return re.sub(rf"\b({ones})[\s-]+dollars?[\s-]+(?:and[\s-]+)?(\d{{1,2}}|{ones})[\s-]+cents?\b", joined, text, flags=re.IGNORECASE)


def extract_money(text: str, fee_context: bool = False) -> list[float]:
    """Parse spoken or written money as single values, including dollars and cents."""
    if not text:
        return []
    text = _no_thousands(re.sub(r"\b(?:some|any|every)one\b", " ", text, flags=re.IGNORECASE))  # "Someone one hundred" isn't two hundred.
    found: list[tuple[int, int, float]] = []
    for match in _DOLLAR_CENTS.finditer(text):
        raw = match.group(0)
        if not _CURRENCY_HINT.search(raw) and not match.group("d2") and not match.group("w2"):
            continue
        major = _digit_value(match.group("d1")) if match.group("d1") else _words_value(match.group("w1") or "")
        if major is None:
            continue
        minor = 0.0
        if match.group("d2"):
            minor = float(match.group("d2")) / 100.0
        elif match.group("w2") or match.group("w3"):
            cents = _words_value(match.group("w2") or match.group("w3"))
            if cents is None:
                continue
            minor = cents / 100.0
        found.append((match.start(), match.end(), round(major + minor, 2)))
    for match in _TWO_FIFTY.finditer(text):
        left = _ONES.get(match.group(1).lower())
        right = _words_value(match.group(2))
        if left is None or right is None:
            continue
        found = [(start, end, old) for start, end, old in found if not (start <= match.start() < end or match.start() <= start < match.end())]
        found.append((match.start(), match.end(), float(left * 100 + right)))
    for match in _CENTS_ONLY.finditer(text):
        if any(start <= match.start() < end for start, end, _value in found):
            continue
        cents = _digit_value(match.group("d")) if match.group("d") else _words_value(match.group("w") or "")
        if cents is None:
            continue
        found.append((match.start(), match.end(), round(cents / 100.0, 2)))
    if fee_context:
        for match in _TWO_FORTY.finditer(text):
            if any(start <= match.start() < end for start, end, _value in found):
                continue
            left = _ONES.get(match.group(1).lower())
            right = _words_value(match.group(2))
            if left is None or right is None:
                continue
            found.append((match.start(), match.end(), round(left + right / 100.0, 2)))
    found.sort()
    return [value for _start, _end, value in found]


def extract_numbers(text: str) -> list[float]:
    """Digits and spoken numbers, including '$200', '1,000', and dollars-and-cents."""
    if not text:
        return []
    text = _no_thousands(text)
    cleaned = _IDISH.sub(" ", text)
    money = extract_money(cleaned)
    masked = cleaned
    for match in list(_DOLLAR_CENTS.finditer(cleaned)) + list(_CENTS_ONLY.finditer(cleaned)):
        raw = match.group(0)
        if _CURRENCY_HINT.search(raw):
            masked = masked[: match.start()] + (" " * (match.end() - match.start())) + masked[match.end() :]
    found: list[float] = list(money)
    for match in _DIGIT.finditer(masked):
        raw = match.group(0).replace("$", "").replace(",", "")
        try:
            found.append(float(raw))
        except ValueError:
            continue
    words = [m.group(0).lower() for m in _WORD.finditer(masked)]
    for at in range(len(words) - 2, 0, -1):  # "Two five hundred" is two thousand five hundred.
        if words[at + 1] == "hundred" and all(0 < _ONES.get(word, 0) < 10 for word in words[at - 1 : at + 1]):
            if at < 2 or words[at - 2] not in _NUM_WORD:
                words.insert(at, "thousand")
    index = 0
    while index < len(words):
        if words[index] in _NUM_WORD and words[index] not in {"and", "point"}:
            buf: list[str] = []
            while index < len(words) and words[index] in _NUM_WORD:
                buf.append(words[index])
                index += 1
            if buf == ["oh"]:
                continue  # "Oh, thank you."
            value = _flush_words(buf)
            if value is not None:
                found.append(value)
            continue
        index += 1
    return found


def close_enough(left: float, right: float) -> bool:
    """Allow ordinary spoken rounding to the cent, not a percent of the amount."""
    if left == right:
        return True
    return abs(left - right) <= 0.021


def parse_money(value: object) -> Decimal | None:
    """Finite USD amount with at most 2 decimals, inside a sane range."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        amount = value
    elif isinstance(value, int):
        amount = Decimal(value)
    elif isinstance(value, float):
        if not math.isfinite(value):
            return None
        amount = Decimal(str(value))
    elif isinstance(value, str):
        text = value.strip().replace(",", "").replace("$", "")
        if not text:
            return None
        try:
            amount = Decimal(text)
        except InvalidOperation:
            return None
    else:
        return None
    if not amount.is_finite():
        return None
    exponent = amount.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        return None
    if amount <= 0 or amount > MAX_USD:
        return None
    return amount.quantize(Decimal("0.01"))
