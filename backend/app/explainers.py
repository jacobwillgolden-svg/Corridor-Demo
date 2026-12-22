"""What he says when a caller asks how sending crypto works.

The clerk uses local notes and the desk’s own explanations. No pages are fetched during calls.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from app import coins, countries, routes
from app.seed import COINS

SOURCE = countries.SOURCE
SOURCE_URL = countries.SOURCE_URL

_COINS = r"(?:crypto(?:currency|currencies)?|coins?|bitcoin|btc|ether(?:eum)?|eth|usdt|tether|usdc|stable ?coins?|block ?chains?|on.?chain)"


@dataclass(frozen=True)
class Passage:
    key: str
    asks: re.Pattern[str]
    line: str
    place: str = ""
    source_url: str = SOURCE_URL


def _networks_line() -> str:
    parts = [f"{item['spoken']} on {_or(routes.networks_of(coin))}" for coin, item in COINS.items()]
    return f"Here, {', '.join(parts[:-1])}, and {parts[-1]}."


def _or(names: tuple[str, ...]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} or {names[-1]}"


_GENERAL = (
    Passage(
        "wrong_network",
        re.compile(
            r"\bwrong (?:network|chain|block ?chain)\b|\b(?:different|another|other) (?:network|chain)\b[^.?!]*\?"
            r"|\bnetwork (?:doesn't|does not|don't) match\b",
            re.IGNORECASE,
        ),
        "An address works only on the networks it was made for. On another network, the coins are usually lost for good. "
        "That's why I only send on a network their address takes.",
    ),
    Passage(
        "networks",
        re.compile(
            r"\b(?:which|what) (?:networks|chains|block ?chains)\b|\bwhat(?:'s| is| are)(?: a| the)? (?:network|networks|chain|chains|block ?chains?|layer ?(?:two|2)s?)\b"
            r"|\b(?:why|how come) (?:are there|is there|so many|different|more than one|several) [^.?!]*\b(?:networks?|chains?)\b"
            r"|\b(?:networks?|chains?) [^.?!]*\b(?:differ|difference)\b|\bdifference between [^.?!]*\b(?:networks?|chains?|arbitrum|base|solana)\b"
            r"|\bhow (?:do|does) (?:a |the )?block ?chains? work\b",
            re.IGNORECASE,
        ),
        "A blockchain is a shared record of who holds what, kept by many computers at once. "
        "A coin can live on more than one of them, and each network has its own fee and speed. "
        f"{_networks_line()} I pick one their address takes, the most reliable of those.",
    ),
    Passage(
        "faster",
        re.compile(
            rf"\b(?:why|how) (?:is|are|would|does|do|can|could) [^.?!]*{_COINS}[^.?!]*\b(?:faster|quicker|cheaper|better)\b"
            rf"|\b(?:faster|quicker|cheaper|better) than (?:a |the )?(?:bank|wire|western union|remittance)"
            r"|\b(?:correspondent|intermediary) banks?\b|\bwhy (?:do|does|would) (?:a |the )?(?:bank|wire)s?(?: transfers?)? take (?:so long|days|forever)\b",
            re.IGNORECASE,
        ),
        "A bank wire across borders can go through several banks, and each one takes its time and its cut. "
        "A coin goes straight from one address to the other on its network, any day of the week.",
    ),
    Passage(
        "hidden_rate",
        re.compile(
            r"\b(?:fx|currency|exchange rate) (?:spreads?|markups?)\b|\bmid.?market\b|\bhidden (?:fees?|costs?|charges?|markups?)\b|\b(?:exchange )?rate markups?\b"
            r"|\bwhy (?:is|are) (?:the )?(?:exchange )?rates? (?:different|worse|bad)\b",
            re.IGNORECASE,
        ),
        "Many transfer services take a hidden cut by giving you a worse exchange rate than the one banks trade at, "
        "called the mid-market rate. Here the fee is its own line, and you hear it before you say yes.",
    ),
    Passage(
        "stablecoin",
        re.compile(
            r"\bwhat(?:'s| is| are)(?: a| an)? (?:stable ?coins?|usdt|tether|usdc|usd coin)\b|^(?!.*\b(?:send|pay|buy|sell|swap|convert)\b).*\bstable ?coins?\b[^.?!]*\?"
            r"|\bwhy (?:would|do|does) (?:people|anyone|someone|i) (?:use|hold|want|buy) (?:usdt|tether|usdc|stable ?coins?)\b",
            re.IGNORECASE,
        ),
        "USDT and USDC are stablecoins, built to keep the same value as the US dollar. "
        "In places where the local money loses value fast, Nigeria for one, people hold them to keep their savings steady.",
    ),
    Passage(
        "keys",
        re.compile(
            r"\b(?:two|2)[ -](?:out[ -])?of[ -](?:three|3)\b|\bself.?custody\b|\bmulti.?sig\w*\b|\bprivate keys?\b|\b(?:own|hold|keep) (?:my|your|the) (?:own )?keys\b"
            r"|\bnot your keys\b|\bwhat(?:'s| is)(?: a| an)? (?:crypto )?wallet\b",
            re.IGNORECASE,
        ),
        "Holding coins yourself means you keep the keys that move them. "
        "Some people use several keys and need two of three to move anything, so one lost key doesn't lose the money. "
        "In this demo, the desk holds the balances for you.",
    ),
    Passage(
        "no_undo",
        re.compile(
            rf"\b(?:can|could) (?:a |an |the )?{_COINS}[^.?!]*\b(?:reversed|undone|called back|charged back|cancell?ed)\b"
            rf"|\b(?:reverse|undo|chargeback)\b[^.?!]*\b{_COINS}\b[^.?!]*\?|\bwhy can'?t (?:you|i|it) [^.?!]*\b(?:undo|reverse|call it back)\b",
            re.IGNORECASE,
        ),
        "Once a coin transfer is on its network, nobody can call it back, me included. "
        "That's why I read every one back, and wait for your yes.",
    ),
    Passage(
        "sovereign_chain",
        re.compile(r"\b(?:the )?sovereign chain\b", re.I),
        countries.CREDIT,
    ),
)

# The reviewed text is stored once. Index labels are search terms only, never spoken.
PASSAGES = _GENERAL + tuple(
    Passage("country", countries.QUESTION, note.line, place, note.check_url)
    for place, note in sorted(countries.NOTES.items())
)
_LABELS = {
    "hidden_rate": "fx exchange markup spread hidden rate mid market",
    "faster": "wire correspondent intermediary banks cheaper quicker faster delays",
    "keys": "wallet custody signatures multisig keys approvals",
    "wrong_network": "wrong network mismatch lost address",
    "networks": "blockchain blockchains networks chain speed fees",
    "stablecoin": "stablecoins dollar peg pegged usdc usdt",
    "no_undo": "cancel reversed reverse undo chargeback final",
    "sovereign_chain": "sovereign chain",
}
_STOP = set(
    "a an the this that it i me my you your they them their we our and or in at to on of for from with as "
    "is are was be do does did can could would will what how why when where who which about explain tell "
    "have has if there some one get more than so s t send sending money coin coins crypto".split()
)


def _terms(text: str) -> Counter[str]:
    return Counter(word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in _STOP)


# TF-IDF with cosine similarity. Build document vectors only once, including
# country names since a verbatim summary need not mention its own country.
_DOCUMENTS = [_terms(f"{p.place} {_LABELS.get(p.key, '')} {p.line}") for p in PASSAGES]
_DF = Counter(word for doc in _DOCUMENTS for word in doc)
_IDF = {word: 1 + math.log((1 + len(PASSAGES)) / (1 + count)) for word, count in _DF.items()}


def _vector(terms: Counter[str]) -> dict[str, float]:
    weights = {word: (1 + math.log(count)) * _IDF.get(word, 4.0) for word, count in terms.items()}
    norm = math.sqrt(sum(value * value for value in weights.values()))
    return {word: value / norm for word, value in weights.items()}


_INDEX = tuple(zip(PASSAGES, map(_vector, _DOCUMENTS)))
_MIN_SCORE = 0.16
# Require a topic-specific clue for lexical matches without a pattern.
_CLUES = {
    "hidden_rate": {"markup", "markups", "spread", "hidden", "mid", "fx"},
    "faster": {"correspondent", "intermediary", "cheaper", "quicker", "faster", "banks"},
    "keys": {"keys", "signatures", "approvals", "custody", "multisig"},
    "networks": {"blockchain", "blockchains", "networks", "chains"},
    "wrong_network": {"wrong", "mismatch", "lost"},
    "stablecoin": {"stablecoin", "stablecoins", "usdt", "usdc", "peg", "pegged"},
    "no_undo": {"reversed", "reverse", "undo", "chargeback"},
}
_ASK = re.compile(r"\?|\b(?:what|how|why|which|can|could|does|do|is|are|explain|tell me)\b", re.I)
_ORDER = re.compile(r"^\W*(?:please |can you |could you )*(?:send|pay|transfer|buy|sell|swap|convert|quote)\b", re.I)


def find(text: str) -> Passage | None:
    """Rank only relevant jurisdictions. Never substitute a different country's rules."""
    text = (text or "").replace("\u2019", "'").strip()
    place = countries.question_place(text)
    if _ORDER.search(text) or coins.ADVICE.search(text) or coins.PHRASE.search(text):
        return None
    if place is not None and place not in countries.NOTES:
        return Passage("country", countries.QUESTION, countries.answer(text))
    if place is None and re.search(r"\b(?:can|could|would|will) (?:i|we|you) (?:send|pay|buy|sell|swap|convert)\b", text, re.I):
        return None
    query = _vector(_terms(text))
    best, high = None, _MIN_SCORE
    question = _ASK.search(text)
    for passage, vector in _INDEX:
        if passage.place != (place or ""):
            continue
        match = passage.asks.search(text)
        if not match and not place and (not question or passage.key == "sovereign_chain"):
            continue
        overlap = query.keys() & vector.keys()
        # A lone generic word such as "fee" or "bank" isn't evidence of intent.
        if not match and not place and (len(overlap) < 2 or not overlap & _CLUES.get(passage.key, set())):
            continue
        score = sum(query[word] * vector[word] for word in sorted(overlap))
        if match or place:
            score += 0.35
        if score > high:
            best, high = passage, score
    return best


def background(text: str) -> str:
    """For the model, on the turn the caller asked: facts it may put in its own words, and nothing more."""
    passage = find(text)
    if not passage:
        return ""
    if passage.key == "sovereign_chain" or countries.CREDIT in passage.line:
        return f"Give only this credit and no local rules or advice. {passage.line} ({SOURCE_URL})"
    if passage.line.startswith(countries.NO_NOTES):
        return f"Say only this about that place, without guessing at local law: {passage.line}"
    if passage.key == "country":
        return (
            f"Desk notes ({passage.source_url}). {countries.CREDIT}. "
            "Explain only these facts in plain words. Give no legal advice or promises. "
            f"Don't treat the question as a payment request.\n{passage.line}"
        )
    return (
        f"Desk notes. {countries.CREDIT} ({passage.source_url}). "
        "Answer in one or two short sentences of your own, then go on with the call. Add no figures, prices or promises "
        f"that aren't here or in a tool result:\n{passage.line}"
    )
