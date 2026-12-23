"""What people say around their request, so that none of it becomes the amount, the name or the country of a transfer.

"What three ways?" is no amount and "for heaven's sake" is nobody's name. "Did my 100 dollars to Priya arrive?" asks about a payment
that has gone out, and sets up no new one. The money rules and the script both take a line in as it is here.
"""

from __future__ import annotations

import re

from app.numbers import extract_numbers

_STUTTER = re.compile(r"\b([a-z])-(?=\1)", re.IGNORECASE)  # "I w-want to s-send s-sixty."
_SPELLED = re.compile(r"(?:,\s*)?(?<![\w'’.-])((?:[A-Za-z](?:\s+|\s*-\s*)){2,}[A-Za-z])(?![\w'’-])(?:\s*,)?")
_DOTTED = re.compile(r"(?<![\w'’.-])((?:[A-Za-z]\.\s?){3,}[A-Za-z])\.?(?![\w'’-])")


def clean(text: str) -> str:
    """Without a stutter, and with a name spelled out put together: the U and the K in "L U K A S" are no country."""

    def together(match: re.Match[str]) -> str:
        word = "".join(re.findall(r"[A-Za-z]", match[1]))
        if len(set(word.lower())) == 1:
            return match[0]
        said = re.findall(r"[^\W\d_]+", text[: match.start()])[-1:] + re.findall(r"[^\W\d_]+", text[match.end() :])[:1]
        if word.lower() in (other.lower() for other in said):
            return " "  # They had said it, or say it after this.
        return f" {word.upper() if word.upper() in _LETTERS else word.capitalize()} "

    text = _in_one_number(_in_full(_STUTTER.sub("", text or "")))
    text = _FORGET_THE_COIN.sub(r"not the \1", _FORGET_ALL.sub("never mind", _CORRECT_IT_TO.sub("make it", text)))
    if _SPELLED.search(text) or _DOTTED.search(text):
        text = " ".join(_DOTTED.sub(together, _SPELLED.sub(together, text)).split())
    return text


# As people type on a phone. Only in small letters: "Im" is a surname, and "U" a letter that's spelled out.
_SHORT_FORMS = tuple((re.compile(rf"(?<![\w'’.-])(?:{short})(?![\w'’-])"), full) for short, full in (
    (r"thx|thnx|tnx|thanx|tysm|Thx", "thanks"), (r"pls|plz|plse|Pls|Plz", "please"), (r"im", "I'm"), (r"ive", "I've"), (r"u(?!\.)", "you"), (r"ur", "your"), (r"youre", "you're"), (r"hes", "he's"), (r"shes", "she's"), (r"theyre", "they're"),
    (r"thats", "that's"), (r"whats", "what's"), (r"wheres", "where's"), (r"hows", "how's"), (r"whos", "who's"), (r"dont", "don't"), (r"cant", "can't"), (r"wont", "won't"), (r"didnt", "didn't"), (r"doesnt", "doesn't"), (r"isnt", "isn't"),
    (r"arent", "aren't"), (r"wasnt", "wasn't"), (r"havent", "haven't"), (r"hasnt", "hasn't"), (r"couldnt", "couldn't"), (r"wouldnt", "wouldn't"), (r"id(?= (?:like|love|rather)\b)", "I'd"), (r"ill(?= (?:send|call|do|take|be|have|pay|try|get|go)\b)", "I'll"),
    (r"wanna", "want to"), (r"gonna", "going to"), (r"gimme", "give me"), (r"lemme", "let me"), (r"nvm", "never mind"), (r"idk", "I don't know"), (r"tmrw|tmr|2moro|2morrow", "tomorrow"), (r"my cuz", "my cousin"), (r"b4", "before"),
))  # fmt: skip


def _in_full(text: str) -> str:
    """"nah im good thx": he didn't follow that, twice."""
    for short, full in _SHORT_FORMS:
        text = short.sub(full, text)
    return text


_FORGET_THE_COIN = re.compile(  # "Never mind the bitcoin, send 100 dollars to Priya" calls nothing off.
    r"\b(?:never ?mind|forget(?: about)?|skip|drop|scrap) (?:the |that |my )?(bitcoins?|btc|ether|eth|ethereum|usd[tc]|coins?|crypto|swap)\b(?=\W+\w+\W+\w+)", re.IGNORECASE
)
_FORGET_ALL = re.compile(r"\b(?:forget(?: about)?|skip|drop|scrap) (?:the |that |my )(?:bitcoins?|btc|ether|eth|ethereum|usd[tc]|coins?|crypto|swap|transfer|payment)\b(?=\W*$)", re.IGNORECASE)
_CORRECT_IT_TO = re.compile(  # "Correct it" alone asks him to change it, and "up to 300" would be a limit.
    r"\bcorrect (?:it|that|this) to\b|\b(?:bump|raise|push|take|move|bring|put|increase|turn) (?:it|that|this|the amount)(?: back)? (?:up|down) to\b", re.IGNORECASE
)
_SCALE = {"hundred": 100, "thousand": 1000, "grand": 1000, "million": 1_000_000, "billion": 1_000_000_000}
_SCALES = "|".join(_SCALE)
_UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_OF_MONEY = r"(?:dollars?|bucks|usd[tc]?|grand|bitcoins?|btc|ether|eth|ethereum|tether)\b"
_COMMA_FOR_POINT = re.compile(rf"(?<![\d.,])(\d{{1,3}}),(\d{{1,2}})(?=\s*(?:k\b|{_SCALES}|{_OF_MONEY}))", re.IGNORECASE)  # "1,5 bitcoin".
_POINT_FOR_COMMA = re.compile(r"(?<![\d.,])(\d{1,3})((?:\.\d{3})+)(?=\s*(?:dollars?|bucks|usd)\b)", re.IGNORECASE)  # "2.500 dollars". Nobody sends half a cent.
_IN_GROUPS = re.compile(rf"(?<![\d.,-])(?<!\d )(\d{{1,3}})((?: \d{{3}})+)(?=\s*{_OF_MONEY})(?!\s*dollar (?:payments?|transfers?|bills?|gifts?))", re.IGNORECASE)  # "2 500 dollars".
_PARTS_OF = re.compile(rf"\b(?:(three quarters|a quarter|quarter|half) (?:of )?(?:an? )?|(\d+|{'|'.join(_UNITS[1:13])}) and an? half )({_SCALES})\b", re.IGNORECASE)
_FIGURE_SCALE = re.compile(rf"(?<![\d.,])(\d+(?:\.\d+)?)[\s-]?({_SCALES})\b", re.IGNORECASE)
_AND_THE_REST = re.compile(r"(?<![\d.,])(\d{1,3})[\s-]thousand(?: and)? (\d{1,3})(?![\d.,]*\d)(?!\s*(?:hundred|thousand)\b)", re.IGNORECASE)  # "6 thousand 500".
_FIGURE_TENS = re.compile(rf"(?<![\d.,])([1-9]) (?=(?:{'|'.join(_TENS)})\b)", re.IGNORECASE)  # "2 fifty".
_FRACTION = re.compile(r"(?<![\d/])(?:(\d+)[ -])?([1-9])/([1-9]0?)(?= ?(?:an? )?(?:bitcoins?|btc|ether|eth)\b)", re.IGNORECASE)
_DIGIT = "|".join(_UNITS[1:10])
_SAID = "|".join([*_UNITS[1:], *_TENS, "hundred", "thousand"])
_WORDS = rf"(?:{_SAID})(?:(?:[\s-]| and )(?:{_SAID})){{0,8}}"
_IN_BILLS = r"(?!\s*dollar (?:payments?|transfers?|bills?|gifts?)\b)"
_NOTHING_COUNTED = rf"\b(?![\d.,:/%-]*\d)(?!\s*(?:\d|%|(?:{_SAID}|k|cents?|percent|times|(?:minute|min|hour|day|week|month|year)s?|of (?:it|that|them|those|which)|each|more|less)\b)){_IN_BILLS}"
_APOSTROPHES = re.compile(r"(?<![\d.,])\d{1,3}(?:['’]\d{3})+(?!\d)")  # "2'500".
_SAID_K = re.compile(rf"(?<!with )(?<![\w-])({_WORDS}|half)[\s-]k\b(?=\s*(?:{_OF_MONEY}|(?:to|for|from|in|into|please)\b|[.,!?]|$))", re.IGNORECASE)  # "Two k", but not "Erik with one k".
_FIGURE_K = re.compile(r"(?<![\w.,-])(\$?)(\d[\d,]*(?:\.\d+)?) ?k\b", re.IGNORECASE)  # "2k", of bitcoin, was two of them.
_PENSION = re.compile(r"\b401 ?(?:k\b|\(k\))", re.IGNORECASE)
_FIGURE_POINT = re.compile(r"(?<![\w.,-])(\d+) point (\d+)\b", re.IGNORECASE)
_SAID_POINT = re.compile(rf"(?<![\w-])({_WORDS})[\s-]point[\s-]({_WORDS})(?=[\s-](?:{_SCALES})\b)", re.IGNORECASE)  # "One point two thousand".
_READ_OUT = re.compile(rf"(?<![\w.,-])(?:oh|zero|{_DIGIT}|\d)(?:[\s-](?:oh|zero|{_DIGIT}|\d)\b)+(?!\s*(?:hundred|thousand)\b)", re.IGNORECASE)  # "One oh five", and longer ones, which are left alone.
_AND_A_HALF = re.compile(rf"(?<![\w.,-])(?:(?:an?|one|1) (thousand|grand|million) and a half\b|({_WORDS}|\d+) and a half(?= (?:dollars?|bucks?|to)\b|\W*$))", re.IGNORECASE)
_THOUSAND_FIRST = re.compile(rf"(?<![\w-])(?<!hundred )(?<!thousand )({_DIGIT})[\s-]({_DIGIT})[\s-]hundred\b{_IN_BILLS}", re.IGNORECASE)  # "Two five hundred".
_AND_A_FIGURE = re.compile(rf"(?<![\w-])((?:(?:an?|{_SAID})(?:[\s-]| and )){{1,6}}?(hundred|thousand))(?: and)?[\s-](\d{{1,3}}){_NOTHING_COUNTED}", re.IGNORECASE)  # "Two hundred and 50".
_WITH_CENTS = re.compile(
    rf"(?<![\w.,-])\$?((?:an? )?(?:\d[\d,]*|{_WORDS})|an?) (?:dollars?|bucks?)(?:,?(?: and)? (\d\d?|{_WORDS}) cents?\b"  # "Forty dollars fifty cents".
    rf"| (\d\d|(?:{'|'.join(_UNITS[10:])}|{'|'.join(_TENS)})(?:[\s-](?:{_DIGIT}))?){_NOTHING_COUNTED}(?!\s*(?:dollar|buck)))", re.IGNORECASE,  # "40 dollars 50".
)


def _spoken(number: int) -> str:
    if number < 20:
        return _UNITS[number]
    if number < 100:
        return " ".join([_TENS[number // 10 - 2], *([_UNITS[number % 10]] if number % 10 else [])])
    return " ".join([_UNITS[number // 100], "hundred", *([_spoken(number % 100)] if number % 100 else [])])


def _worth(said: str) -> float:
    """"1,250", "forty", "a hundred" or "a"."""
    return (extract_numbers(said.replace("-", " ")) or [1.0])[0]


def _in_one_number(text: str) -> str:
    """"6 thousand dollars" was a thousand, "1,5 bitcoin" fifteen and "forty dollars fifty cents" half a dollar. How an amount is written depends on
    who types it, or on what heard it."""

    def scaled(match: re.Match[str]) -> str:
        number, scale = match[1], match[2].lower()
        unit = " dollars" if scale == "grand" else ""
        if "." in number or unit:
            return f"{round(float(number) * _SCALE[scale], 2):.2f}".removesuffix(".00") + unit
        return f"{_spoken(int(number))} {scale}" if 0 < int(number) < 1000 else match[0]

    def part(match: re.Match[str]) -> str:
        scale = match[3].lower()
        share = {"half": 0.5, "three quarters": 0.75}.get((match[1] or "").lower(), 0.25) if match[1] else 0.5 + (int(match[2]) if match[2].isdigit() else _UNITS.index(match[2].lower()))
        return f"{round(share * _SCALE[scale])}{' dollars' if scale == 'grand' else ''}"

    def read_out(match: re.Match[str]) -> str:
        first, *middle, last = re.split(r"[\s-]", match[0].lower())
        if middle not in (["oh"], ["zero"]) or {first, last} & {"oh", "zero"}:
            return match[0]  # An ID, or a phone number.
        return str(int(_worth(first)) * 100 + int(_worth(last)))

    def and_a_half(match: re.Match[str]) -> str:
        if not match[1]:
            return f"{_worth(match[2]) + 0.5}"
        return f"{_SCALE[match[1].lower()] * 3 // 2}{' dollars' if match[1].lower() == 'grand' else ''}"

    def and_a_figure(match: re.Match[str]) -> str:
        return str(int(_worth(match[1])) + int(match[3])) if int(match[3]) < _SCALE[match[2].lower()] else match[0]

    def with_cents(match: re.Match[str]) -> str:
        cents = _worth(match[2] or match[3])
        return f"{_worth(match[1]) + cents / 100:.2f} dollars" if cents < 100 else match[0]

    text = _APOSTROPHES.sub(lambda match: re.sub("['’]", ",", match[0]), _PENSION.sub("pension", text))
    text = _FIGURE_K.sub(lambda match: match[1] + f"{float(match[2].replace(',', '')) * 1000:.2f}".removesuffix(".00"), text)
    text = _FIGURE_POINT.sub(r"\1.\2", _SAID_K.sub(r"\1 thousand", text))
    text = _SAID_POINT.sub(lambda match: f"{_worth(f'{match[1]} point {match[2]}'):g}", text)
    text = _AND_A_HALF.sub(and_a_half, _READ_OUT.sub(read_out, text))
    text = _COMMA_FOR_POINT.sub(r"\1.\2", text)
    text = _POINT_FOR_COMMA.sub(lambda match: match[1] + match[2].replace(".", ","), text)
    text = _IN_GROUPS.sub(lambda match: match[1] + match[2].replace(" ", ","), text)
    text = _FRACTION.sub(lambda match: f"{int(match[1] or 0) + int(match[2]) / int(match[3]):.4f}".rstrip("0"), text)
    text = _AND_THE_REST.sub(lambda match: str(int(match[1]) * 1000 + int(match[2])), _PARTS_OF.sub(part, text))
    text = _FIGURE_TENS.sub(lambda match: f"{_UNITS[int(match[1])]} ", _FIGURE_SCALE.sub(scaled, text))
    return _WITH_CENTS.sub(with_cents, _AND_A_FIGURE.sub(and_a_figure, _THOUSAND_FIRST.sub(r"\1 thousand \2 hundred", text)))


# No exact amount, so he asks. "A couple hundred", or "twelve fifty": is that $12.50 or $1,250? He had added it up, to $62.
ROUGHLY = re.compile(
    r"\b\d+(?:\.\d+)? mil\b|\b(?:couple|few|several|some)(?: of)? (?:hundreds?|thousands?|bucks|dollars|grand)\b|\b(?:hundreds|thousands) of\b|\bbetween \$?[\w,.]+(?: \w+)? and \$?\w", re.IGNORECASE
)
_TWO_DIGITS = rf"(?:{'|'.join(_UNITS[10:])}|(?:{'|'.join(_TENS)})(?:[\s-](?:{_DIGIT}))?|[1-9]\d)"
IN_PAIRS = re.compile(rf"(?<![\w.,$-])(?<!hundred )(?<!thousand )(?<!point )({_TWO_DIGITS})[\s-]({_TWO_DIGITS})(?![\w-]){_NOTHING_COUNTED}", re.IGNORECASE)


def in_pairs(said: str) -> list[str]:
    """"Forty-four twelve" as the four digits it may stand for."""
    return [f"{_worth(pair[1]):.0f}{_worth(pair[2]):.0f}" for pair in IN_PAIRS.finditer(said)]


def readings(said: str) -> list[float]:
    """"Is that $12.50, or $1,250?", he may ask."""
    return [float(digits) / by for digits in in_pairs(said) for by in (1, 100)]


def only_exact(text: str, said: str) -> str:
    """Without the amounts that aren't. `said`: the whole line, where a pair hasn't been written out as four digits yet."""
    for digits in in_pairs(said):
        text = re.sub(rf"(?<![\d.,]){digits}(?![\d.,]*\d)", " ", text)
    return IN_PAIRS.sub(" ", ROUGHLY.sub(" ", text))


_LETTERS = {"USA", "USD", "ACH", "BTC", "ETH", "USDT", "USDC", "CUST", "PAY", "SOS", "ATM", "PIN", "IRS", "FBI", "UAE"}  # They stay as they are.

_IDIOM = re.compile(
    r"\bfor (?:heaven|god|goodness|gods|pete|christ|mercy|crying out loud|the love of \w+|f\w+k)(?:'?s)?(?: sake)?\b(?! \w+(?:'s)? (?:account|family))|"
    r"\bto (?:be (?:honest|fair|clear|sure|precise|exact|frank)|tell you the truth|say the least|make (?:a long|it) \w+|begin with|start with)\b|"
    r"\bfor (?:real|sure|certain|now|once|free|good|example|instance|the record|what it's worth|a (?:change|while|bit|minute|moment|second|sec)|fun|nothing|that)\b(?! \d)|"
    r"\b(?:thank|bless|oh my|my|dear|good) (?:god|lord|goodness|heavens?)\b|\bgod bless(?: you)?\b",
    re.IGNORECASE,
)
_ONE = r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)"
_NUM = rf"(?:\d[\d,]*(?:\.\d+)?|{_ONE}(?:[\s-]{_ONE})*)"
_NO_MONEY = r"(?![\s-]*(?:dollars?|bucks|usd|\$|hundred|thousand|k\b|grand|bitcoins?|btc|ether|eth|usd[tc]))"
_HOUR = r"(?:1[0-2]|[1-9]|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)(?::[0-5]\d)?(?: (?:thirty|fifteen|forty[- ]five))?"
_NOT_MONEY = re.compile(
    # The time of day: "tonight at eight", "it's already 10".
    rf"(?<!\bit )(?<!\bthat )(?<!\bthem )\b(?:at|before|after|until|till) (?:about |around |exactly )?{_HOUR}(?: sharp)?\b(?![:\d]){_NO_MONEY}(?!\s*(?:percent|each|cents?)\b)|"
    rf"\b(?:it's|its|it is) (?:already|almost|nearly|half past|just past|past) {_HOUR}\b(?![:\d]){_NO_MONEY}|"
    # Somebody's age: "he's only nine", "she's turning 80", "my son is 12".
    rf"\b(?:(?:he|she|they|i|who)(?:'s|'m|'re| is| am| are| was| were| will be|'ll be)|(?:my|our|his|her) \w+(?:'s| is| was| will be)) (?:only |just |about |almost |nearly |already |turning |over |under |"
    rf"now )*{_NUM}\b{_NO_MONEY}(?: years?(?: old)?| yrs?)?|"
    rf"\b(?:turning|aged?|turns) {_NUM}\b{_NO_MONEY}|"
    # How long, how often, how many of something.
    rf"\b{_NUM}[\s-]+(?:business |working |calendar |more |other |different |whole |full |last |of (?:the|those|these|my|your) )*(?:ways?|options?|routes?|times?|days?|weeks?|months?|years?|hours?|minutes?|"
    rf"mins?|seconds?|secs?|moments?|"
    r"people|persons?|transfers?|payments?|kids|children|questions?|numbers?|steps?|things?|friends|sisters|brothers|sons|daughters|grandchildren|goes|parts|halves|installments?|instalments?|chunks|percent|"
    r"digits|letters|words|countries|coins in|o'clock|am|pm|a\.m\.|p\.m\.)\b|"
    rf"\b(?:first|last|next|other|only|all) (?:two|three|four|five|ten|[2-9])\b{_NO_MONEY}|\b\d+(?:st|nd|rd|th)\b|\b(?:in|since|from|until|till|back in|around) (?:19|20)\d\d\b{_NO_MONEY}|"
    # What it was another time: "last time it was 200 dollars".
    rf"\blast (?:time|month|week|year),? (?:it was|that was|i (?:sent|paid|gave)(?: (?:him|her|them))?|we (?:sent|paid)) (?:about |around |only |just )?\$?{_NUM}\b(?:\s*(?:dollars?|bucks|usd))?|"
    # What they'd write on it.
    r"\b(?:invoice|reference|ref|order|case|ticket|flight|room|apartment|apt|account|iban|routing|zip|extension|ext|gate|chapter|page|bus|unit|suite|house)\b(?: (?:number|no\.?|is|code|the)|:|#)*\s*#?[a-z]{0,3}-?\d[\w-]*"
    rf"(?![\w-]){_NO_MONEY}",
    re.IGNORECASE,
)


_A_MULTIPLE = re.compile(r"\b(?:times|parts|goes|halves|percent)\b", re.IGNORECASE)
_FOREIGN_MONEY = (
    r"(?:euros?|eur|pounds?(?: sterling)?|quid|gbp|pesos?|naira|rupees?|rupiah|shekels?|yen|francs?|yuan|rubles?|reais|lira|zloty|won|dong|rand|lari|hryvnias?|ngultrum|"
    r"(?:australian|aussie|canadian|singapore|hong kong) dollars?)"
)
_IN_OTHER_MONEY = re.compile(rf"\b{_NUM}\s*(?:k\s+)?(?:(?!to |into |in )[a-z]+ )?{_FOREIGN_MONEY}\b|[€£₪₹¥₦]\s?\d[\d,.]*(?:k\b)?", re.IGNORECASE)


def without_other_money(text: str) -> str:
    """Without "15,000 rupees" and "€100": that many dollars is another amount altogether."""
    return _IN_OTHER_MONEY.sub(lambda said: " " * len(said[0]), text or "")


def without_asides(text: str) -> str:
    """The line without what is only said along with it, each part blanked, so that the rest stays where it was."""
    return _NOT_MONEY.sub(lambda said: " " * len(said[0]), without_idioms(text))


def without_references(text: str) -> str:
    """The same for the money rules. They leave out only what can't be another amount: somebody's age, a date, an invoice's number.
    "Two times that" can be."""
    return _NOT_MONEY.sub(lambda said: said[0] if _A_MULTIPLE.search(said[0]) else " " * len(said[0]), without_idioms(text))


def without_idioms(text: str) -> str:
    return _IDIOM.sub(lambda said: " " * len(said[0]), text.replace("\u2019", "'"))


_BY_HOW_MUCH = re.compile(  # "Add 50." "50 more." "Take 20 off." "Raise it by 100."
    rf"(?P<up>\b(?:add|plus)\s+(?:another\s+|an extra\s+)?|\b(?:raise|increase|up|bump) (?:it|that|this|the amount)(?: up)? by\s+)(?P<more>\$?{_NUM})\b|"
    rf"(?P<down>\b(?:take off|knock off|minus|subtract|deduct)\s+|\b(?:lower|reduce|cut|drop|decrease|bring) (?:it|that|this|the amount)(?: down)? by\s+)(?P<less>\$?{_NUM})\b|"
    rf"(?<![\w$.,])(?P<extra>\$?{_NUM})(?P<unit>\s*(?:dollars?|bucks|usd))? (?P<which>more|extra|on top|less|off)\b(?! than)", re.IGNORECASE
)
HALF_OF_IT = re.compile(  # Of the amount they are talking about. Not "I only heard half of that", and not half an hour.
    r"(?<!heard )(?<!missed )(?<!caught )(?<!catch )(?<!got )(?<!get )(?<!understood )(?<!understand )\bhalf (?:of )?(?:that|it|(?:the|that) amount|the coins|as much|as many)\b|\bhalf now\b|\bcut (?:it|that) in half\b|\bhalve (?:it|that)\b|"
    r"^\W*(?:(?:no|yes|but|just|only|make it|make that|actually|wait|ok|okay|well|send|sell|buy|swap|do|let's do|let's say)\W+)*half(?: then| instead| please| is (?:enough|fine|okay|plenty)| (?:would|will) (?:do|be (?:enough|fine|okay|plenty)))?\W*$", re.IGNORECASE
)
DOUBLE = re.compile(r"\b(?:double|twice|two times|2 times|2x) (?:that|it|the amount|as much)\b|^\W*(?:(?:no|make it|actually|wait|ok|okay|send)\W+)*double(?: please| instead)?\W*$", re.IGNORECASE)


def by_what(text: str) -> float:
    """"Half of that", "double it": what the amount before is multiplied by, or nothing."""
    return 0.5 if HALF_OF_IT.search(text) and not extract_numbers(text) else 2.0 if DOUBLE.search(text) else 0.0


def by_how_much(text: str) -> float:
    """How much more or less they say, or nothing: "add 50 dollars", to 200, made it 50."""
    said = _BY_HOW_MUCH.search(without_asides(text))
    if not said or "?" in text and not re.search(r"\b(?:can|could|would) (?:you|we|i)\b", text, re.IGNORECASE):
        return 0.0
    numbers = extract_numbers(said["more"] or said["less"] or said["extra"])
    if not numbers or said["extra"] and numbers[-1] == 1 and not said["unit"]:
        return 0.0  # "One more" is another transfer.
    less = said["less"] or (said["which"] or "").lower() in ("less", "off")
    return -numbers[-1] if less else numbers[-1]


# About money that has gone out, or come in, before.
_NEW_ONE = re.compile(
    r"\b(?:send|transfer|wire|pay) (?:another|the same|more|\$?\d|it again|again)\b|\b(?:and|then|now|also|but) (?:please )?(?:send|transfer|wire)\b|"
    r"\bi(?:'d| would)? (?:want|need|like) to (?:send|transfer|wire|pay)\b", re.IGNORECASE
)
_ARRIVED = re.compile(
    r"\b(?:did|didn't|has|hasn't|have|haven't|is|isn't|was|wasn't)\b(?! (?:\w+ ){0,3}(?:going to|gonna|able to|about to)\b)[^.?!]*\b(?:arrived?|get there|go(?:ne)? through|went through|come (?:in|through)|"
    r"came (?:in|through)|landed?|reach(?:ed)?|(?:got|get) (?:it|there|paid|(?:the|my|that|any)\b[^.?!]{0,20}?\b(?:money|cash|dollars|bucks|payment|transfer))|received?|been (?:sent|delivered|received|paid)|"
    r"there yet)\b|\bnever (?:arrived|came|got (?:it|there)|reached|showed up)\b",
    re.IGNORECASE,
)
_IF_IT_CAME = re.compile(
    r"\b(?:my|the) (?:money|payment|transfer|cash) (?:has |had |have |already |ever |never |just )*(?:arrived|went through|got there|gone through|came through|reached|landed)\b|"
    r"\b(?:know|check|see|find out|tell me|sure|wondering) (?:if|whether) (?:it|the|my|she|he|they)\b[^.?!]*\b(?:arrived|got|received|through|landed)\b", re.IGNORECASE
)
_IS_IT_SENT = re.compile(
    r"\b(?:is|was|has) (?:it|that|this|everything|(?:the|my) (?:money|transfer|payment)) (?:already |really |all |been )*(?:sent|gone|through|paid|out)\b|"
    r"\b(?:did|have) (?:you|u) (?:already |really )?(?:send|sent|do|done) (?:it|that|this|two|both)\b", re.IGNORECASE
)
_WAS_THERE_ONE = re.compile(  # "Did my husband send money to Nigeria?" "Is there a payment to Maria?" A "got it" to that would sound like a yes.
    r"(?:^|[.,!?;:]|\b(?:and|so|but|hi|hello|hey|please|well|ok|okay|sorry|know|see|check|me)\b)\W*(?:did|has|have|had) (?!you\b|u\b)(?:(?!\bto\b|\bfees?\b)[^.?!]){1,40}?\b(?:send|sent|transfer|transferred|wire|wired|pay|paid)\b(?![^.?!]*\bfees?\b)[^.!]*\?|"
    r"\b(?:if|whether) (?:(?!\bbe\b)[^.?!]){1,30}?\b(?:sent|paid|transferred|wired)\b|"
    r"\b(?:is|was|are|were) there (?:a |an |any |some |still |already )*(?:\w+ )?(?:transfers?|payments?|money|anything) (?:to|for|from|on)\b[^.!]*\?|"
    r"\b(?:when|what|who|how (?:much|many times|often)) (?:did|have) (?:i|we|he|she|they) (?:last |ever |already |just )*(?:send|sent|pay|paid|transfer|transferred|wire|wired)\b(?![^.?!]*\bfees?\b)|"
    r"\b(?:how (?:much|often)|what|when) do (?:i|we|he|she|they) (?:usually|normally|always|often|mostly) (?:send|pay|transfer|wire)\b|\bhow often do (?:i|we|he|she|they) (?:send|pay|transfer|wire)\b", re.IGNORECASE
)
_WANTS_BACK = re.compile(rf"\b(?:want|get|give|need|have)\b(?: me)? (?:my |the |that |all )*(?:money|cash|it|that|\$?{_NUM}(?: dollars| bucks)?) (?:back|returned|refunded)\b", re.IGNORECASE)
_THE_ONE_TO = re.compile(r"^\W*(?:it's |its |just )?the (?:one|payment|transfer) (?:to|for|from|i) \w+|\bwho did (?:it|that|the (?:payment|money|transfer)) go to\b", re.IGNORECASE)
_WENT_OUT = re.compile(
    r"\b(?:i|we)(?:'ve| have|'d| had)? (?:already |just |accidentally |once )?(?:sent|transferred|wired|paid|made (?:a|the|that|this|my) (?:\w+ )?(?:payment|transfer))\b|"
    r"\b(?:my|the|that|a) (?:last|previous|earlier|other|first|old|recent) (?:transfer|payment)\b|\b(?:transfer|payment)s? (?:i|we) (?:made|did|sent)\b",
    re.IGNORECASE,
)
_CAME_IN = re.compile(r"\b(?:sent|wired|transferred|paid|sending|wiring) (?:me|us)\b(?! (?:to|here|back to you)\b)|(?<!\bis )(?<!'s )\b(?:waiting for|expecting|expect)\b[^.?!]*\b(?:money|payment|transfer|dollars|bucks)\b", re.IGNORECASE)
_TAKE_BACK = re.compile(
    r"\b(?:cancel|stop|undo|reverse|recall|refund|call back|take back|pull back)\b|\b(?:want|get|give|need|have)\b[^.?!]*\b(?:back|returned|refunded)\b|\bwrong (?!with\b)\w+\b|"
    r"\bby mistake\b", re.IGNORECASE
)


def about_the_past(text: str) -> str:
    """A payment that was made before: "back" when they want it undone, "in" when it came to them, "out" when they ask about it."""
    text = text.replace("\u2019", "'")
    if _NEW_ONE.search(text):
        return ""
    if _CAME_IN.search(text):
        return "in"
    if _WENT_OUT.search(text):
        return "back" if _TAKE_BACK.search(text) else "out"
    if _WANTS_BACK.search(text) and not re.search(r"\b(?:can|could|would) (?:i|you)\b", text, re.IGNORECASE):
        return "back"
    return "out" if any(asks.search(text) for asks in (_ARRIVED, _IF_IT_CAME, _IS_IT_SENT, _THE_ONE_TO, _WAS_THERE_ONE)) else ""


_DONT_SEND = re.compile(r"\b(?:don't|do not|dont|never|not going to|won't) (?:want to |wanna |you )?(?:send|transfer|wire|pay)\b(?! (?:until|before|without|it to|to|that to|them to)\b)", re.IGNORECASE)


def wants_nothing_sent(text: str) -> bool:
    """"Don't send 100 dollars to Priya", and not "I don't want to send dollars, I want to send bitcoin"."""
    text = text.replace("\u2019", "'")
    said = _DONT_SEND.search(text)
    return bool(said) and not re.search(r"\b(?:but|instead|rather|i want|i'd like|send|make it|use)\b", text[said.end() :], re.IGNORECASE)
