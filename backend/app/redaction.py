from __future__ import annotations

import re

# Card-like groups (13-19 digits, optional spaces or dashes).
_CARD = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
# US SSN-style identifiers, with dashes or spaces.
_SSN = re.compile(r"\b\d{3}[- ]\d{2}[- ]\d{4}\b")
# Passport / national-id tokens that mix letters and digits.
_ID_TOKEN = re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{8,12}\b")
# Bare account-length digit runs. Keep 4-digit last-four values.
_ACCOUNT = re.compile(r"\b\d{8,17}\b")
_DIGIT_WORD = r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)"
_SPOKEN_CARD = re.compile(
    rf"\b(?:{_DIGIT_WORD}[\s,]+){{12,18}}{_DIGIT_WORD}\b",
    re.IGNORECASE,
)
_SPOKEN_DIGITS = re.compile(
    rf"\b(?:{_DIGIT_WORD}[\s,]+){{7,18}}{_DIGIT_WORD}\b",
    re.IGNORECASE,
)
_SPACED_DIGITS = re.compile(r"\b(?:\d[\s-]+){6,18}\d\b")
_DASHED_ID = re.compile(r"\b\d{2,4}(?:-\d{2,4}){2,4}\b")
_PASSPORT_SPACED = re.compile(r"\b[A-Z]\s+(?:\d[\s-]+){5,12}\d\b", re.IGNORECASE)
_DOUBLE_DIGITS = re.compile(
    rf"\b(?:double|triple)\s+{_DIGIT_WORD}(?:[\s,]+(?:(?:double|triple)\s+)?{_DIGIT_WORD}){{1,}}\b",
    re.IGNORECASE,
)


def redact(text: str) -> str:
    """Strip card, account, and ID numbers before a transcript is stored."""
    if not text:
        return text
    redacted = _SPOKEN_CARD.sub("[redacted-card]", text)
    redacted = _DOUBLE_DIGITS.sub("[redacted-id]", redacted)
    redacted = _SPOKEN_DIGITS.sub("[redacted-id]", redacted)
    redacted = _PASSPORT_SPACED.sub("[redacted-id]", redacted)
    redacted = _CARD.sub("[redacted-card]", redacted)
    redacted = _SSN.sub("[redacted-id]", redacted)
    redacted = _SPACED_DIGITS.sub("[redacted-id]", redacted)
    redacted = _DASHED_ID.sub("[redacted-id]", redacted)
    redacted = _ID_TOKEN.sub("[redacted-id]", redacted)
    redacted = _ACCOUNT.sub("[redacted-account]", redacted)
    return redacted


def redact_value(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {key: redact_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    return value
