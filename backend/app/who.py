"""Who the caller says they are. The money rules and the script both read it here, so they can't disagree.

Once a caller is verified, the account stays open for them and for nobody else. When they turn out to be another customer,
or somebody else has the phone now, the rules forget the first one, and he asks again.
"""

from __future__ import annotations

import re

from app.policy import caller_digit_stream, digits_misheard

CUST = re.compile(r"(?:\bcust(?:omer)?\b[^\d$]{0,30}?|\bc[\s-]*)(\d{4})(?!\d)", re.IGNORECASE)
ID = re.compile(r"(?:\bcust(?:omer)?\b|\bc(?=[\s-]*\d)|\bid\b|\baccount\b)[^\d$]{0,30}?(\d{4})(?!\d)", re.IGNORECASE)
PHONE = re.compile(r"(?:\blastfour\b|\b(?:tele)?phone\b|\bmobile\b|\bending\b|\bdigits\b)[^\d$]{0,30}?(\d{4})(?!\d)", re.IGNORECASE)
PAYMENT = re.compile(r"\bpay(?:ment)?(?: number)?[-\s#]*(\d{5})\b(?!\s*(?:dollars?|bucks|usd)\b)", re.IGNORECASE)
# "My phone is 917 555 4412", with all of its digits, and "4412 is my phone".
_WHOLE_PHONE = re.compile(r"(?<![\d$.,-])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?(\d{4})(?![\d.,]*\d)(?!\s*(?:dollars?|bucks|usd)\b)")
_NO_NUMBER_AFTER = r"(?![^.?!]{0,20}\d)"  # In "1004 phone 1188" the word goes with the second.
_PHONE_FIRST = re.compile(rf"(?<![\d$.,])(\d{{4}})(?=(?:'s| is| are|,)? (?:for )?(?:my |the )?(?:phone|lastfour|digits|cell|mobile)\b{_NO_NUMBER_AFTER})", re.IGNORECASE)
_ID_FIRST = re.compile(rf"(?<![\d$.,])(1\d{{3}})(?=(?:'s| is|,)? (?:for )?(?:my |the )?(?:customer|cust|id)\b{_NO_NUMBER_AFTER})", re.IGNORECASE)
LIKE_AN_ID = re.compile(r"(?<![\d$.,])10\d\d(?![\d.,]*\d)")  # As on the page: CUST-1001. It tells two unnamed numbers apart, and no more.
IN_PAIRS = re.compile(r"(?<![\d$.,:-])(\d{2})[\s:](\d{2})(?![\d.,:]\d|\d)(?!\s*(?:dollars?|bucks|usd|cents?|minutes|hundred)\b)", re.IGNORECASE)
ONLY_ID = re.compile(r"(?:\W|\d|\b(?:and|then|my|the|phone|lastfour|digits|number|is|it|it's|its|that|ends?|ending|in|with|no|uh|um|pin|code|of|last|four|are|cell|mobile)\b)*", re.I)

_DIGIT = (
    r"(?:zero|oh|o|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|double|\d)"
)
_SPOKEN_DIGITS = re.compile(rf"\b{_DIGIT}(?:[\s,-]+{_DIGIT}){{2,}}\b(?![\s-]*(?:hundred|thousand|dollars?|bucks|cents?))", re.IGNORECASE)
# "Take it from my account, 2500 dollars" names no customer.
_CUSTOMER = re.compile(
    r"(?:(?:\bcust(?:omer)?\b|\bid\b)[^\d$]{0,30}?|\bc[\s-]*(?=\d))(\d{4})(?!\d)(?!\s*(?:dollars?|bucks|usd[ct]?)\b)|"
    r"\baccount (?:number |id )?(?:is )?(\d{4})(?!\d)(?!\s*(?:dollars?|bucks|usd[ct]?|to|in|for)\b)",
    re.IGNORECASE,
)
_KIN = r"(?:wife|husband|partner|mom|mum|mother|dad|father|son|daughter|brother|sister|parents?|friend|boss|grandma|grandpa|aunt|uncle|cousin)"
_ROLE = (
    rf"(?:{_KIN}|spouse|fianc[eé]e?|girlfriend|boyfriend|grandson|granddaughter|nephew|niece|kid|child|guardian|roommate|flatmate|neighbou?r|colleague|"
    r"co-?worker|buddy|mate|assistant|secretary|manager|carer|caregiver|nurse|helper|lawyer|accountant|driver)"
)
_NAME = r"[A-ZÀ-Þ][\w'’-]+"
_ONE_OF_THEM = rf"(?:(?i:my {_ROLE}|him|her|them)|{_NAME})"
_NO_THING = r"(?!['’]s)(?! (?i:\w+ )?(?i:names?|numbers?|address|details|id|phone|last|first|money|account|email|bank)\b)"
# Somebody else has the phone now, or is about to. In doubt he asks who it is once more: a stranger must never hear what the one before may.
_NEW_VOICE = re.compile(
    # "This is his wife." "I'm Alex's assistant." "I'm a friend of his."
    rf"\b(?i:i'm|i am|im|this is|it's|its|it is|hi|hello|hey)\b,? (?i:actually |now |also |just |only |really )*(?:(?i:his|her|their)|{_NAME}['’]s|(?i:the (?:man|woman|guy|lady|caller|customer|owner)'s)) (?:\w+ )?(?i:{_ROLE})\b|"
    rf"\b(?i:i'm|i am|im|this is) (?i:a |the |one )?(?i:{_ROLE}) of (?:(?i:his|hers|theirs)|{_NAME})|"
    # The phone changes hands.
    r"\b(?i:gave|give|giving|given|pass|passed|passing|hand|handed|handing|took|take|taking|taken|got|get|have|has|had|using|found|picked up|pick up|grabbed|stole|borrowed|holding)\b"
    rf"(?:(?!\b(?i:last|four|digits?|numbers?|id|ends?|ending|my)\b)[^.?!]){{0,28}}?\b(?i:(?:the|his|her|their|this|that) (?:\w+ )?(?:phone|call|mobile|cell)|(?:the|this) line)\b(?! (?i:numbers?|digits|bill|company|ends?|is))|"
    rf"\b(?i:put|putting|get|getting) {_ONE_OF_THEM}(?i: back)? (?i:on)\b(?! (?i:hold|the list|a plane))|"
    rf"\b(?i:hand|handing|handed|pass|passing|passed|turn|turning|turned) (?i:you |the call |the phone |this |things |over |across |back )*(?i:to) (?:{_ONE_OF_THEM}|(?i:somebody|someone|the next))\b|"
    rf"\b(?i:give|giving|gave) (?i:you|the phone|the call|you over|the phone over)(?i: over)? (?i:to )?(?!(?i:them)\b){_ONE_OF_THEM}\b{_NO_THING}|\b(?i:gave|given|giving|handed|handing|passed|passing) (?i:my|the) phone to\b|"
    rf"\b(?i:let) {_ONE_OF_THEM} (?i:talk|speak|continue|take over|finish|explain|handle|do|go on|tell you|have a)\b|"
    rf"\b(?i:here(?:'s| is| comes|s)) (?:(?i:my |his |her )(?i:{_ROLE})|(?i:he|she)|{_NAME})\b(?!['’]s| {_NAME}){_NO_THING}(?! (?i:in|at|from|who|the)\b)|"
    rf"\b(?i:my {_ROLE})(?i:'s| is| will| wants?| would| has| can| needs?|'ll| here)*\b[^.?!]{{0,24}}\b(?i:tak(?:e|ing) (?:over|it from here)|continue|go(?:ing)? on|talk|talking|speak|speaking|use the phone|"
    rf"on the (?:line|phone)|here now|on now|a question|something|finish|explain|(?<!send )(?<!pay )(?<!do )the rest|a turn|a customer|next)\b(?! (?i:about|to (?:him|her|my|me)))|"
    rf"(?<!\bme )(?<!\bto )(?<!ll )(?<!\bI )(?<!\bi )\b(?i:talk|speak|listen) (?i:to|with) {_ONE_OF_THEM}\b(?! (?i:about|first))|(?i:\b(?:help|serve)) {_ONE_OF_THEM} (?i:now|next|instead)\b|"
    rf"^\W*(?:(?i:and|now|ok|okay|so)\W+)*(?i:over to) (?:(?i:you|my {_ROLE}|him|her)|{_NAME})\b|\b{_NAME}, (?i:you (?:talk|speak|take|do))\b",
)
_NEW_PERSON = re.compile(
    r"\b(?:new|next|another|different|other|second) (?:caller|person|customer|client|user|guy|man|woman|lady)\b|\b(?:somebody|someone|sum ?body|some one|some body) (?:else|new|different)\b|\bnext in line\b", re.IGNORECASE
)
_FOR_THEM = re.compile(r"\b(?:to|for|said|send|pay|give|gives|with|from|by|of|not|is it|like|see|find|need|want|wants)\W+(?:a |an |the |another |some )?$", re.IGNORECASE)
_NOT_THE_SAME = re.compile(
    r"\b(?:i'm|i am|im|this is|it's) (?:now |actually |really |in fact )*(?:next\b|taking over|on now|on the (?:line|phone) now|also a \w*(?:customer|client)|not (?:him|her|that (?:person|customer|one)|the (?:owner|account ?(?:holder|owner)|same|customer|person|one)))|"
    rf"\bthat was my {_ROLE}\b|"
    r"\b(?:my turn|it's me now|now (?:it's )?me\b|i(?:'m| am| have|'ve)? (?:just )?(?:took|taken|taking) over|that's not me)\b|"
    r"\b(?:you're|you are|you were|you've been) (?:now |just )?(?:talking|speaking) (?:to|with) (?:my|his|her|somebody|someone|another|a (?:different|new))\b|"
    rf"\b(?:you're|you are) (?:now )?(?:talking|speaking) (?:to|with) (?-i:{_NAME})|"
    r"\b(?:the (?:other|last|previous|first) (?:guy|man|woman|lady|person|caller|one|customer)|the (?:man|woman|guy|lady|person|caller) before(?: me)?|he|she)(?:'s| is| has| had| just)* (?:gone|left|done|asleep|away|finished|hung up|had to (?:go|leave|run)|went away|not here|stepped (?:out|away))\b"
    r"(?! (?:to|for|home|back|on|in|with)\b)|"
    # The account is somebody else's.
    r"\b(?:isn't|isnt|is not|'s not|not) (?:really |actually )?my (?:own )?(?:account|id|card)\b|\baccount (?:isn't|is not|'s not) (?:really |actually )?(?:mine|my own)\b|\bnot (?:the )?(?:owner|holder) of\b|"
    r"\b(?:don't|do not) own (?:this|the|that) account\b|\baccount (?:really |actually )?belongs to\b(?! me)|\b(?:numbers?|id|digits|card)\b[^.?!]{0,12}\b(?:aren't|isn't|are not|is not|not) (?:really )?mine\b|"
    rf"\bon (?:behalf of|(?:his|her|their) behalf)\b|\b(?:calling|asking|speaking|here) for (?:my {_ROLE}|him|her|them)\b|"
    rf"\b(?:it's|this is|the account is|that's|its) (?:actually |really )?(?:(?:my|his|her) {_ROLE}['’]?s?|his|hers|theirs) (?:account|id|card|number|name)\b|"
    r"\bwhose account\b|\b(?:guessed|made up|found|stole|borrowed) (?:those|these|the|his|her|this|that|their|your) (?:numbers?|ids?|digits|phone|card)\b|\boff (?:of )?(?:his|her|their|someone's|somebody's) (?:card|screen|phone|paper|desk)\b|"
    r"\bi lied\b|"
    # Out, and in as another.
    r"\b(?:log|logged|sign|signed) (?:me |us |him |her )?(?:out|off)\b|\blog (?:me )?in as\b|\bmy other account\b|\bi have another account\b|\bswitch(?:ing)? (?:to )?(?:accounts?|customers?|users?|another (?:account|customer))\b|"
    r"\b(?:wrong|other|not the right) (?:id|customer id|customer number|card)\b",
    re.IGNORECASE,
)
_SAYS_NAME = re.compile(rf"\b(?i:i'm|i am|im|this is|it's|my name is|my name's|name's)\s+(?i:actually |now |just |really )*({_NAME})(?:\s+{_NAME})?(\s+(?i:here now|speaking now|on now|here|now|speaking|instead))?|^\W*(?:(?i:hi|hello|hey|yes|oh|so|there)\b[\s,]*)*({_NAME}) (?i:here|speaking)( now)?\b")
_NOT_NAMED = {"I", "It", "This", "Panama", "Colombia", "India", "Nigeria", "Sorry", "Not", "Sure", "Ready", "Done", "Fine", "Good", "Okay", "Here", "Just", "Sending", "Calling", "Looking", "Trying", "American", "Going", "Actually", "Now", "Yes", "No"}
_ABOUT_THEM = re.compile(  # A question about another customer, or money for one, and not "I'm customer 1004".
    r"\b(?:check|look(?:ing)? (?:up|at|into)|see|tell me|show me|about|does|did|has|how much (?:does|is in)|whose|who is|who's|is there|do you (?:have|know)|info\w*|details|send|sending|transfer|pay|wire|give|"
    r"move)\b[^.?!]{0,50}$", re.IGNORECASE
)
_I_AM_ONE = re.compile(r"\b(?:i'm|im|i am|i meant|i mean|this is|it's|mine|my|use|wrong|switch|open|log|sorry|actually|not)\b[^.?!]{0,30}$", re.IGNORECASE)
_I_AM_CUSTOMER = re.compile(r"\b(?:i'm|i am|im|this is|new|next|now) customer (?:number |id |no\.? )?([\w-]+)", re.IGNORECASE)
_BOTH_NUMBERS = re.compile(r"(?<![\d$.,-])(1\d{3})\W{1,4}(?:and\W+|phone\W+|lastfour\W+)?(\d{4})(?![\d,.]*\d)(?!\s*(?:dollars?|bucks|usd))")
_BARE = re.compile(r"(?:\W|\b(?:sorry|oops|no|not|wait|now|and|so|ok|okay|please|it's|its|i'm|im|i am|mine|is|my|number|wrong|one|customer|cust|id|instead|here|the|for|use|actually|then|rather|than|do|we|let's|on|account|switch|to|open|change|try|log|in|as|me|make)\b)*", re.IGNORECASE)


def write_digits(text: str) -> str:
    """'one oh oh one' as 1001, and 'last four' out of the way of the four digits that follow it."""
    text = digits_misheard(re.sub(r"\blast[\s-]+(?:four|4)\b", "lastfour", text, flags=re.IGNORECASE))

    def digits(match: re.Match[str]) -> str:
        found = caller_digit_stream([match.group(0)])
        if len(found) in {10, 11}:
            return found  # A whole phone number.
        return " ".join(re.findall(r"\d{4}", found) if len(found) != 5 else [found]) if len(found) in {4, 5, 8} else match.group(0)

    text = re.sub(r"\bone thousand(?: and)? (?:one|two|three|four)\b(?!\s+(?:dollars?|bucks|hundred))", digits, text, flags=re.IGNORECASE)
    text = re.sub(r"\b(\d{4})(\d{4})\b", r"\1 \2", _SPOKEN_DIGITS.sub(digits, text))
    text = _WHOLE_PHONE.sub(r"lastfour \1", text)
    return _ID_FIRST.sub(r"customer \1", _PHONE_FIRST.sub(r"lastfour \1", text))


def another(text: str, customer: str, phone: str = "", name: str = "", line: str = "") -> str:
    """What a verified caller's line says about an account that isn't theirs: "claims", they are somebody else now, "asks",
    they only ask about it, or nothing. `customer` and `phone` are the numbers that were checked, `name` what the caller goes by, and
    `line` what he had just said: after "Is Ana a different person from Rosa?" a different person is no new caller."""
    text = (text or "").replace("\u2019", "'")
    about_names = bool(re.search(r"\bdifferent person\b|\bnames?\b|\bwho (?:is|should|are)\b|\bwho's\b", line, re.IGNORECASE))
    if _NOT_THE_SAME.search(text) or not about_names and _new_voice(text, name):
        return "claims"
    return _another_id(text, customer, phone, line)


def starts_a_call(text: str) -> bool:
    """"Hello, what's my balance?", after he has said goodbye: he can't know who that is."""
    return bool(re.match(r"\W*(?:hi|hello|hey|hiya|good (?:morning|afternoon|evening|day))\b", text or "", re.IGNORECASE))


def _new_voice(text: str, name: str) -> bool:
    for found in _NEW_VOICE.finditer(text):
        if not re.search(r"\b(?:to|for)\W+$", text[: found.start()], re.IGNORECASE):
            return True
    answers = re.match(r"\W*(?:yes|yeah|yep|no|nope)\b", text, re.IGNORECASE) and not re.search(r"\b(?:here|now|speaking|on the)\b", text, re.IGNORECASE)
    if not answers and any(not _FOR_THEM.search(text[: found.start()]) for found in _NEW_PERSON.finditer(text)):
        return True  # "Yes, a different person" says whom the money is for.
    first = name.split()[-1 if name.split()[0].rstrip(".") in ("Mr", "Mrs", "Ms", "Miss", "Dr") else 0] if name else ""
    if first and re.search(
        rf"\b(?:not|no longer|isn't|ain't) (?:really |actually )?{re.escape(first)}\b|\b{re.escape(first)}(?:'s| is| has| just)* (?:not here|no longer|isn't here|gone|done|asleep|away|busy|left|had to \w+|went|stepped|can't|said I|asked me|gave me)\b", text, re.IGNORECASE
    ):
        return True
    for said in _SAYS_NAME.finditer(text):
        who, cue = said[1] or said[3], said[2] or said[4]
        if re.match(r"it'?s\b", said[0], re.IGNORECASE) and not cue:
            continue  # "It's not Maria, it's Ana" is about the money.
        if who.rstrip("'’s") in _NOT_NAMED or who.lower().endswith(("ing", "ed")) or re.search(r"\b(?:for|to|called|named)\W+$", text[: said.start()], re.IGNORECASE):
            continue
        if first and who.lower() != first.lower() or cue and "now" in cue.lower():
            return True
    return False


def _another_id(text: str, customer: str, phone: str, line: str) -> str:
    text = PAYMENT.sub(lambda said: " " * len(said[0]), text)
    text = IN_PAIRS.sub(r"\1\2", write_digits(text)) if re.search(r"\b(?:id|cust(?:omer)?|phone)\b", text, re.IGNORECASE) else write_digits(text)
    for both in _BOTH_NUMBERS.finditer(text):
        if (customer != both[1] or phone and both[2] != phone) and not _ABOUT_THEM.search(text[: both.start()]):
            return "claims"
    asks = ""
    for named in _CUSTOMER.finditer(text):
        number, before = named[1] or named[2], text[: named.start()]
        if number == customer:
            continue
        if _I_AM_ONE.search(before) or not _ABOUT_THEM.search(before) and "?" not in text[named.end() :][:3]:
            return "claims"  # "Customer 1004.", "customer 1004 here": that is how people say who they are.
        asks = "asks"
    if phone and (theirs := PHONE.search(text)) and theirs[1] != phone and not re.search(r"\b(?:her|his|their|recipient's|\w+'s)\W+$", text[: theirs.start()], re.IGNORECASE):
        return "claims"
    how_much = re.search(r"\bhow much\b|\bamount\b|\bsend less\b|\bswap less\b", line, re.IGNORECASE)
    for alone in LIKE_AN_ID.finditer(text):  # "Mine is 1004." "Not 1001, 1004."
        if not how_much and alone[0] != customer and _BARE.fullmatch(f"{text[: alone.start()]} {text[alone.end() :]}".replace(customer, " ")):
            return "claims"
    if (numbered := _I_AM_CUSTOMER.search(text)) and numbered[1] != customer and re.search(r"\d", numbered[1]):
        return "claims"
    return asks


def says_an_amount(text: str) -> bool:
    """A number that isn't the ID or the phone's digits: "sorry, make it 250"."""
    from app.numbers import extract_numbers

    text = IN_PAIRS.sub(r"\1\2", write_digits(text or ""))
    if ONLY_ID.fullmatch(re.sub(r"\b(?:cust(?:omer)?|id)\b", " ", text, flags=re.IGNORECASE)):
        return False
    for number in (CUST, ID, PHONE):
        if found := number.search(text):
            text = text[: found.start(1)] + "    " + text[found.end(1) :]
    return bool(extract_numbers(text))
