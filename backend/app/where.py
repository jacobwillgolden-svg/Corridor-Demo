"""Where the caller says the money is going. The money rules and the script both read it here, so they can't disagree.

A line is read with the question it answers. "Virginia" is a state when he asked where, and a person when he asked who.
"I'm in Florida" is about the caller, and says nothing about the money. On a live call on 2026-12-20 the model made India
out of "my dad", and offered USDT when he turned out to be in Florida.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from dataclasses import dataclass
from difflib import SequenceMatcher

from app import coins, countries, hearing
from app.numbers import extract_money, extract_numbers

_STATES = (
    r"Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|"
    r"Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|"
    r"New Jersey|New Mexico|New York(?: City| State)?|NYC|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|"
    r"South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|West Virginia|Virginia|Washington(?:,? DC| State)?|Wisconsin|Wyoming|"
    r"District of Columbia|(?:Atlanta|Savannah|Augusta|Macon|Athens|Columbus|Marietta),? Georgia|state of Georgia|Georgia,? (?:USA|US|United States)"
)
_US_CITIES = (
    r"Atlanta|Miami|Orlando|Tampa|Chicago|Los Angeles|San Francisco|San Diego|San Antonio|Sacramento|Houston|Dallas|Fort Worth|Las Vegas|Boston|"
    r"Seattle|Denver|Phoenix|Philadelphia|Pittsburgh|Detroit|Cleveland|Baltimore|Minneapolis|New Orleans|Brooklyn|Manhattan|Honolulu"
)
# "US dollars" is a currency, and "send it to us" is a person.
_UNITED_STATES = (
    r"(?:United States(?: of America)?|USA|(?-i:US)|the us|the States|(?<!south )(?<!latin )(?<!central )(?<!north )America)"
    r"(?!\W{0,3}(?:dollars?|bucks|currency|funds|money|cash|bills?|bank|account|citizens?|passport|number|phone)\b)"
)
_AMERICAN = re.compile(rf"\b(?:(?P<state>{_STATES}|{_US_CITIES})|{_UNITED_STATES})\b", re.IGNORECASE)
_NAMES_TOO = {"virginia", "washington", "america", "indiana", "montana", "florida", "nevada", "arizona", "tennessee", *_US_CITIES.lower().split("|")}

_CITIES = {  # Not the ones that are as well known somewhere else, or are ordinary words: Cali, Birmingham, Nice.
    "Colombia": "Bogota|Medellin|Barranquilla|Cartagena|Bucaramanga", "Nigeria": "Lagos|Abuja|Ibadan|Port Harcourt",
    "India": "Mumbai|Bombay|New Delhi|Delhi|Bangalore|Bengaluru|Chennai|Kolkata|Calcutta|Pune|Ahmedabad|Jaipur",
    "Argentina": "Buenos Aires", "Australia": "Sydney|Melbourne|Brisbane|Perth|Adelaide|Canberra", "Bhutan": "Thimphu",
    "Brazil": "Sao Paulo|Rio de Janeiro|Rio|Brasilia|Fortaleza|Belo Horizonte|Recife|Curitiba|Porto Alegre",
    "Canada": "Toronto|Montreal|Vancouver|Ottawa|Calgary|Edmonton|Winnipeg|Quebec|Ontario|Alberta",
    "France": "Paris|Marseille|Lyon|Toulouse|Bordeaux|Strasbourg", "Georgia": "Tbilisi|Batumi",
    "Germany": "Berlin|Munich|Hamburg|Frankfurt|Cologne|Stuttgart|Dusseldorf|Leipzig|Dresden",
    "Indonesia": "Jakarta|Bali|Surabaya|Bandung", "Israel": "Tel Aviv|Jerusalem|Haifa|Eilat|Beer ?sheva",
    "Japan": "Tokyo|Osaka|Kyoto|Yokohama|Nagoya|Sapporo|Fukuoka|Hiroshima|Okinawa",
    "Pakistan": "Karachi|Lahore|Islamabad|Rawalpindi|Faisalabad|Peshawar", "Philippines": "Manila|Cebu|Davao|Quezon City",
    "Poland": "Warsaw|Krakow|Cracow|Gdansk|Wroclaw|Poznan", "Rwanda": "Kigali",
    "South Africa": "Johannesburg|Cape Town|Durban|Pretoria|Soweto", "South Korea": "Seoul|Busan|Incheon|Daegu",
    "Switzerland": "Zurich|Geneva|Basel|Bern|Lausanne|Lucerne", "Turkey": "Istanbul|Ankara|Izmir|Antalya",
    "Ukraine": "Kyiv|Kiev|Kharkiv|Odesa|Odessa|Lviv|Dnipro",
    "United Kingdom": "London|Manchester|Liverpool|Edinburgh|Glasgow|Leeds|Cardiff|Belfast",
    "Vietnam": "Hanoi|Ho Chi Minh(?: City)?|Saigon|Da ?nang|Hai ?phong",
}
_CITY = re.compile(rf"\b(?:{'|'.join(names for names in _CITIES.values())})\b", re.IGNORECASE)
_WITH_A_STATE = re.compile(rf"(?:{_CITY.pattern}|\b(?:{_US_CITIES}|panama city|columbia)\b)", re.IGNORECASE)  # "Paris, Texas."
MISSPELT = (  # Typed in a hurry, or heard wrong.
    (r"indea|indya|indai|inda", "India"), (r"nigera|nigeira|nageria|naijiria|naija", "Nigeria"), (r"colombai|columba|colonbia", "Colombia"),
    (r"pananma|panma|pannama", "Panama"), (r"isreal|isrial|israil", "Israel"), (r"phillippines|phill?ipp?ine?s|phillipenes", "Philippines"),
    (r"veitnam|vietnem", "Vietnam"), (r"argentinia|argintina", "Argentina"), (r"austrailia|austalia|austrailla", "Australia"),
    (r"cananda|cannada", "Canada"), (r"germnay|germny|germeny", "Germany"), (r"indonisia|indonesa", "Indonesia"),
    (r"pakstan|packistan|pakastan", "Pakistan"), (r"polland", "Poland"), (r"ruwanda|rawanda", "Rwanda"), (r"singapor|singapur|singapoor", "Singapore"),
    (r"switserland|swizerland|switzerlend", "Switzerland"), (r"turky", "Turkey"), (r"ukrane|ukrain|ukriane", "Ukraine"),
    (r"untied kingdom|united kindom|britan", "United Kingdom"), (r"south afrika", "South Africa"), (r"south koria", "South Korea"),
)
_MISSPELT = re.compile("|".join(rf"\b(?:{wrong})\b" for wrong, _ in MISSPELT), re.IGNORECASE)
_NOT_THAT_PLACE = {  # As close as a slip of the pen, and something else: a state, somebody's nationality, a first name.
    *re.sub(r"\(\?:[^)]*\)\??|\?", "", _STATES).lower().split("|"),
    *"indian indians nigerian nigerians colombian colombians columbian argentine argentinian australian brazilian canadian georgian german germans "
    "israeli israelis philippine filipino korean african polish rwandan ukrainian vietnamese pakistani indonesian singaporean "
    "frances francis francesca franco georgina georgie georgio georgios indira germaine germain ismael ismail colombo".split(),
}

_KIN = (
    r"mom|mum|mommy|mama|mother|dad|daddy|papa|father|parents?|brother|sister|siblings?|son|daughter|kids?|child|children|wife|husband|"
    r"spouse|partner|girlfriend|boyfriend|fiancee?|friends?|aunt|auntie|uncle|cousin|nephew|niece|family|relatives?|grandma|grandpa|"
    r"grandmother|grandfather|boss|landlord|neighbou?r|supplier|contractor|employee"
)
_SENDS = re.compile(
    r"\b(?:send|sending|transfer\w*|wire|wiring|pay|paying|give|giving|move|moving|ship|remit\w*|deliver\w*)\b(?! (?:any |the |my |more )?(?:tax\w*|fees?)\b)",
    re.IGNORECASE,
)
_MONEY = re.compile(r"\$|\b(?:money|cash|funds)\b", re.IGNORECASE)
_LEAD = re.compile(
    r"\b(?P<prep>in|within|inside|into|around|near|at|to|from)\s+(?:the\s+)?(?:state of\s+)?"
    r"(?P<city>(?:(?!(?:of|the|and|or|not|but|to|for|with|from|in|name|case|care|my|his|her|their|our|your|it|is|dollars?|cash|no|wait)\b)[\w'-]+,?\s+){0,3}?)$",
    re.IGNORECASE,
)
_CONNECTS = (  # After these a place is still a place: "to Texas please". After anything else it may be a first name.
    r"and|or|maybe|instead|please|for|to|now|then|from|with|not|no|today|tomorrow|tonight|is|was|on|by|next|again|thanks|thank|but|because|"
    r"so|that|this|he|she|they|it|i|we|you|if|when|where|who|which|right|asap|via|using|at|in|as|can|could|will|would|usa|us|area|actually|"
    r"bro|man|dude|sir|ma'am|though|i'm|he's|she's|they're|it's|before|after|until|about|around|just|only|my|his|her|"
    r"last|since|already|recently|a|the|or"
)
_SURNAME = re.compile(rf"\s+(?!(?:{_CONNECTS}|{'|'.join(map(re.escape, countries.KNOWN))})\b)[^\W\d_][\w'-]+", re.IGNORECASE)
_FILLERS = re.compile(
    r"\W*(?:(?:no|nope|yes|yeah|yep|well|oh|um+|uh+|so|ok|okay|sorry|actually|wait|hey|look|it's|its|it is|that's|that is|he's|she's|they're|"
    r"i(?: just)? (?:said|told you|meant|mean)|like i said|maybe|probably|just|somewhere|the|state|of|dude|man|bro)\W+)*",
    re.IGNORECASE,
)
_ENDS = re.compile(
    r"\W*(?:(?:please|thanks|thank you|actually|instead|though|bro|man|dude|sir|ma'am|then|now|today|not \w++|i said)\W*)*(?:$|(?<=[.!?;])\s)", re.IGNORECASE
)
_BLOCKS = (  # Between "I" and a place, these say that somebody else is there: "I want to send it to my dad in Texas".
    rf"send\w*|transfer\w*|wir(?:e|ing)|pay\w*|give|giving|go|going|to|for|he|she|they|he's|she's|they're|him|her|them|his|their|"
    rf"someone|somebody|said|told|meant|mean|and|but|{_KIN}"
)
_OWN = r"bank|account|card|phone|number|office|company|business|work|job|house|home|apartment|address|money|cash|funds|wallet|balance"
_THEIRS = re.compile(
    r"\b(?:i'm|im|i am|i was|i are|me and my \w+ are|i live\w*|i stay|i work|i bank|i moved|i grew|we're|we are|we live|you're|you are|are you|"
    r"(?:i|we)(?:'ve| have) (?:been|lived|stayed|worked)|do you have|is this|this is|this desk|this company|calling|the (?:money|cash|funds) (?:is|are)|"
    rf"(?:i|we)(?:'ve got| have| own) (?:(?!(?:{_BLOCKS})\b)[\w'-]+ ){{0,3}}?(?:{_OWN})|(?<!to )(?<!for )(?:my|our|your) (?:own )?(?:{_OWN}))\b"
    rf"(?:(?!\b(?:{_BLOCKS})\b)[^.!?;])*$",
    re.IGNORECASE,
)
_THEIR_OWN = re.compile(rf"^\W*(?:it's |its |to |for )?(?:my|our) (?:own )?(?:{_OWN})\s+$", re.IGNORECASE)  # "My office in India", when he asked where.
_THEY_GO = re.compile(  # "I moved to Texas."
    rf"\b(?:i|we)(?:'m|'re|'ve|'ll| am| are| have| was| will)? (?:\w+ )?(?:mov(?:e|ed|ing)|go|going|gone|went|been|fly|flying|flew|travel\w*|relocat\w+)\b"
    rf"(?:(?!\b(?:{_BLOCKS})\b)[^.!?;])*$|\b(?:i'm|i am|we're|we are) (?:visiting|leaving)\s+$",
    re.IGNORECASE,
)
_COMES_FROM = re.compile(  # "From my account in New York."
    r"\bfrom\b(?:(?!\b(?:to|for|but|and|now|send\w*|lives?|living|is|are|she|he|they|she's|he's|they're)\b)[^.!?;])*$", re.IGNORECASE
)
_ORIGIN = re.compile(rf"\b(?:{_KIN}|(?:she|he|they)(?:'s|'re| is| are| comes?)|who(?:'s| is))\s+$", re.IGNORECASE)  # "My friend from India."
_IS_THERE = re.compile(r"(?:'s|'re|\b(?:is|are|lives?|living|stays?|staying|moved|based))\b[^.!?;]{0,20}$", re.IGNORECASE)
_WAS_THERE = re.compile(  # "She used to live in New York", and that isn't where it goes.
    r"\b(?:used to|(?:was|were|been) (?:in|to|at|living|born)|born|grew up|lived|went(?! back)|met|visited|studied|worked|flying|travell?ed|travell?ing to|"
    r"moved (?:here )?from(?!.*\bto\b)|trip to)\b(?:(?!\b(?:send\w*|transfer\w*|and|but|now|currently|lives|she's|he's|they're)\b)[^.!?;])*$",
    re.IGNORECASE,
)
_BESIDE = re.compile(r"\b(?:is|are|'s|isn't|not)\b[^.!?;]{0,15}\b(?:near|close to|next to|beside|far from|north of|south of|east of|west of|bigger than|smaller than|like)\s+(?:the\s+)?$", re.IGNORECASE)
_LISTED = re.compile(r"(?:^|[,.;:!?]|\b(?:or|and|is|maybe|think|say|city of|downtown))\W*$", re.IGNORECASE)
_DENIED = re.compile(
    r"\b(?:not|never|isn't|wasn't|ain't|aren't|instead of|rather than|forget|skip|except|(?:any|every)(?:where|thing|place) but)\s+(?:(?:to|in|for|going|sending|it|about)\s+){0,3}(?:the\s+)?$"
    r"|\b(?:never|didn't|did not|don't|do not|wasn't|weren't|isn't|not)\s+(?:say\w*|said|mean\w*|meant|tell\w*|told|talk\w*|mention\w*|pick\w*|choos\w*)\b"
    r"(?:(?!\b(?:but|and|so|just|only|because|i (?:said|meant?|told))\b)[^.?!,;])*$"
    r"|(?<!\bi )\b(?:doesn't|does not|don't|do not|isn't|aren't|not|no longer|never)\s+(?:(?:lives?|living|stay\w*|works?|based)\s+)?(?:in|at)\s+(?:the\s+)?$"
    r"|\b(?:she|he|they|has|have|she's|he's|they've|just|already)\s+left\s+(?:the\s+)?$"
    r"|\b(?:shouldn't|should not|can't|cannot|mustn't)\s+(?:be|go)\s+(?:(?:going|to|in|for)\s+){0,2}(?:the\s+)?$"
    r"|\bnot\s+(?:(?:to|for)\s+)?(?:my|his|her|their|the)\s+\w+\s+in\s+(?:the\s+)?$"
    r"|\b(?:never|didn't|did not|don't|do not|not)\s+(?:want\w*|need\w*|send\w*|ask\w*)"
    r"(?:\s+(?:to|it|this|that|them|him|her|the|any|money|anything|send|sending|go|going|in|for))*\s+$"
    r"|\b(?:don't|do not)\s+(?:know|have)\s+(?:\w+\s+){1,2}(?:in|from)\s+$"
    r"|\b(?:why|who said|who told you|where did you get|how did you get|what do you mean,?)\s+(?:(?:is|was|did|does)\s+(?:it|he|she|you|that)\s+)?"
    r"(?:(?:say|said|pick|choose|in|to|going)\s+)*$",
    re.IGNORECASE,
)
_WRONG = re.compile(
    r"\W*(?:(?:is|was|'s)\s+)?(?:wrong|not right|incorrect|a mistake|not (?:it|what|where|correct))\b|"
    r"\s*[?!]\W*(?:no|nope)\b(?=\s*(?:[.,!?;]|$))|\s*[.,]?\s*(?:no|nope)\b(?=\s*(?:[.!;]|$))|\s*,\s*no,?\s+(?:wait|sorry)\W*$",  # Not "Panama, no?"
    re.IGNORECASE,
)
_CORRECTS = re.compile(r"\b(?:no|not|wait|actually|sorry|i mean|i meant|instead|rather)\b", re.IGNORECASE)
_AFRESH = re.compile(
    r"\b(?:(?P<all>start(?:ing)? (?:over|again|fresh)|from scratch|forget (?:all that|everything))|scratch that|forget that)\b", re.IGNORECASE
)
_NOT_AFRESH = re.compile(  # "Do I have to start over?", "Don't start over."
    r"(?:(?<!why )\b(?:don't|do not|not|never|without|no need to)\s+(?:\w+\s+){0,2}|\b(?:do|did|will|would|should|must) (?:i|we|you) (?:\w+ )?(?:to )?)$", re.IGNORECASE
)
TO_WHOM = re.compile(
    r"\b(?:to|for)\s+(?!(?:it|this|that|the|her|him|them|a|an|be|me|you|us|there|another|same|now|dollars?|bucks|send\w*|give|pay|wire|transfer|do|make|"
    r"go|get|have|change|know|say|use|buy|sell|swap)\b)(?:my\s+)?([^\W\d_][\w'-]+)", re.IGNORECASE
)
_THE_STATE = re.compile(r"\bthe (?:us |american )?state\b|\ba (?:us |american )?state\b|\bnot the country\b", re.IGNORECASE)
_WHICH_OF_THEM = re.compile(r"\W*(?:the |no,? the )?(first|former|second|latter|last)(?: one| country)?(?:,? please)?\W*", re.IGNORECASE)
_I_AM = re.compile(r"\b(?:this is|i'm|i am|my name(?:'s| is)|call me)\s+$", re.IGNORECASE)
_SURNAMES_TOO = {"wales", "england", "israel", "france", "georgia", "india", "jordan"}
_AND_ANOTHER = re.compile(r",?\s*\b(?:and(?: then| also)?|then|also|plus)\b|,", re.IGNORECASE)
_COMPARES = re.compile(r"\b(?:which|what|how|is|are|does|do|can|could|would|cheaper|faster|better|compar\w+|difference|both|versus|vs)\b", re.IGNORECASE)
_OR = re.compile(r"\W+(?:or|nor|maybe)\W+(?:\w+\W+){0,3}", re.IGNORECASE)
AGREES = re.compile(
    r"\W*(?:yes|yeah|yep|yup|sure|correct|right|exactly|okay|ok|please|that's (?:her|him|right|the one))\b(?!.*\b(?:no|not|but)\b)", re.IGNORECASE
)


@dataclass(frozen=True)
class Where:
    """What one line says about where the money goes."""

    given: tuple[str, ...] = ()  # Countries we send to. He may quote any of them, and the last is the one meant.
    denied: frozenset[str] = frozenset()  # "Not India."
    either: bool = False  # Two of them with an "or" between.
    unsure: bool = False  # "Panama or maybe Colombia." In a question, it isn't: "Is Panama or Colombia cheaper?"
    domestic: bool = False  # Inside the United States, where we can't send dollars.
    afresh: bool = False  # "Start over": nothing said before this counts.
    person: bool = False  # "Sarah Wales", when he asked who it's for.
    rest: str = ""  # The line without a city or a state, so that neither is taken for a name.

    @property
    def country(self) -> str:
        return self.given[-1] if self.given and not self.unsure else ""


def read(text: str, line: str = "", sending: bool = False) -> Where:
    """`line` is what he had just said to them. `sending`: they've asked to send something, so "he's in Florida" is about that."""
    whole = unicodedata.normalize("NFC", text or "").replace("\u2019", "'").replace("\u2018", "'")
    said, about = _plain(whole), _asked(line)
    if one := _one_of_them(said, line, about):
        return Where(given=(one,), rest=whole)
    over = len(said) - len(after_starting_over(said))
    said = " " * over + said[over:]
    american = [(match, _meant(said, match, about, match.group().lower() in _NAMES_TOO)) for match in _AMERICAN.finditer(said)]
    places = [_with_the_city(said, match) for match, how in american if how]
    cities = [(match, _meant(said, match, about, True)) for match in _CITY.finditer(said) if not any(a <= match.start() < b for a, b in places)]
    places += [match.span() for match, how in cities if how]
    seen = _blank(said, places)
    if len(countries.PAYOUT.findall(seen)) > 1 and len(extract_money(seen) or extract_numbers(seen)) > 1:
        seen = first_transfer(seen) or seen  # The second country goes with the second amount.
    person = about == "who" and _named_like_a_place(seen)
    found = [(_country_of(match.group()), match, how) for match, how in cities if how in ("there", "denied", "origin") and match.end() <= len(seen)]
    for match in [] if person else [*countries.PAYOUT.finditer(seen), *_MISSPELT.finditer(seen)]:
        name = match.group().lower()
        if name in countries.ALSO_NAMES and (about == "who" and name == seen.strip(" .!?").lower() or _I_AM.search(seen[: match.start()])):
            continue
        found.append((_country_of(match.group()), match, _how_named(seen, match, about)))
    found.sort(key=lambda one: one[1].start())
    if not any(how == "there" for _, _, how in found) and not any(how == "there" for _, how in american):
        found = [(country, match, "there" if how == "origin" else how) for country, match, how in found]  # "My friend from India."
    either = False
    for at, ((one, first, how), (other, second, _)) in enumerate(zip(found, found[1:])):
        if one != other and _OR.fullmatch(said, first.end(), second.start()):
            either = either or how == "there"
            if how == "denied":
                found[at + 1] = (other, second, how)  # "Not Panama or Colombia."
    last = {country: how for country, _, how in found}
    order = list(dict.fromkeys(country for country, _, how in reversed(found) if how == "there" and last[country] == "there"))[::-1]
    asks = bool(_COMPARES.search(seen)) and "?" in seen
    between = seen[found[0][1].end() : found[-1][1].start()] if len(order) > 1 else ""
    together = either or asks or bool(re.search(r"\b(?:and|both|plus|also|versus|vs)\b", between, re.IGNORECASE) and not _CORRECTS.search(between))
    state = "georgia" in f"{line} {said}".lower() and bool(_THE_STATE.search(said)) and not _DENIED.search(said[: _THE_STATE.search(said).start()] + " ")
    domestic = state and not coins.talk(said) or _domestic(said, american, found, about, sending)
    result = Where(
        given=() if domestic else tuple(order if together else order[-1:]),
        denied=frozenset({country for country, how in last.items() if how == "denied"} | ({"Georgia"} if state else set())),
        either=either,
        unsure=either and not asks,
        domestic=domestic,
        afresh=bool(over),
        person=person,
        rest=_blank(whole, places),
    )
    if not (result.given or result.denied or result.domestic) and AGREES.match(said):
        return _agreed(result, line, about)
    return result


_DROPS = re.compile(r"\b(?:never ?mind|nvm|forget it|drop (?:it|that)|cancel (?:it|that|this|everything|the (?:transfer|payment|swap)))\b(?:\W+(?:and|then|instead|just|please|now|rather|ok|okay)\b)*", re.IGNORECASE)


def after_starting_over(text: str) -> str:
    """"Scratch that. 50 dollars to Juan": only what comes after it counts. "Scratch that, make it 80" changes one thing, and the rest stays."""
    for drops in reversed(list(_DROPS.finditer(text))):  # "Never mind" alone only calls it off. "Cancel that and send 50 to Tom Baker" asks for another.
        rest = text[drops.end() :]
        if not _NOT_AFRESH.search(text[: drops.start()]) and extract_numbers(rest) and (TO_WHOM.search(rest) or re.search(r"\b(?:buy|sell|swap)\b", rest, re.IGNORECASE)) and "?" not in rest:
            return rest
    for over in reversed(list(_AFRESH.finditer(text))):
        rest = text[over.end() :]
        if not _NOT_AFRESH.search(text[: over.start()]) and (over["all"] or not _changes_one_thing(rest)):
            return rest
    return text


def _changes_one_thing(rest: str) -> bool:
    places = [match.span() for names in (countries.PAYOUT, _CITY, _MISSPELT, _AMERICAN) for match in names.finditer(rest)]
    people = [match for match in TO_WHOM.finditer(_blank(rest, places)) if not extract_numbers(match[1])]
    return bool(places or extract_numbers(rest)) and not people


def _one_of_them(said: str, line: str, about: str) -> str:
    """"The first one", to "Panama or Colombia?"."""
    which = _WHICH_OF_THEM.fullmatch(said)
    asked = re.findall(r"[^.?!]*\?", line or "") if which else []
    either = read(asked[-1], "", True) if asked and about != "who" else Where()
    if not which or not either.either or len(either.given) != 2:
        return ""
    return either.given[which[1].lower() not in ("first", "former")]


def _named_like_a_place(said: str) -> bool:
    """"Sarah Wales" and "Israel Lopez", as the answer to who it's for."""
    words = re.findall(r"[^\W\d_][\w'-]*", re.sub(r"^\W*(?:(?:it's|its|to|for|(?:her|his|their|the) name(?:'s| is)|name is)\s+)+", "", said, flags=re.IGNORECASE).lower())
    if len(words) != 2 or re.search(r"\d", said) or re.fullmatch(_CONNECTS + r"|to|from|in|of|yes|yeah|sorry|well|maybe|send", words[0]):
        return False
    return words[1] in _SURNAMES_TOO or words[0] in countries.ALSO_NAMES and not re.fullmatch(_CONNECTS, words[1]) and words[1] not in countries.KNOWN


def asks_to_send(text: str) -> bool:
    return bool(_SENDS.search(text) or _MONEY.search(text) or extract_money(text))


def sounds_like(country: str, text: str) -> bool:
    """"Isreal", "Phillipines". Never another place, a state, or what somebody is: "my Indian friend"."""
    said, name = _plain(text or ""), country.lower()
    size = len(name.split())
    for match in re.finditer(rf"(?=\b([^\W\d_]+(?:\s+[^\W\d_]+){{{size - 1}}})\b)", said):
        words = match.group(1).lower().split()
        heard = " ".join(words)
        if words[0][0] != name[0] or countries.KNOWN.get(heard, country) != country or not _NOT_THAT_PLACE.isdisjoint({heard, *words}):
            continue
        if SequenceMatcher(None, heard, name).ratio() < 0.8:
            continue
        found = re.compile(re.escape(match.group(1))).match(said, match.start())
        if found and _meant(said, found, "", True) == "there":
            return True
    return False


def first_transfer(text: str) -> str:
    """Two sends in one breath. The second amount and place belong to a different transfer."""
    cuts = list(_AND_ANOTHER.finditer(text))
    first = bisect_left(cuts, True, key=lambda cut: bool(extract_numbers(hearing.without_asides(text[: cut.start()]))))  # The first after an amount, and not after "two transfers".
    return text[: cuts[first].start()] if first < len(cuts) and extract_numbers(text[cuts[first].end() :]) else ""


def theirs(text: str, start: int) -> bool:
    """The place at `start` is where the caller is, or where the money comes from: "I'm calling from Mexico"."""
    clause = _clause(_plain(text)[:start])
    return _is_theirs(clause, _LEAD.search(clause))


def _is_theirs(clause: str, lead: re.Match[str] | None, about: str = "") -> bool:
    subject, prep = (clause[: lead.start()], lead["prep"].lower()) if lead else (clause, "")
    if prep in ("to", "into"):  # "From the US to India": it goes there.
        return bool(_THEY_GO.search(subject))
    if about == "where" and _THEIR_OWN.search(subject):
        return False
    return prep == "from" or bool(_COMES_FROM.search(subject) or _THEY_GO.search(clause) or lead and _THEIRS.search(subject))


def _plain(text: str) -> str:
    """The same length, so that what's found here can be taken out of the caller's own words."""
    text = "".join(unicodedata.normalize("NFD", letter)[0] for letter in text.replace("\u2019", "'").replace("\u2018", "'"))
    text = re.sub(r"\b([UD])\.\s?([SKC])\.(?:\s?(A)\.)?", lambda m: f"{m[1]}{m[2]}{m[3] or ''}".ljust(len(m[0])), text)
    return re.sub(r"\bSt\. (?=[A-Z])", "St  ", text)


def _asked(line: str) -> str:
    """What an answer to his last question is about: "who" or "where" it goes, the "caller", or nothing in particular."""
    last = (re.findall(r"[^.?!]*\?", line or "") or [""])[-1]
    if re.search(
        r"\bwho(?:'s| is| am i)\b.*\b(?:calling|speaking|this|there)\b|\byour name\b|\bwhere (?:are you|do you (?:live|work|bank))\b|\byou (?:calling|located|based|from)\b",
        last, re.IGNORECASE,
    ):
        return "caller"
    who = bool(re.search(r"\b(?:who|whom|whose|name)\b", last, re.IGNORECASE))
    where = bool(re.search(r"\b(?:where|country|destination|place|somewhere)\b|\bwhich one\b", last, re.IGNORECASE))
    return "" if who == where else "who" if who else "where"


def _clause(before: str) -> str:
    return re.split(r"[.!?;]\s", before)[-1]


def _with_the_city(text: str, match: re.Match[str]) -> tuple[int, int]:
    """"Panama City, Florida" isn't in Panama, and "Paris, Texas" isn't in France."""
    clause = _clause(text[: match.start()])
    lead = _LEAD.search(clause)
    city = lead["city"] if lead else (alone[0] if (alone := re.search(rf"{_WITH_A_STATE.pattern}\W+$", clause, re.IGNORECASE)) else "")
    return match.start() - len(city if match["state"] else ""), match.end()


def _blank(text: str, places: list[tuple[int, int]]) -> str:
    for start, end in places:
        text = text[:start] + " " * (end - start) + text[end:]
    return text


def _country_of(name: str) -> str:
    known = countries.PAYOUT_NAMES.get(name.lower())
    if known:
        return known
    spelled = next((right for wrong, right in MISSPELT if re.fullmatch(wrong, name, re.IGNORECASE)), "")
    return spelled or next(country for country, names in _CITIES.items() if re.fullmatch(names, name, re.IGNORECASE))


def _meant(text: str, match: re.Match[str], about: str, a_name: bool) -> str:
    """A state or a city in a line: "there", where it's going, "theirs", where the caller is, "denied", or "" for a name."""
    before, after = text[: match.start()], text[match.end() :]
    if _DENIED.search(before) or _WRONG.match(after):
        return "denied"
    clause = _clause(before)
    lead = _LEAD.search(clause)
    state = match.groupdict().get("state")
    city = lead["city"].strip() if lead else ""
    if city and not (city.endswith(",") or state and (lead["prep"].lower() != "to" or _WITH_A_STATE.fullmatch(city))):
        lead = None  # "To Joe Montana", and "in South America".
    if _WAS_THERE.search(clause) or about != "where" and _OUTINGS.search(clause) and not (asks_to_send(clause) or _THEY_ARE.search(clause)):
        return "theirs"
    if not lead:
        alone = (_FILLERS.fullmatch(clause.rsplit(",", 1)[-1]) or state and _WITH_A_STATE.fullmatch(clause.strip())) and _ENDS.match(after)
        if about == "where" and _LISTED.search(before) and not _SURNAME.match(after):
            return "there"  # "London or Paris."
        if not alone or a_name and about == "who":
            return ""
        if about == "caller":
            return "theirs"
        return "" if match.group().lower() == "virginia" and about != "where" else "there"
    prep = lead["prep"].lower()
    if _is_theirs(clause, lead, about):
        return "origin" if prep == "from" and _ORIGIN.search(clause[: lead.start()]) else "theirs"
    if prep == "to" and not lead["city"]:
        surname = _SURNAME.match(after)
        if surname and (a_name or surname.group().strip()[0].isupper()) or a_name and about == "who" or match.group().lower() == "virginia" and about != "where":
            return ""  # "To Virginia Lopez", and "to Maine Mendoza".
    return "there"


_THEY_ARE = re.compile(r"\b(?:he|she|they|who)(?:'s|'re| is| are)\b", re.IGNORECASE)  # "He's on vacation in Colombia" says where he is.
_OUTINGS = re.compile(  # "I owe him for the hotel in Paris."
    r"\b(?:hotel|flat|apartment|trip|holiday|vacation|honeymoon|conference|meeting|course|flight|tickets?|restaurant|concert|airport|stay|weekend|visit)\b(?: \w+){0,2} (?:in|to|at|from) (?:the )?$", re.IGNORECASE
)


def _how_named(text: str, match: re.Match[str], about: str = "") -> str:
    """The same for a country we send to, which counts wherever it stands in the line."""
    before = text[: match.start()]
    if _DENIED.search(before) or _WRONG.match(text, match.end()):
        return "denied"
    if (beside := _BESIDE.search(before)) and countries.PAYOUT.search(before[: beside.start()]):
        return "theirs"  # "The Philippines is close to Panama" says nothing of where it goes.
    clause = _clause(before)
    lead = _LEAD.search(clause)
    if _WAS_THERE.search(clause) or about != "where" and _OUTINGS.search(clause) and not (asks_to_send(clause) or _THEY_ARE.search(clause)):
        return "theirs"
    if not _is_theirs(clause, lead, about):
        return "there"
    return "origin" if lead and lead["prep"].lower() == "from" and _ORIGIN.search(clause[: lead.start()]) else "theirs"


def _domestic(text: str, american: list, found: list, about: str, sending: bool) -> bool:
    if coins.talk(coins.without_the_refused(text)):
        return False  # Coins go to anyone, and "is crypto allowed in the USA?" sends nothing.
    sending = sending or about == "where" or asks_to_send(text)
    for match, how in reversed(american):
        if how != "there" or not _about_the_send(text, match, about, sending):
            continue
        named = [other for _, other, said in found if said == "there"]
        if not named:
            return True
        # A country we send to is where it goes, unless the caller takes it back: "To Panama. No wait, Florida."
        return named[-1].end() <= match.start() and bool(_CORRECTS.search(text[named[-1].end() : match.start()]))
    return False


def _about_the_send(text: str, match: re.Match[str], about: str, sending: bool) -> bool:
    before, after = text[: match.start()], text[match.end() :]
    if asks_to_send(before):
        return True
    if about == "caller":
        return False
    if not _clause(before).strip() or _FILLERS.fullmatch(_clause(before)):
        return sending
    if re.match(r"[^.!?;]*\?", after):
        return False  # "Can they pick it up in New York?"
    if re.match(r"\W*(?:and|but|so)\s+(?:he|she|they)\s+(?:asked|told|wants?|said|says)\b", after, re.IGNORECASE):
        return False  # "My dad is in Florida and he asked me to send it", to somebody else.
    if _IS_THERE.search(_clause(before)) or _ENDS.match(after):
        return sending
    return bool(re.match(r"\s*,", after) and extract_money(after))  # "To my dad in Florida, fifty dollars."


def _agreed(result: Where, line: str, about: str) -> Where:
    """"Is it going to Panama?" "Yes.\""""
    asked = re.findall(r"[^.?!]+[.?!]", line or "")
    if about == "caller" or not asked or not asked[-1].endswith("?"):
        return result
    if len(asked) > 1 and re.fullmatch(r"\W*(?:is (?:that|this) )?(?:right|correct|okay|ok|yes|did i get that right)\W*", asked[-1], re.IGNORECASE):
        asked.pop()  # "So that's Panama. Is that right?"
    meant = read(asked[-1].rstrip("?.!") + ".", "", True)
    return Where(
        given=() if meant.unsure or len(set(meant.given)) > 1 else meant.given, domestic=meant.domestic, afresh=result.afresh, rest=result.rest
    )
