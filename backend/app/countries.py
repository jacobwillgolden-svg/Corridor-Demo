"""Reviewed background for coin questions. No lookup leaves the desk during a call."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app import coins
from app.seed import DESTINATIONS

SOURCE = "The Sovereign Chain"
SOURCE_URL = "https://thesovereignchain.com"
CREDIT = "Country background inspired by The Sovereign Chain, thesovereignchain.com"
NO_NOTES = "I don't have checked notes on crypto in that country."


@dataclass(frozen=True)
class Note:
    line: str
    check_url: str



NOTES = {
    # These destinations have a source link only. Do not infer a local rule.
    **{name: Note(f"{NO_NOTES} {CREDIT}", SOURCE_URL) for name in (
        "Argentina", "Brazil", "Canada", "France", "Georgia", "Japan", "Singapore",
        "South Africa", "United Kingdom",
    )},
    "China": Note(
        "This demo blocks coin transfers to mainland China.",
        "https://www.csrc.gov.cn/csrc/c100028/c7614318/content.shtml",
    ),
    "Colombia": Note(
        "Colombia recognizes the peso as money, but it doesn't give crypto that status. "
        "If you're paying someone in coins, check that they're willing to take them.",
        "https://www.banrep.gov.co/es/banco/junta-directiva/conceptos/SCD%20%E2%80%93%20000111612",
    ),
    "Iran": Note(
        "Our desk does not support coin transfers to Iran.",
        "https://www.iranintl.com/en/202612031600",
    ),
    "Panama": Note(
        "Panama's banking regulator says it doesn't oversee crypto trading. "
        "Before sending coins, check how the recipient plans to turn them into cash.",
        "https://www.superbancos.gob.pa/documentos/leyes_y_regulaciones/comunicados/2018/aviso5-2018.pdf",
    ),
    "Russia": Note(
        "Our desk does not support coin transfers to Russia.",
        "https://www.cbr.ru/eng/press/event/?id=32724",
    ),
}

# Destination exclusions for this desk, reviewed 2026-12-20. Selective US
# sanctions are not a blanket embargo. These are demo restrictions.
SANCTIONS = {
    "Belarus", "Cuba", "Iran", "North Korea", "Russia", "Syria", "Venezuela",
}
CRYPTO_BANS = {"Afghanistan", "Algeria", "Bangladesh", "China", "Egypt", "Iraq", "Kuwait", "Morocco", "Nepal"}
BLOCKED = SANCTIONS | CRYPTO_BANS
REFUSAL = "coin destination refused"
_CODES = {
    "BY": "Belarus", "CU": "Cuba", "IR": "Iran", "KP": "North Korea", "RU": "Russia",
    "SY": "Syria", "VE": "Venezuela", "DZ": "Algeria", "BD": "Bangladesh", "CN": "China",
    "EG": "Egypt", "KW": "Kuwait", "NP": "Nepal", "AF": "Afghanistan", "IQ": "Iraq", "MA": "Morocco",
}

ALIASES = {
    "columbia": "Colombia", "prc": "China", "people's republic of china": "China",
    "dprk": "North Korea", "democratic people's republic of korea": "North Korea",
    "north korean": "North Korea", "iranian": "Iran", "syrian": "Syria", "cuban": "Cuba",
    "russian federation": "Russia", "d p r k": "North Korea",
    "p r c": "China", "uk": "United Kingdom", "u k": "United Kingdom", "britain": "United Kingdom",
    "england": "United Kingdom", "great britain": "United Kingdom", "usa": "United States",
    "u s": "United States", "u s a": "United States", "the us": "United States", "america": "United States",
    "uae": "United Arab Emirates", "u a e": "United Arab Emirates", "dubai": "United Arab Emirates",
    "türkiye": "Turkey", "turkiye": "Turkey", "republic of korea": "South Korea",
    "viet nam": "Vietnam", "phillipines": "Philippines", "korea": "South Korea", "brasil": "Brazil", "deutschland": "Germany",
    "scotland": "United Kingdom", "wales": "United Kingdom", "northern ireland": "United Kingdom", "british columbia": "Canada",
}
# Part of another place's name: "North Korea", "Democratic People's Republic of Korea", "New South Wales".
_NOT_AFTER = {"korea": ("north ", "republic of "), "republic of korea": ("people's ",), "wales": ("south ",)}
# Recognize countries even without a note. "Can I send bitcoin to Maria?"
# is about a person, so don't treat every word after "to" as a country.
_OTHER = (
    "United Arab Emirates|United States|"
    "Albania|Andorra|Angola|Antigua and Barbuda|Armenia|Austria|Azerbaijan|Bahamas|Bahrain|"
    "Barbados|Belgium|Belize|Benin|Bolivia|Bosnia and Herzegovina|Botswana|Brunei|Bulgaria|Burkina Faso|"
    "Burundi|Cambodia|Cameroon|Cape Verde|Central African Republic|Chad|Chile|Comoros|Congo|Costa Rica|"
    "Croatia|Cyprus|Czech Republic|Czechia|Denmark|Djibouti|Dominica|Dominican Republic|Ecuador|El Salvador|"
    "Equatorial Guinea|Eritrea|Estonia|Eswatini|Ethiopia|Fiji|Finland|Gabon|Gambia|Ghana|Greece|Grenada|"
    "Guatemala|Guinea|Guinea Bissau|Guyana|Haiti|Honduras|Hong Kong|Hungary|Iceland|Ireland|Italy|"
    "Ivory Coast|Jamaica|Jordan|Kazakhstan|Kenya|Kiribati|Kosovo|Kyrgyzstan|Laos|Latvia|Lebanon|Lesotho|"
    "Liberia|Libya|Liechtenstein|Lithuania|Luxembourg|Madagascar|Malawi|Malaysia|Maldives|Mali|Malta|"
    "Marshall Islands|Mauritania|Mauritius|Mexico|Micronesia|Moldova|Monaco|Mongolia|Montenegro|"
    "Mozambique|Myanmar|Namibia|Nauru|Netherlands|New Zealand|Nicaragua|Niger|North Macedonia|Norway|Oman|"
    "Palau|Palestine|Papua New Guinea|Paraguay|Peru|Portugal|Qatar|Romania|Saint Kitts and Nevis|Saint Lucia|"
    "Saint Vincent and the Grenadines|Samoa|San Marino|Sao Tome and Principe|Saudi Arabia|Senegal|Serbia|"
    "Seychelles|Sierra Leone|Slovakia|Slovenia|Solomon Islands|Somalia|South Sudan|Spain|Sri Lanka|Sudan|"
    "Suriname|Sweden|Taiwan|Tajikistan|Tanzania|Thailand|Timor Leste|Togo|Tonga|Trinidad and Tobago|Tunisia|"
    "Turkmenistan|Tuvalu|Uganda|Uruguay|Uzbekistan|Vanuatu|Vatican City|Yemen|Zambia|Zimbabwe"
).split("|")
_NAMES = {name.lower(): name for name in NOTES.keys() | set(DESTINATIONS) | BLOCKED | set(_OTHER)} | ALIASES
KNOWN = _NAMES  # Every country we can recognize, served or not.
PAYOUT_NAMES = {key: value for key, value in _NAMES.items() if value in DESTINATIONS}
# A name followed by "in Brazil" or a surname is a recipient.
# Bare "to Georgia" remains a place unless the clerk just asked for a name.
ALSO_NAMES = {"georgia", "israel", "india", "jordan", "chad", "kenya"}
_SURNAME = (
    r"(?!(?:and|or|maybe|instead|please|for|to|now|then|from|with|not|today|is|was|on|by|next|again|thanks)\b)"
    r"(?:[\w'-]+\s+in\b|(?-i:[A-Z][a-z]+)\b)"
)
_NO_PLACE = r"(?!\s+(?:cash|full|total|time|person|advance|case|rupees|dollars|usd|one|two|three|parts|a|an|the|\d+)\b)"  # "To India in rupees."
_AS_PERSON = rf"(?!\s+(?:in\b{_NO_PLACE}|{_SURNAME}))"


def _pattern(names: dict[str, str]) -> str:
    options = ["".join(f"(?<!{before})" for before in _NOT_AFTER.get(key, ())) + re.escape(key) + (_AS_PERSON if key in ALSO_NAMES else "")
               for key in sorted(names, key=lambda key: (-len(key), key))]
    return r"\b(?:" + "|".join(options) + r")\b"


PAYOUT_PATTERN = _pattern(PAYOUT_NAMES)
PAYOUT = re.compile(PAYOUT_PATTERN, re.I)
_PLACE = re.compile(_pattern(_NAMES), re.I)
QUESTION = re.compile(
    r"\b(?:legal|illegal|lawful|allowed|allow|bans?|banned|restricted|rules|laws|regulations|permitted|prohibited)\b"
    r"|\b(?:can|could|may|do|does|why|how|what|tell me about|status|restrictions)\b",
    re.I,
)


def spoken(country: str) -> str:
    """As it stands in a sentence: "to the United Kingdom"."""
    return f"the {country}" if country in ("Philippines", "United Kingdom") else country


def places(text: str) -> list[str]:
    text = re.sub(r"\bUS\b", "United States", text)
    text = re.sub(r"(?<=\b[a-zA-Z])\.(?=[a-zA-Z]\b)", " ", text)
    text = re.sub(r"[\s\u2010-\u2014-]+", " ", text.replace("\u2019", "'"))
    return [_NAMES[match.lower()] for match in _PLACE.findall(text)]


def blocked(text: str) -> str:
    if text.strip().upper() in _CODES:
        return _CODES[text.strip().upper()]
    return next((place for place in places(text) if place in BLOCKED), "")


def refusal(place: str) -> str:
    if place in NOTES:
        return NOTES[place].line
    return f"Our desk doesn't send coins to {place}."


def destination(turns: list[str]) -> str:
    """Keep a spoken destination across identity checks, but ignore questions about local rules."""
    for turn in reversed(turns):
        named = places(turn)
        if not named:
            continue
        if answer(turn) and not re.search(r"\b(?:send|pay|transfer)\b", turn, re.I):
            continue
        # A second country in the same instruction can't hide a blocked one.
        return next((place for place in named if place in BLOCKED), named[-1])
    return ""


def question_place(text: str) -> str | None:
    """A question about a place, never an instruction to move money."""
    if not coins.talk(text) or not (QUESTION.search(text) or "?" in text) or coins.PHRASE.search(text):
        return None
    if coins.NETWORK.search(text) or coins.BALANCE.search(text) or coins.ADVICE.search(text):
        return None
    if re.search(r"\b(?:fees?|cost|how (?:much|long)|price|worth)\b", text, re.I):
        return None
    if re.search(r"\b(?:send|pay|transfer|buy|sell|swap|convert)\b", text, re.I) and not re.search(r"\b(?:why|legal|illegal|allowed)\b", text, re.I):
        if re.search(r"\d", text) or coins.counted(coins.plain(text)):
            return None
    named = places(text)
    if named:
        return named[-1]
    if re.search(r"\b(?:legal|illegal|allowed|banned|restricted|permitted|prohibited) (?:in|to) \w+", text, re.I):
        return ""  # Unknown country, still a country question.
    return None


def answer(text: str) -> str:
    place = question_place(text)
    if place is None:
        return ""
    if place in NOTES:
        return NOTES[place].line
    return f"{NO_NOTES} {refusal(place)}" if place in BLOCKED else NO_NOTES
