"""The name a caller gives for themselves. In a demo they may pick any: the ID and the phone's digits are what's checked."""

from __future__ import annotations

import re

from app.first_names import FIRST_NAMES
from app.script import _CAP, _NOT_NAMES, _PARTICLES, _TITLE, Desk

_MINE = re.compile(r"\b(?:my (?:(?:first|full|real|actual|legal|own|whole) )*name(?:'s| is|s)|(?:you can |just |please )*call me|i go by)\s+", re.IGNORECASE)
_I_AM = re.compile(r"\b(?:this is|i am|i'm|i’m|im)\s+(?:called\s+)?", re.IGNORECASE)
_HERE = re.compile(rf"^\W*(?:(?i:hi|hello|hey|good (?:morning|afternoon|evening))\W+)?({_CAP}(?:\s+{_CAP})?)\s+(?:here|speaking)\b")
_HELLO = re.compile(r"^\W*(?:(?:hi|hello|hey|yes|yeah|um+|uh+|well|so|ok|okay|sure|good (?:morning|afternoon|evening|day)|there)\b\W*)+", re.IGNORECASE)
_ANSWER = re.compile(r"^\W*(?:(?:it's|it’s|its|it is|(?:the )?name is|(?:the )?name's)\s+)?", re.IGNORECASE)
# What may follow a name that was typed, or heard, without a capital: "im taylor and my id is 1001", not "im hoping to pay".
_ENDS = re.compile(r"\s*(?:$|[.,!?;:\d-]|(?:and|with|from|here|again|speaking|calling|my|id|customer|i|i'm|i'd)\b)", re.IGNORECASE)
_NOT_ONE = re.compile(
    r"(?i:(?:american|british|english|irish|israeli|jewish|muslim|indian|mexican|canadian|spanish|french|german|italian|"
    r"retired|disabled|blind|deaf|tired|worried|scared|unsure|elderly|curious|busy|hungry|bored|broke|user|guest|nervous|desperate|grateful|afraid|lazy|dumb|old-fashioned|"
    r"id|cust|bitcoins?|btc|eth|ether|ethereum|usdc|usdt|tether|solana|crypto|coins?|balance|swap|exchange|convert|wallet|deposit|withdraw|withdrawal|"
    r"remittance|receipt|history|hola|bonjour|shalom|salaam|ciao|namaste|howdy|hiya|yo|sup|greetings|nah|huh|sell|buy|purchase|trade|move|wire|check|find|look|see|tell|give|let|nobody|merry|happy|"
    r"good|well|fine|great|early|young|rich|smart|sharp|best|sweet|lovely|small|little|noble|precious|long|"
    r"pregnant|drunk|ridiculous|bullshit|nonsense|rubbish|awesome|brilliant|amazing|terrible|awful|horrible|stuck|lost|ill|sick|sad|mad|angry|upset|dead|homeless|whispering|whisper))|"
    r"[a-z]+(?:ing|ed)"
)


_TITLES = ("mr", "mrs", "ms", "miss", "dr", "prof", "doctor", "professor")


def _read(text: str, bare: bool = False) -> str:
    """The name a text starts with, if it can only be one."""
    title = _TITLE.match(text)
    words, after = Desk()._run(text, text)
    while words and words[0].lower() in _PARTICLES:
        words.pop(0)
    if not words or len(words) > 4 or any(len(word) > 20 or re.search(r"['’]s$", word) for word in words):
        return ""  # "I'm Alex Rivera's wife" isn't Alex Rivera.
    if _NOT_ONE.fullmatch(words[0]):
        return ""
    if (bare or words[0].islower()) and not _ENDS.match(after if not text[: len(text) - len(after)].rstrip().endswith((",", ".", "!", "?", ";")) else ""):
        return ""
    name = " ".join(word if word[0].isupper() or word in _PARTICLES else word[0].upper() + word[1:] for word in words)
    return f"{title[0].strip(' .').capitalize()} {name.split()[-1]}" if title else name  # "Mrs Alvarez", never only "Alvarez".


def _is_one(name: str, bare: bool = False) -> bool:
    """Not "Eighty-two", "Finally" or "Raise". A word he has never heard as a name counts when they say that it is theirs."""
    first = name.split()[0].lower() if name else ""
    if not first or first in FIRST_NAMES or first.rstrip(".") in _TITLES:
        return bool(first)
    return not (bare and (" " not in name or first in _NOT_NAMES)) and not re.fullmatch(r"\w+ly|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:-\w+)?|\w-\w+", first)


_WHAT_THEY_ARE = re.compile(r"^(?!(?:%s)\b)\w+(?:ous|less|able|ible|ful|ant|ive|ic|ish|ian|ese|al|ry|ft|ud|ap|it)$" % "|".join(sorted(FIRST_NAMES)), re.IGNORECASE)  # "This is outrageous." "I'm Catholic."


def _can_be(text: str) -> bool:
    """After "I'm" or "this is", a word without a capital is a name only when he knows it for one."""
    word = re.match(r"\W*(?:(?:mr|mrs|ms|miss|dr)\b\.?\s*)?([\w'-]+)", text, re.IGNORECASE)
    return bool(word) and (not word[1].islower() or word[1] in FIRST_NAMES)


def callers_name(turns: list[str]) -> str:
    """What the caller said they're called, the last time they said it, or nothing."""
    name, answering = "", True  # He opens with "Who's calling?", so a name alone is an answer to that, not a recipient.
    for turn in turns:
        told = ""
        for match in _I_AM.finditer(turn):
            said = _read(turn[match.end() :])
            told = said if said and not _WHAT_THEY_ARE.search(said) and _can_be(turn[match.end() :]) else told
        for match in _MINE.finditer(turn):
            told = _read(turn[match.end() :]) or told
        here = _HERE.match(turn)
        if not told and here:
            told = _read(here.group(1))
        told = told if _is_one(told) else ""
        rest = _HELLO.sub("", turn)
        if not told and answering and rest:
            told = _read(_ANSWER.sub("", rest), bare=True)
            told = told if _is_one(told, bare=True) else ""  # "Finally. I've been on hold for twenty minutes."
        answering = answering and not rest  # "Hello?" alone: he asks again.
        name = told or name
    return name
