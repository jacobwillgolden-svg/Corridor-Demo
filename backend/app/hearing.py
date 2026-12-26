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


_MOST_WORDS = 24  # No number has more. "One one one..." over and over kept him reading for seconds.
_NUMBERS_ON_END = re.compile(
    rf"\b(?:(?:and|oh|zero|point|a|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w{{3,5}}teen|\w{{3,4}}ty|hundred|thousand|million|\d{{1,3}}),?[\s-]+){{{_MOST_WORDS},}}", re.IGNORECASE
)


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

    text = _NUMBERS_ON_END.sub(lambda said: " ".join(said[0].split()[:_MOST_WORDS]) + " ", text or "")
    text = _in_one_number(_in_full(_without_fillers(_STUTTER.sub("", text))))
    text = _FORGET_THE_COIN.sub(r"not the \1", _FORGET_ALL.sub("never mind", _CORRECT_IT_TO.sub("make it", text)))
    if _SPELLED.search(text) or _DOTTED.search(text):
        text = " ".join(_DOTTED.sub(together, _SPELLED.sub(together, text)).split())
    return text


# As people type on a phone. Only in small letters: "Im" is a surname, and "U" a letter that's spelled out.
_SHORT_FORMS = tuple((re.compile(rf"(?<![\w'’.-])(?:{short})(?![\w'’-])"), full) for short, full in (
    (r"thx|thnx|tnx|thanx|tysm|Thx", "thanks"), (r"pls|plz|plse|Pls|Plz", "please"), (r"im", "I'm"), (r"ive", "I've"), (r"u(?!\.|[ .-]s[ .-]d\b)", "you"), (r"ur", "your"), (r"youre", "you're"), (r"hes", "he's"), (r"shes", "she's"), (r"theyre", "they're"),
    (r"thats", "that's"), (r"whats", "what's"), (r"wheres", "where's"), (r"hows", "how's"), (r"whos", "who's"), (r"dont", "don't"), (r"cant", "can't"), (r"wont", "won't"), (r"didnt", "didn't"), (r"doesnt", "doesn't"), (r"isnt", "isn't"),
    (r"arent", "aren't"), (r"wasnt", "wasn't"), (r"havent", "haven't"), (r"hasnt", "hasn't"), (r"couldnt", "couldn't"), (r"wouldnt", "wouldn't"), (r"id(?= (?:like|love|rather)\b)", "I'd"), (r"ill(?= (?:send|call|do|take|be|have|pay|try|get|go)\b)", "I'll"),
    (r"wanna", "want to"), (r"gonna", "going to"), (r"gimme", "give me"), (r"lemme", "let me"), (r"nvm", "never mind"), (r"idk", "I don't know"), (r"tmrw|tmr|2moro|2morrow", "tomorrow"), (r"my cuz", "my cousin"), (r"b4", "before"),
))  # fmt: skip


_AMOUNTS_TOO = tuple((re.compile(rf"\b(?:{said})\b", re.IGNORECASE), full) for said, full in (  # "Four hunnid dollars" was four.
    (r"hunnid|hundert|hundered|hunderd|hundret", "hundred"), (r"thousend|tousand|thousant|thousnd|thosand", "thousand"), (r"fourty|fourthy", "forty"), (r"ninty", "ninety"), (r"fivety", "fifty"), (r"fiveteen", "fifteen"),
    (r"(?:a |one )?tenner", "10 dollars"), (r"(?:a |one )?fiver", "5 dollars"), (r"one buck", "1 dollar"), (r"half an? (?:dollar|buck)", "0.50 dollars"),
    (r"(?<=\bhundred) (?:n|'n'?)(?= [a-z])|(?<=\bthousand) (?:n|'n'?)(?= [a-z])", " and"),
))  # fmt: skip


_FILLER = re.compile(r"(?<![\w'’-])(?:u+m+|u+h+|u+hm+|e+r+m+|er|hmm+)(?:\.{2,3}|,)?\s+(?=\S)|(?<=\bto )like (?=[a-z]+ )", re.IGNORECASE)


def _without_fillers(text: str) -> str:
    """"I need to like send uh 200 dollars to um Ravi Kumar." When there's little else in it, they are only thinking."""
    rest = _FILLER.sub("", text)
    return rest if rest != text and len(rest.split()) > 5 else text


def _in_full(text: str) -> str:
    """"nah im good thx": he didn't follow that, twice."""
    for short, full in (*_SHORT_FORMS, *_AMOUNTS_TOO):
        text = short.sub(full, text)
    return text


_FORGET_THE_COIN = re.compile(  # "Never mind the bitcoin, send 100 dollars to Priya" calls nothing off.
    r"\b(?:never ?mind|forget(?: about)?|skip|drop|scrap) (?:the |that |my )?(bitcoins?|btc|ether|eth|ethereum|usd[tc]|coins?|crypto|swap)\b(?=\W+\w+\W+\w+)", re.IGNORECASE
)
_FORGET_ALL = re.compile(r"\b(?:forget(?: about)?|skip|drop|scrap) (?:the |that |my )(?:bitcoins?|btc|ether|eth|ethereum|usd[tc]|coins?|crypto|swap|transfer|payment)\b(?=\W*$)", re.IGNORECASE)
_CORRECT_IT_TO = re.compile(  # "Correct it" alone asks him to change it, and "up to 300" would be a limit.
    r"\bcorrect (?:it|that|this) to\b|\b(?:bump|raise|push|take|move|bring|put|increase|turn|round) (?:it|that|this|the amount)(?: back)? (?:up|down|off) to\b", re.IGNORECASE
)
_SCALE = {"hundred": 100, "thousand": 1000, "grand": 1000, "million": 1_000_000, "billion": 1_000_000_000}
_SCALES = "|".join(_SCALE)
_UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_OF_MONEY = r"(?:dollars?|bucks|usd[tc]?|grand|bitcoins?|btc|ether|eth|ethereum|tether)\b"
_COMMA_FOR_POINT = re.compile(rf"(?<![\d.,])(\d{{1,3}}),(\d{{1,2}})(?=\s*(?:k\b|{_SCALES}|{_OF_MONEY}))", re.IGNORECASE)  # "1,5 bitcoin".
_POINT_FOR_COMMA = re.compile(r"(?<![\d.,])(\d{1,3})((?:\.\d{3})+)(?=\s*(?:dollars?|bucks|usd)\b)", re.IGNORECASE)  # "2.500 dollars". Nobody sends half a cent.
_AFTER_A_COMMA = re.compile(rf"(?<![\d.,-])(?<!\d )(?:(\$\d), (\d{{3}})(?![\d.,]*\d)|(\d\d?), (\d{{3}})(?=\s*{_OF_MONEY}))", re.IGNORECASE)  # "2, 500 dollars".
_TWICE = re.compile(rf"(?<![\w.,-])(?<!\d )(\d{{3}}) (?=\1\s*{_OF_MONEY})(?!\d{{3}}\s*dollar (?:payments?|transfers?|bills?|gifts?))", re.IGNORECASE)  # "500 500 dollars".
_HUNDRED_TWICE = re.compile(rf"(?<![\w-])({'|'.join(_UNITS[1:10])})[\s-]\1[\s-]hundred\b", re.IGNORECASE)  # "Two two hundred" is 200 or 2,200.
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
_AFTER_POINT = rf"(?:oh|zero|{'|'.join(_UNITS[1:])}|{'|'.join(_TENS)})"
_SAID_POINT = re.compile(rf"(?<![\w.,$-])(zero|\d[\d,]*|{_WORDS})[\s-]point[\s-]({_AFTER_POINT}(?:[\s-]{_AFTER_POINT})*)\b", re.IGNORECASE)  # "One point two thousand", "ninety-nine point nine nine".
_ONLY_CENTS = re.compile(rf"(?<!dollars )(?<!dollar )(?:(?<!and )|(?<=^and ))(?<![\w.,$-])(\d[\d,]{{0,6}}|{_WORDS}) cents?\b", re.IGNORECASE)
_PLUS = re.compile(rf"(?<![\d.,])(\d[\d,]*(?:\.\d+)?)(?: dollars?| bucks)? (plus|minus|less) \$?(\d[\d,]*(?:\.\d+)?|{_WORDS})\b(?! ?%| percent)", re.IGNORECASE)  # "100 plus 50 dollars".
_HAS_A_SCALE = re.compile(rf"(?<![\w-])(?:an?|{_SAID})[\s-](?:(?:{_SAID})[\s-])?(?:hundred|thousand|million|grand)\b(?:(?:,? and |-and-|[\s-]|, )(?:{_SAID}|million|grand)\b)*", re.IGNORECASE)
_READ_OUT = re.compile(rf"(?<![\w.,-])(?:oh|zero|{_DIGIT}|\d)(?:[\s-](?:oh|zero|{_DIGIT}|\d)\b)+(?!\s*(?:hundred|thousand)\b)", re.IGNORECASE)  # "One oh five", and longer ones, which are left alone.
_IN_DIGITS = re.compile(  # "One oh oh dollars", "two five zero dollars".
    rf"(?<![\w.,-])(?<!hundred )(?<!thousand )(?<!\d )({_DIGIT}|[1-9])(?![\s-]\1\s*{_OF_MONEY})(?:[\s-](?:oh|zero|{_DIGIT}|\d)){{1,5}}(?=\s*{_OF_MONEY})", re.IGNORECASE
)
_AND_A_PART = re.compile(rf"(?<![\w.,$-])(an?|\d+|{_WORDS}) (?:dollars?|bucks?) and (a half|a quarter|three quarters)\b(?! (?:million|thousand|hundred|of|bitcoins?|btc|ether|eth)\b)", re.IGNORECASE)
_A_DOLLAR = re.compile(
    r"\b((?:send|sending|transfer|pay|wire|give|add|take off|take away|minus|plus|make it|only|just)(?: (?:him|her|them|only|just))?) (?:an?|another|one more) (?=(?:dollar|buck)\b\W*(?:$|[.,!?;]|(?:to|for|more|please|and|in|"
    r"from|now|then|off|only)\b))|^(\W*)(?:an?|one) (?=(?:dollar|buck)\W*(?:please\W*)?$)", re.IGNORECASE
)
_AND_A_HALF = re.compile(rf"(?<![\w.,-])(?:(?:an?|one|1) (thousand|grand|million) and a half\b|({_WORDS}|\d+) and a half(?= (?:dollars?|bucks?|to)\b|\W*$))", re.IGNORECASE)
_THOUSAND_FIRST = re.compile(rf"(?<![\w-])(?<!hundred )(?<!thousand )({_DIGIT})[\s-]({_DIGIT})[\s-]hundred\b{_IN_BILLS}", re.IGNORECASE)  # "Two five hundred".
_AND_A_FIGURE = re.compile(rf"(?<![\w-])((?:(?:an?|{_SAID})(?:[\s-]| and )){{1,6}}?(hundred|thousand))(?: and)?[\s-](\d{{1,3}}){_NOTHING_COUNTED}", re.IGNORECASE)  # "Two hundred and 50".
_AND_CENTS = re.compile(rf"(?<![\w.,-])(?<!\bbetween )\$?(\d[\d,]*|{_WORDS}) and (\d\d?|{'|'.join(_UNITS[1:])}|(?:{'|'.join(_TENS)})(?:[\s-](?:{_DIGIT}))?) cents?\b", re.IGNORECASE)  # "Two hundred fifty and fifty cents".
_EUROPEAN = re.compile(rf"(?<![\d.,])(\d{{1,3}}(?:\.\d{{3}})+),(\d\d)(?=\s*{_OF_MONEY})", re.IGNORECASE)  # "1.000,50 USDC".
_DOLLARS_IN_GROUPS = re.compile(r"\$(\d{1,3})((?: \d{3})+)(?=\.\d\d\b)")  # "$2 999.99".
_WITH_CENTS = re.compile(
    rf"(?<![\w.,-])\$?((?:an? )?(?:\d[\d,]*|{_WORDS})|an?) (?:dollars?|bucks?)(?:,?(?: and)? (\d\d?|{_WORDS}) cents?\b"  # "Forty dollars fifty cents".
    rf"| (\d\d|(?:{'|'.join(_UNITS[10:])}|{'|'.join(_TENS)})(?:[\s-](?:{_DIGIT}))?){_NOTHING_COUNTED}(?!\s*(?:dollar|buck)))", re.IGNORECASE,  # "40 dollars 50".
)


def _written(number: float) -> str:
    """2,000 for two thousand: with its comma, nobody takes it for the last four digits of a phone. "One thousand and one" may be their ID."""
    return (f"{number:.2f}" if 1000 < number < 1010 else f"{number:,.2f}").removesuffix(".00")


def _spoken(number: int) -> str:
    if number < 20:
        return _UNITS[number]
    if number < 100:
        return " ".join([_TENS[number // 10 - 2], *([_UNITS[number % 10]] if number % 10 else [])])
    return " ".join([_UNITS[number // 100], "hundred", *([_spoken(number % 100)] if number % 100 else [])])


def _worth(said: str) -> float:
    """"1,250", "forty", "a hundred" or "a"."""
    return (extract_numbers(said.replace("-", " ")) or [1.0])[0]


def _in_figures(match: re.Match[str]) -> str:
    """"One thousand, five hundred" was 500, and "three hundred, not two hundred" thirty thousand. What isn't a number any more stays as it is."""
    if _HUNDRED_TWICE.match(match[0]) or re.search(r"\b(?:thanks|thank you|one in) $", match.string[: match.start()], re.IGNORECASE):
        return match[0]  # "Thanks a million."
    if re.search(r"\b(?:for|to) $", match.string[: match.start()], re.IGNORECASE) and re.match(r"hundred|thousand", match[0], re.IGNORECASE):
        return match[0]  # "Send for thousand five hundred." He asks: it may be four of them.
    whole, part, before, end = 0, 0, "", 0
    good = comma = (0, 0)  # The number up to the last hundred or thousand, or up to a comma, and where it ends.
    for word in re.finditer(r"[A-Za-z]+", match[0]):
        said = word[0].lower()
        if said == "and":
            continue
        if "," in match[0][end : word.start()]:
            comma = (whole + part, end)
        if said in ("hundred", "thousand") and not before:
            part, before = 1, "one"  # "Thousand five hundred."
        if said in ("a", "an") and not before:
            part, before = 1, "one"
        elif said in _TENS or said in _UNITS[10:]:
            if before not in ("", "scale"):
                break
            part += 10 * (_TENS.index(said) + 2) if said in _TENS else _UNITS.index(said)
            before = "tens" if said in _TENS else "teens"
        elif said in _UNITS:
            if before not in ("", "scale", "tens"):
                break
            part, before = part + _UNITS.index(said), "one"
        elif said == "hundred" and before and before != "scale" and part < 100 or said in _SCALE and said != "hundred" and part and not 0 < whole < _SCALE[said] * 1000:
            if said == "hundred":
                part *= 100
            else:
                whole, part = whole + part * _SCALE[said], 0
            before, good = "scale", (whole + part, word.end())
        else:  # "A hundred, two hundred": the two belongs to the next one.
            (whole, end), part = good, 0
            break
        end = word.end()
    if not good[1]:  # "One two hundred dollar payment."
        return match[0][:end] + _HAS_A_SCALE.sub(_in_figures, match[0][end:])
    number, money = whole + part, re.compile(rf"\s*{_OF_MONEY}", re.IGNORECASE)
    if comma[1] and number > comma[0] and not (money.match(match[0][end:] + match.string[match.end() :]) or comma[0] % 1000 == 0 and number - comma[0] >= 100):
        number, end = comma  # "A hundred, twenty of it for Ada."
    unit = " dollars" if match[0][:end].lower().endswith("grand") and not money.match(match[0][end:] + match.string[match.end() :]) else ""
    return f"{_written(number)}{unit}{_HAS_A_SCALE.sub(_in_figures, match[0][end:])}"


def _in_one_number(text: str) -> str:
    """"6 thousand dollars" was a thousand, "1,5 bitcoin" fifteen and "forty dollars fifty cents" half a dollar. How an amount is written depends on
    who types it, or on what heard it."""

    def scaled(match: re.Match[str]) -> str:
        number, scale = match[1], match[2].lower()
        unit = " dollars" if scale == "grand" else ""
        if "." in number or unit:
            return _written(float(number) * _SCALE[scale]) + unit
        return f"{_spoken(int(number))} {scale}" if 0 < int(number) < 1000 else match[0]

    def part(match: re.Match[str]) -> str:
        scale = match[3].lower()
        share = {"half": 0.5, "three quarters": 0.75}.get((match[1] or "").lower(), 0.25) if match[1] else 0.5 + (int(match[2]) if match[2].isdigit() else _UNITS.index(match[2].lower()))
        return f"{_written(share * _SCALE[scale])}{' dollars' if scale == 'grand' else ''}"

    def goes_on(match: re.Match[str]) -> bool:
        """"Point one oh five bitcoin", from the "one"."""
        return bool(re.search(rf"\b(?:point|oh|zero|{_DIGIT})[\s-]$", match.string[: match.start()], re.IGNORECASE))

    def read_out(match: re.Match[str]) -> str:
        first, *middle, last = re.split(r"[\s-]", match[0].lower())
        if goes_on(match):
            return match[0]
        if middle not in (["oh"], ["zero"]) or {first, last} & {"oh", "zero"}:
            return match[0]  # An ID, or a phone number.
        return str(int(_worth(first)) * 100 + int(_worth(last)))

    def after_point(said: str) -> str:
        words = re.split(r"[\s-]", said.lower())
        return "".join(
            "0" if word in ("oh", "zero") else str(_UNITS.index(word)) if word in _UNITS else str(_TENS.index(word) + 2) + ("" if after in _UNITS[1:10] else "0") for word, after in zip(words, [*words[1:], ""])
        )

    def in_digits(match: re.Match[str]) -> str:
        return match[0] if goes_on(match) else "".join("0" if digit in ("oh", "zero") else str(_UNITS.index(digit)) if digit in _UNITS else digit for digit in re.split(r"[\s-]", match[0].lower()))

    def added(match: re.Match[str]) -> str:
        first, second = _worth(match[1]), _worth(match[3])
        total = first + second if match[2].lower() == "plus" else first - second
        return _written(total) if total > 0 else match[0]

    def and_a_half(match: re.Match[str]) -> str:
        if not match[1]:
            return f"{_worth(match[2]) + 0.5}"
        return f"{_written(_SCALE[match[1].lower()] * 1.5)}{' dollars' if match[1].lower() == 'grand' else ''}"

    def and_a_figure(match: re.Match[str]) -> str:
        return _written(_worth(match[1]) + int(match[3])) if int(match[3]) < _SCALE[match[2].lower()] else match[0]

    def and_cents(match: re.Match[str]) -> str:
        if re.search(r"(?:hundred|thousand)$", match[1], re.IGNORECASE) and not match[2].isdigit():
            return match[0]  # "A hundred and fifty cents": it goes on with the same number.
        return f"{_worth(match[1]) + _worth(match[2]) / 100:,.2f} dollars"

    def with_cents(match: re.Match[str]) -> str:
        cents = _worth(match[2] or match[3])
        return f"{_worth(match[1]) + cents / 100:,.2f} dollars" if cents < 100 else match[0]

    text = re.sub(r"(?<![\w.])(\$?)\.(?=\d)", r"\g<1>0.", re.sub(r"\d{16,}", lambda match: match[0][:15], text))
    text = _EUROPEAN.sub(lambda match: f"{match[1].replace('.', ',')}.{match[2]}", _DOLLARS_IN_GROUPS.sub(lambda match: f"${match[1]}{match[2].replace(' ', ',')}", text))
    text = _AND_CENTS.sub(and_cents, text)
    text = re.sub(r"^(\W*\d\d?), (?=\d{3}\W*$)", r"\1,", text)  # "1, 200", when he asks how much.
    text = _TWICE.sub("", _AFTER_A_COMMA.sub(lambda match: f"{match[1] or match[3]},{match[2] or match[4]}", text))
    if not re.search(r"\bhow (?:many|much)\b|\brate\b", text, re.IGNORECASE):  # "How many rupees if I send a dollar?"
        text = _A_DOLLAR.sub(lambda match: f"{match[1] or match[2]} 1 ".lstrip(), text)
    text = _APOSTROPHES.sub(lambda match: re.sub("['’]", ",", match[0]), _PENSION.sub("pension", text))
    text = _FIGURE_K.sub(lambda match: match[1] + _written(float(match[2].replace(",", "")) * 1000), _COMMA_FOR_POINT.sub(r"\1.\2", text))
    text = _FIGURE_POINT.sub(r"\1.\2", _SAID_K.sub(r"\1 thousand", text))
    text = _SAID_POINT.sub(lambda match: f"{_worth(match[1]):.0f}.{after_point(match[2])}", text)
    text = _AND_A_PART.sub(lambda match: f"{_worth(match[1]) + {'a half': 0.5, 'a quarter': 0.25}.get(match[2].lower(), 0.75):.2f} dollars", _IN_DIGITS.sub(in_digits, text))
    text = _AND_A_HALF.sub(and_a_half, _READ_OUT.sub(read_out, text))
    text = _POINT_FOR_COMMA.sub(lambda match: match[1] + match[2].replace(".", ","), text)
    text = _IN_GROUPS.sub(lambda match: match[1] + match[2].replace(" ", ","), text)
    text = _FRACTION.sub(lambda match: f"{int(match[1] or 0) + int(match[2]) / int(match[3]):.4f}".rstrip("0"), text)
    text = _AND_THE_REST.sub(lambda match: _written(int(match[1]) * 1000 + int(match[2])), _PARTS_OF.sub(part, text))
    text = _FIGURE_TENS.sub(lambda match: f"{_UNITS[int(match[1])]} ", _FIGURE_SCALE.sub(scaled, text))
    text = _HAS_A_SCALE.sub(_in_figures, _AND_A_FIGURE.sub(and_a_figure, _THOUSAND_FIRST.sub(lambda match: match[0] if match[1].lower() == match[2].lower() else f"{match[1]} thousand {match[2]} hundred", text)))
    text = _ONLY_CENTS.sub(lambda match: f"{_written(_worth(match[1]) / 100)} dollars", _WITH_CENTS.sub(with_cents, text))
    return _PLUS.sub(added, text)


# No exact amount, so he asks. "A couple hundred", or "twelve fifty": is that $12.50 or $1,250? He had added it up, to $62.
ROUGHLY = re.compile(
    r"\b\d+(?:\.\d+)? mil\b|\b(?:couple|few|several|some)(?: of)? (?:hundreds?|thousands?|bucks|dollars|grand)\b|\b(?:hundreds|thousands) of\b|\bbetween \$?[\w,.]+(?: \w+)? and \$?\w|"
    r"\b(?:to|too|for|ate) (?:hundred|thousand)\b|"  # "Send for thousand": it may be four of them.
    r"(?<!from )(?<![\d/.,-])(?!50 ?/ ?50)\$?\d[\d,]{1,5}(?: dollars| bucks)?(?: ?[-–/] ?| to )\$?\d[\d,]{1,5}(?=\s*(?:dollars?|bucks|usd|to|for)\b|\W*$)|(?:\d|\b(?:hundred|thousand|dollars|bucks)) or so\b|"
    rf"\b({_DIGIT}) \1 (?={_OF_MONEY}|hundred\b)|\d(?: dollars| bucks)? and another \$?(?:\d|(?:{_SAID})\b)", re.IGNORECASE
)
_TWO_DIGITS = rf"(?:{'|'.join(_UNITS[10:])}|(?:{'|'.join(_TENS)})(?:[\s-](?:{_DIGIT}))?|[1-9]\d)"
IN_PAIRS = re.compile(rf"(?<![\w.,$-])(?<!hundred )(?<!thousand )(?<!point )({_TWO_DIGITS})[\s-]({_TWO_DIGITS}|(?:oh|zero)[\s-](?:{_DIGIT}))(?![\w-]){_NOTHING_COUNTED}", re.IGNORECASE)


def in_pairs(said: str) -> list[str]:
    """"Forty-four twelve" as the four digits it may stand for."""
    return [f"{_worth(pair[1]):.0f}{sum(extract_numbers(pair[2].replace('-', ' '))):02.0f}" for pair in IN_PAIRS.finditer(said)]


def readings(said: str) -> list[float]:
    """"Is that $12.50, or $1,250?", he may ask."""
    twice = [_UNITS.index(pair[1].lower()) for pair in _HUNDRED_TWICE.finditer(said)]
    return [float(digits) / by for digits in in_pairs(said) for by in (1, 100)] + [value for digit in twice for value in (digit * 100.0, digit * 1100.0)]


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
    r"\b(?:thank|bless|oh my|my|dear|good) (?:god|lord|goodness|heavens?)\b|\bgod bless(?: you)?\b|"
    r"(?<!by )(?<!by a )(?<!add )(?<!add a )(?<!plus )\b(?:100|(?:a |one )?hundred) ?(?:percent\b|%)(?! (?:of|more|less|extra|on top)\b)",  # "Yes, 100 percent."
    re.IGNORECASE,
)
_ONE = r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)"
_NUM = rf"(?:\d[\d,]*(?:\.\d+)?|{_ONE}(?:[\s-]{_ONE})*)"
NUMBER = _NUM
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
    # What they think the fee is: "with the 5 dollar fee".
    rf"(?:\$\s?|\b){_NUM}(?:[\s-](?:dollars?|cents?|bucks?))?[\s-]fees?\b(?! (?:free|included))|"
    # How long, how often, how many of something.
    rf"\b{_NUM}[\s-]+(?:business |working |calendar |more |other |different |whole |full |last |of (?:the|those|these|my|your) )*(?:ways?|options?|routes?|times?|days?|weeks?|months?|years?|hours?|minutes?|"
    rf"mins?|seconds?|secs?|moments?|"
    r"people|persons?|accounts?|cards?|phones?|jobs?|banks?|apps?|dogs|cats|cars|transfers?|payments?|kids|children|questions?|numbers?|steps?|things?|friends|sisters|brothers|sons|daughters|grandchildren|goes|parts|halves|installments?|instalments?|chunks|percent|"
    r"digits|letters|words|countries|coins in|o'clock|am|pm|a\.m\.|p\.m\.|tickets?|stars?|degrees|boxes|bags|books|rooms|nights?|meals?|seats?|copies|pieces|items|guests|miles|km|kilomet\w+|kilos|points|thanks|apologies|reasons|at home)\b|"
    rf"\b(?:the |both |all )?{_NUM} (?:out )?of (?:us|them|you|{_NUM})\b|\bhigh five\b|\b(?:one by one|two by two|twenty[- ]four[- ]seven)\b|"
    rf"\b(?:half past|(?:a )?quarter (?:to|past|after)|(?:five|ten|twenty) (?:to|past)) {_HOUR}\b|\b(?:there|here|home|back|done|arrives?|(?:need|want|get) it) by {_HOUR}(?: (?:am|pm))?\b{_NO_MONEY}|"
    rf"(?<![\d.,/])\d{{1,2}}/\d{{1,2}}(?:/\d{{2,4}})?(?![\d/]){_NO_MONEY}|\b(?:live|lives|living|stay|staying) (?:at|on|in) (?:number )?{_NUM}\b{_NO_MONEY}|\b(?:at|to) \d+ (?-i:[A-Z][a-z]+) (?:street|st|road|rd|avenue|ave|lane|drive|way|court|place)\b|"
    rf"\b(?:first|last|next|other|all|only(?! \w+\W*$)) (?:two|three|four|five|ten|[2-9])\b{_NO_MONEY}|\b\d+(?:st|nd|rd|th)\b|\b(?:in|since|from|until|till|back in|around) (?:19|20)\d\d\b{_NO_MONEY}|"
    # What it was another time: "last time it was 200 dollars".
    rf"\blast (?:time|month|week|year),? (?:it was|that was|i (?:sent|paid|gave)(?: (?:him|her|them))?|we (?:sent|paid)) (?:about |around |only |just )?\$?{_NUM}\b(?:\s*(?:dollars?|bucks|usd))?|"
    # What they'd write on it.
    r"\b(?:invoice|reference|ref|order|case|ticket|flight|room|apartment|apt|account|iban|routing|zip|extension|ext|gate|chapter|page|bus|unit|suite|house|agent|route|version|press|flat|channel|level|grade|floor|exit|seat|table|platform|door|option|step|part|terminal|highway|interstate|building|block|lane|number(?! is\b))\b(?: (?:number|no\.?|is|code|the)|:|#)*\s*#?[a-z]{0,3}-?\d[\w-]*"
    rf"(?![\w-]){_NO_MONEY}",
    re.IGNORECASE,
)


_A_MULTIPLE = re.compile(r"\b(?:times|parts|goes|halves|percent)\b", re.IGNORECASE)
_FOREIGN_MONEY = (
    r"(?:euros?|eur|pounds?(?: sterling)?|quid|gbp|pesos?|naira|rupees?|rupiah|shekels?|yen|francs?|yuan|rubles?|reais|lira|zloty|won|dong|rand|lari|hryvnias?|ngultrum|"
    r"(?:australian|aussie|canadian|singapore|hong kong|new zealand) dollars?|(?-i:CAD|AUD|NZD|SGD|HKD|EUR|GBP|CHF|JPY|INR|MXN|COP|NGN|PLN|ILS|ZAR|BRL|PHP))"
)
_IN_OTHER_MONEY = re.compile(
    rf"\b{_NUM}\s*(?:k\s+)?(?:(?!to |into |in )[a-z]+ )?{_FOREIGN_MONEY}\b|[€£₪₹¥₦]\s?\d[\d,.]*(?:k\b)?|(?<![a-z])(?:C|CA|A|AU|NZ|S|SG|HK)\$\s?\d[\d,.]*(?:k\b)?|\b(?-i:CAD|AUD|NZD|SGD|HKD|EUR|GBP|CHF|JPY|INR|MXN|COP|NGN|PLN)\s?\d[\d,.]*",
    re.IGNORECASE,
)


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


# What they have, earn or spent, what something costs, and what they sent another time: "I have two accounts", "last week it cost me 3 dollars".
_THINGS = (
    r"(?:rent|salary|wages?|paycheck|pay|pension|income|bills?|mortgage|tuition|invoice|balance|savings|debts?|groceries|lunch|dinner|tickets?|flights?|insurance|tax(?:es)?|medicine|deposit|fees?|hotel)"
)
_A_REMARK = re.compile(
    rf"\W*(?:(?:well|oh|and|but|so|look|listen|because|since|also|yes|no|sorry|okay|ok)\W+)*(?:"
    rf"(?:i|we)(?: (?:only|just|still|already|also|now|really|once|usually|normally|always))*(?:'ve got|'ve| have got| have| got| had| own| hold| earn| make| made| get| spent| spend| paid| pay| saved| sent| transferred| wired| gave)\b"
    rf"(?: (?!to\b)[\w'-]+){{0,4}}? (?:\$?{_NUM}\b|(?:half )?an? (?:bitcoin|btc|ether|eth)\b)|(?:(?:the )?(?:bitcoin|btc|ether|eth|ethereum|price|rate|market))(?:'s| is| was| went)\b[^\d]{{0,20}}\$?{_NUM}\b|"
    rf"(?:my|his|her|their|our|the) (?:[\w'-]+ ){{0,2}}?{_THINGS}(?:'s| is| was| are| were| costs?| comes? to| went up to)(?: [\w'-]+){{0,2}}? \$?{_NUM}\b|"
    rf"(?:[\w'.-]+ ){{1,3}}?(?:cost|costs|charged?|charges|owes|earns|(?:gave|lent|paid|sent) (?:me|us))\b(?: (?:me|us|him|her|them|about|around|only|just|like|over|almost))* \$?{_NUM}\b|"
    rf"(?:my|the|your|another) (?:\w+ )?(?:bank|place)s? (?:wants?|wanted|asks?|asked|takes?|took)\b[^\d]{{0,20}}\$?{_NUM}\b|there(?:'s| is| are) (?:only |just |about )?{_NUM} of (?:us|them)\b|"
    rf"(?:my|his|her|our) (?:\w+ )?\w+ (?:sent|paid|gave|earns|got|has|had)\b[^\d]{{0,20}}\$?{_NUM}\b|"
    rf"(?:last (?:time|week|month|year|night)|yesterday|the other day|the first time|another time)\b.*?\$?{_NUM}\b)", re.IGNORECASE
)
_THEY_WANT = re.compile(rf"\W*(?:(?:well|oh|and|but|so|because|since)\W+)*(?:[\w'.-]+ ){{1,3}}?(?:wants?|wanted|asks? for|asked (?:me )?for|needs?|needed)\b[^\d]{{0,20}}\$?{_NUM}\b", re.IGNORECASE)
_FOR_SOMEBODY = re.compile(r"\bto (?:send|transfer|wire|give|pay|buy|sell|swap|get|move)\b|\b(?:for|to) (?:(?-i:[A-Z])|(?:my|our|his|her|him|them)\b)|\bin mind\b|\bworth\b", re.IGNORECASE)
_NEXT_CLAUSE = re.compile(r"[,.](?!\d)|[;:!?]|\b(?:but|so|because|then|this time)\b|\band\b(?= (?:i|we|please|send|transfer|pay|wire|buy|sell|swap|my|he|she|they|it|last|now)\b)", re.IGNORECASE)


def without_remarks(text: str, at_hand: bool = False) -> str:
    """"I have 1,500 dollars, send 200 to Priya": without the 1,500. The only sum they name is the one they mean, unless there's one already."""
    text = text.replace("\u2019", "'")
    ends = [0, *(cut.end() for cut in _NEXT_CLAUSE.finditer(text)), len(text)]
    clauses = [text[start:end] for start, end in zip(ends, ends[1:])]
    clauses = [" " * len(clause) if _A_REMARK.match(clause) and not _FOR_SOMEBODY.search(clause) else clause for clause in clauses]
    asks = [bool(re.search(r"\b(?:send|transfer|wire|buy|sell|swap|make it)\b", clause, re.IGNORECASE) and extract_numbers(clause)) for clause in clauses]
    if any(asks):  # "She wants 300, but send her 250." "The fee can't be over 2 dollars."
        clauses = [" " * len(clause) if not one and (_THEY_WANT.match(clause) or re.search(r"\bfees?\b", clause, re.IGNORECASE) and "?" not in clause and extract_numbers(clause)) else clause for clause, one in zip(clauses, asks)]
    kept = "".join(clauses)
    return kept if kept == text or at_hand or extract_numbers(kept) else text


_STREET = re.compile(r"\b\d+[a-z]? (?:(?-i:[A-Z])[\w'-]+ ){1,3}(?:street|st|road|rd|avenue|ave|lane|ln|drive|way|court|place|boulevard|blvd|square|terrace|crescent)\b", re.IGNORECASE)  # "I live at 12 Elm Street."
_ACCOUNT_NUMBER = re.compile(  # "IBAN GB29 NWBK 6016 1331 9268 19", "his account is 1331 9268". Not "the account is 1001 4412", which may be theirs.
    r"\b[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]{4}){2,7}(?:[ -]?[A-Z0-9]{1,4})?\b|\biban\b(?:[^,.;?!]*\d)?|"
    r"\b(?:his|her|their|the|recipient's|bank) (?:bank )?(?:account|acct|routing|card)(?: (?:number|no\.?))?(?:'s| is|:)?\s*(?!10\d\d\b)(?=(?:[ -]?\d){7})[\d -]+\d|"
    r"(?<=, )(?:account|acct|card)(?: (?:number|no\.?))? (?:ending|ends)(?: (?:in|with))? \d{4}\b|"
    r"\bmy (?:\w+ )?(?:card|visa|mastercard|bank account|checking|savings)(?: account)? (?:ending|ends)(?: (?:in|with))? \d{4}\b", re.IGNORECASE
)
_SENDS_TO = re.compile(r"\b(?:send|transfer|wire|pay|put|to|for)\b", re.IGNORECASE)


def without_account_numbers(text: str) -> str:
    def blank(said: re.Match[str]) -> str:
        ending = re.search(r"\bend(?:ing|s)\b", said[0], re.IGNORECASE)
        return said[0] if ending and not (_SENDS_TO.search(text[: said.start()]) or said[0].lower().startswith("my")) else " " * len(said[0])  # "I'm Tom, account ending 1188" says who they are.

    return _STREET.sub(lambda said: " " * len(said[0]), _ACCOUNT_NUMBER.sub(blank, text))


_BY_HOW_MUCH = re.compile(  # "Add 50." "50 more." "Take 20 off." "Raise it by 100."
    rf"(?P<up>\b(?:add|plus|throw in|chuck in|put in)\s+(?:another\s+|an extra\s+)?|^\W*(?:(?:yes|ok|okay|actually|maybe)\W+)*(?:and|(?:and |make it )?another)\s+(?=\$?{_NUM}(?:\s*(?:dollars?|bucks|usd))?(?:\W+(?:on top|please|then|too|as well))*\W*$)|\b(?:raise|increase|up|bump) (?:it|that|this|the amount)(?: up)? by\s+)(?P<more>\$?{_NUM})\b|"
    rf"(?P<down>\b(?:take off|take away|take out|knock off|remove|minus|subtract|deduct|less(?! than))\s+|\b(?:lower|reduce|cut|drop|decrease|bring) (?:it|that|this|the amount)(?: down)? by\s+)(?P<less>\$?{_NUM})\b|"
    rf"(?<![\w$.,])(?P<extra>\$?{_NUM})(?P<unit>\s*(?:dollars?|bucks|usd))? (?P<which>more|extra|on top|less|off|away)\b(?! than)", re.IGNORECASE
)
HALF_OF_IT = re.compile(  # Of the amount they are talking about. Not "I only heard half of that", and not half an hour.
    r"(?<!heard )(?<!missed )(?<!caught )(?<!catch )(?<!got )(?<!get )(?<!understood )(?<!understand )\bhalf (?:of )?(?:that|it|(?:the|that) amount|the coins|as much|as many)\b|\bhalf now\b|\bcut (?:it|that) (?:in|by) half\b|\bhalve (?:it|that)\b|"
    r"^\W*(?:(?:no|yes|but|just|only|make it|make that|actually|wait|ok|okay|well|send|sell|buy|swap|do|let's do|let's say)\W+)*half(?: then| instead| please| is (?:enough|fine|okay|plenty)| (?:would|will) (?:do|be (?:enough|fine|okay|plenty)))?\W*$", re.IGNORECASE
)
DOUBLE = re.compile(r"\b(?:double|twice|2x) (?:that|it|the amount|as much)\b|^\W*(?:(?:no|make it|actually|wait|ok|okay|send)\W+)*double(?: please| instead)?\W*$", re.IGNORECASE)


_OF_WHAT = r"(?:that|it|the amount)\b"
_THEN = r"(?=\W*(?:$|[.,!?;]|(?:please|then|now|instead|to|for)\b))"  # "I've told you three times that I want 200."
_PART_NAMES = {"quarter": 0.25, "third": 1 / 3, "fifth": 0.2, "tenth": 0.1}
_TIMES_IT = re.compile(
    rf"\b(?P<triple>triple|treble) {_OF_WHAT}|^\W*(?:(?:no|make it|actually|wait|ok|okay|send)\W+)*(?P<only>triple)(?: please| instead)?\W*$|\b(?P<times>{_NUM}) times (?:that|it|the amount|as much|more)\b{_THEN}|"
    rf"(?<!heard )(?<!caught )(?<!got )\b(?:(?P<many>an?|one|two|three) )(?P<part>{'|'.join(_PART_NAMES)})s? (?:(?:of )?{_OF_WHAT}|(?P<on_top>more)\b)|(?P<again>\bhalf (?:as (?:much|many) )?again\b)|"
    r"(?P<longer>\b(?:add|one more|another|an extra)\s+(?:a |another |one more |an extra )?zero\b(?! too many)|\b(?:missed|missing|forgot|left (?:out|off)) (?:a|one) zero\b)|"
    r"(?P<shorter>\b(?:take|knock|drop|remove|delete|lose)(?: off| away)? (?:a|one|the|the last|that|the extra) (?:last )?zero\b|\b(?:one|a) zero (?:too many|less|fewer)\b|\bone too many zeros?\b)", re.IGNORECASE
)
_PERCENT = re.compile(
    rf"(?:\b(?P<up>add|plus|throw in|raise|increase|up|bump)|\b(?P<down>take off|take away|knock off|minus|subtract|deduct|less|lower|reduce|cut|drop|decrease))(?: (?:it|that|this|the amount))?(?: up| down)?(?: by)?(?: another)? "
    rf"(?P<by>{_NUM}) ?(?:%|percent)|\b(?P<much>{_NUM}) ?(?:%|percent) (?P<which>more|extra|on top|higher|less|off|lower|of {_OF_WHAT})", re.IGNORECASE
)
_ABOUT_A_PERCENT = re.compile(r"\b(?:fees?|charges?|rates?|tax\w*|interest|discount|cheaper|market|price|limit)\b", re.IGNORECASE)


def by_what(text: str) -> float:
    """"Half of that", "double it", "ten percent more": what the amount before is multiplied by, or nothing."""
    if HALF_OF_IT.search(text) and not re.search(r"\bagain\b", text, re.IGNORECASE) and not extract_numbers(text):
        return 0.5
    if DOUBLE.search(text):
        return 2.0
    if (said := _PERCENT.search(text)) and not ("?" in text or _ABOUT_A_PERCENT.search(text)):
        share = _worth(said["by"] or said["much"]) / 100
        which = (said["which"] or "").lower()
        return share if which.startswith("of") else max(0.0, 1 - share) if said["down"] or which in ("less", "off", "lower") else 1 + share
    said = _TIMES_IT.search(text)
    if not said or re.search(r"\$|\d{2}", text[: said.start()] + text[said.end() :]):
        return 0.0  # "Triple that, 600": the number they say counts.
    if said["times"]:
        return _worth(said["times"])
    if said["part"]:
        return bool(said["on_top"]) + _PART_NAMES[said["part"].lower()] * {"two": 2, "three": 3}.get(said["many"].lower(), 1)
    return 3.0 if said["triple"] or said["only"] else 1.5 if said["again"] else 10.0 if said["longer"] else 0.1


# They only say that it's to be another amount, so he asks which. He had read the same one back again.
ANOTHER_AMOUNT = re.compile(
    r"\b(?:a )?(?:different|another|other|new|smaller|bigger|larger|lower|higher) (?:amount|sum|figure)\b|\bwrong (?:amount|sum|figure)\b|\b(?:amount|sum|figure)(?:'s| is| was) (?:wrong|not right|incorrect|off)\b|"
    r"\b(?:change|correct|fix) the (?:amount|sum|figure)\b|\bnot (?:that|so|as|this) (?:much|many|little)\b|"
    r"^\W*(?:(?:no|yes|but|just|only|make it|make that|actually|wait|ok|okay|well|send|sell|buy|maybe|can we do|let's do|let's say|i want|i said)\W+)*(?:a (?:bit|little|lot)|slightly|some|even|much)?\s*(?:more|less)(?: please| then| than that)?\W*$|"
    r"\b(?:raise|lower|increase|reduce|round) (?:it|that|the amount)(?: up| down| a (?:bit|little))*\W*$", re.IGNORECASE
)


LESS_THE_FEE = re.compile(r"\b(?:less|minus) (?:the|a|your) fee\b", re.IGNORECASE)


def by_how_much(text: str) -> float:
    """How much more or less they say, or nothing: "add 50 dollars", to 200, made it 50."""
    if "?" in text and not re.search(r"\b(?:can|could|would) (?:you|we|i)\b", text, re.IGNORECASE):
        return 0.0
    all_said = []
    for said in _BY_HOW_MUCH.finditer(without_asides(text)):
        numbers = extract_numbers(said["more"] or said["less"] or said["extra"])
        if not numbers or numbers[-1] == 1 and (said["extra"] and not said["unit"] or (said["more"] or "").lower() == "one"):
            continue  # "One more" is another transfer, and so is "another one".
        less = said["less"] or (said["which"] or "").lower() in ("less", "off", "away")
        all_said.append(-numbers[-1] if less else numbers[-1])
    corrected = re.search(r"\b(?:no|wait|sorry|actually|i mean|i meant)\b", text, re.IGNORECASE)
    return (all_said[-1] if corrected else sum(all_said)) if all_said else 0.0  # "Add 50, no, add 60."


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
    r"^\W*(?:(?:and|so|hi|hello|hey|please)\W+)*(?:was|were) (?:my|the|that|his|her) (?:\w+ )?(?:payment|transfer)s?\b|\bdid [^.?!]{1,30}? (?:get|receive) (?:her|his|their|the|my) (?:\$?\d|money\b|cash\b|payment\b|transfer\b)|"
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
    if _WANTS_BACK.search(text) and not re.search(r"\b(?:can|could|would) (?:i|you)\b|(?:\bwill|'ll|\bgoing to) (?:give|pay|get|send|have)\b", text, re.IGNORECASE):
        return "back"
    return "out" if any(asks.search(text) for asks in (_ARRIVED, _IF_IT_CAME, _IS_IT_SENT, _THE_ONE_TO, _WAS_THERE_ONE)) else ""


_DONT_SEND = re.compile(r"\b(?:don't|do not|dont|never|not going to|won't) (?:want to |wanna |you )?(?:send|transfer|wire|pay)\b(?! (?:until|before|without|it to|to|that to|them to)\b)", re.IGNORECASE)


def wants_nothing_sent(text: str) -> bool:
    """"Don't send 100 dollars to Priya", and not "I don't want to send dollars, I want to send bitcoin"."""
    text = text.replace("\u2019", "'")
    said = _DONT_SEND.search(text)
    return bool(said) and not re.search(r"\b(?:but|instead|rather|i want|i'd like|send|make it|use|buy|sell|swap)\b", text[said.end() :], re.IGNORECASE)
