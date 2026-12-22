"""Catching a slip while it can still be undone. Once money has gone out, nobody can call it back.

Code compares the transfer with what this caller usually does, and he says what looks wrong before he reads it back.
He warns, and the caller decides. He says nothing when nothing is odd, or the warnings would stop being heard.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

from app.countries import spoken

FAR_MORE = 5  # Times what they usually send this person: the size of a zero too many, with room for a generous month.
ALIKE = 0.8
AT_MOST = 2  # Warnings in one breath. The worst come first.

_PRESSED = re.compile(
    r"\b(?:gift cards?\b(?!.*\b(?:birthday|christmas|wedding|present|graduation|anniversary))|bail|jail(?:ed)?|prison|ransom|warrant|arrest(?:ed)?|lottery|sweepstakes|safe account|secure account|tech support|"
    r"(?:my|your|the) (?:computer|phone|laptop|account) (?:is|was|has been|has|got) (?:infected|hacked|a virus|blocked|locked|compromised)|"
    r"(?:pay|send|fee)\b.{0,30}\b(?:unlock|release|claim|collect)|(?:my|your|the|a) (?:prize|winnings|inheritance)|"
    r"promis\w+ .{0,30}(?:percent|%|returns?|profits?)|\d+ ?(?:percent|%) (?:a|per|every) (?:day|week|month)|"
    r"the (?:irs|police|fbi|bank|tax office) (?:called|told|said|says|asked|wants|needs)|from the (?:irs|police|fbi|tax office)|"
    r"(?:guaranteed|double|triple) (?:my |your |the )?(?:returns?|profits?|money|bitcoin|coins?)|"
    r"(?:met|know) (?:him|her|them) (?:online|on (?:an app|the internet|facebook|instagram|tinder|whatsapp|telegram))|"
    r"(?:told|asked|said|says|begged) (?:me )?(?:not to|don't|never to) tell|keep (?:it|this) (?:a )?secret|"
    r"(?:he|she|they|someone|somebody|a man|a woman|the caller) (?:says|said|told me) (?:it's|it is|that it's|to) (?:urgent|hurry|be quick)|"
    # Somebody they have only met online.
    r"(?:boyfriend|girlfriend|fianc[eé]e?|man|woman|guy|lady|friend|someone|somebody)\b[^.?!]{0,30}\b(?:online|on the internet|on (?:facebook|instagram|tinder|whatsapp|telegram|an app))|(?:online|"
    r"internet) (?:boyfriend|girlfriend|friend)|"
    r"(?:we|i)(?:'ve| have)? (?:haven't|have never|never|not) (?:actually |really |ever |even )?met\b(?! with)|(?:worry|worried|afraid|think|feel like)\b[^.?!]{0,25}\b(?:trick|scam|con)|"
    # "Microsoft" on the phone, and somebody who says what to say.
    r"(?:microsoft|apple|amazon|google|paypal|windows|tech support|the fraud (?:team|department)|customs|social security|medicare)\b[^.?!]{0,30}\b(?:says?|said|told|called|calls|calling|asked|wants|needs)|"
    r"tell(?:s|ing)? me what to (?:say|do)|(?:he's|she's|they're) (?:still )?on the (?:other )?(?:phone|line))\b",
    re.IGNORECASE,
)
_NOT_MINE = re.compile(r"\b(?:not|isn't|wasn't|isnt|wasnt) (?:really |actually )?(?:my|mine)\b", re.IGNORECASE)
_EXCEPT = re.compile(r"\b(?:nobody|no one|noone|no-one)\b.{0,12}\b(?:except|but|besides|apart|other than|only)\b", re.IGNORECASE)
_NOBODY = re.compile(r"\b(?:nobody|no one|noone|no-one)\b", re.IGNORECASE)
_TOLD = re.compile(r"\b(?:somebody|someone|told|tells|telling|asked|asking|said|says|they|theirs|them|the (?:police|irs|bank|caller))\b", re.IGNORECASE)
_I_SAID = re.compile(r"\bi(?:'ve| have)? (?:said|told|asked)\b(?: (?:him|her|them))?", re.IGNORECASE)
_DID_TELL = re.compile(r"\b(?:he|she|they|somebody|someone) (?:told|asked|ordered|wants?|wanted) me to\b|\b(?:his|her|their) idea\b", re.IGNORECASE)
_OWN = re.compile(r"\b(?:own|mine|our idea|we (?:decided|agreed|talked|planned)|my (?:wife|husband|partner) and (?:i|me)|my idea|myself|just me|i decided|i want(?:ed)? to|me)\b", re.IGNORECASE)


def pressed(turns: list[str]) -> bool:
    """It sounds as if somebody is pushing the caller to pay."""
    return any(_PRESSED.search(turn) for turn in turns)


def told_already(turns: list[str]) -> bool:
    """After the words that sounded like a scam, the caller said who is behind it. Asking again would be deaf."""
    first = next((at for at, turn in enumerate(turns) if _PRESSED.search(turn)), len(turns))
    return any(_DID_TELL.search(turn) for turn in turns[first + 1 :])


def whose_idea(turns: list[str]) -> str:
    """The answer to "Is this your own idea, or did somebody tell you to?" "own", "told", or nothing clear."""
    said = _I_SAID.sub(" ", " ".join(turns))
    if _NOT_MINE.search(said) or _EXCEPT.search(said) and not re.search(r"\bbut me\b", said, re.IGNORECASE):
        return "told"
    if _NOBODY.search(said):
        return "own"
    return "told" if _TOLD.search(said) else "own" if _OWN.search(said) else ""


def _dollars(amount: float) -> str:
    return f"${amount:,.2f}".removesuffix(".00")


def _first(name: str) -> str:
    return name.split()[0]


def _like(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def twice(name: str) -> str:
    return f"You already sent {_first(name)} the same amount today, so this would be a second one."


def find(
    name: str,
    place: str,
    amount_usd: float,
    what: str,
    contacts: list[dict[str, Any]],
    sent_today: list[tuple[str, str, float]],
) -> list[tuple[str, str]]:
    """What looks wrong with this one, as (which check, what he says), the worst first. `what` is "USD" or the coin."""
    found: list[tuple[str, str]] = []
    if not name:
        return found[:AT_MOST]  # A swap goes to nobody.
    if (name.lower(), what, round(amount_usd, 2)) in sent_today:
        found.append(("twice", twice(name)))
    saved = next((person for person in contacts if person["name"].lower() == name.lower()), None)
    if saved is None:
        near = max(contacts, key=lambda person: _like(person["name"], name), default=None)
        if near and _like(near["name"], name) >= ALIKE:
            found.append(("name", f"Check the name: it's spelled a little differently from the {near['name']} you have saved."))
            saved = near
    if saved and place and saved["place"] and place != saved["place"]:
        found.append(("place", f"Check the country: your saved {saved['name']} is in {spoken(saved['place'])}, not {spoken(place)}."))
    usual = float(saved.get("usual_usd") or 0) if saved else 0.0
    if usual and amount_usd >= FAR_MORE * usual:
        found.append(("zero", f"Check the zeros: you usually send {_first(name)} about {_dollars(usual)}, and this is {_dollars(amount_usd)}."))
    return found[:AT_MOST]
