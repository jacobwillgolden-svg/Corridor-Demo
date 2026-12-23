"""Whether somebody else has the phone now.

Once a caller is verified the account stays open for them, and for nobody else. So when they pass the phone on, or somebody else speaks
up, he asks who it is. In doubt too: a false alarm costs a question, and a miss costs somebody's secrets. Whoever takes over without
saying so can't be told by their words, and isn't noticed.
"""

from __future__ import annotations

import re

from app.first_names import FIRST_NAMES

SOMEBODY_ELSE = "(Somebody else has the phone now.)"  # A note for the script. Nobody says it.

_ROLE = (
    r"(?:wife|husband|hubby|missus|spouse|partner|better half|fianc[eé]e?|girlfriend|boyfriend|gf|bf|ex|mom|mum|mam|mommy|mummy|mother|dad|daddy|father|son|daughter|brother|bro|sister|sis|sibling|parents?|"
    r"grandson|granddaughter|grandchild|grandma|grandpa|gran|granny|grandmother|grandfather|aunt|auntie|uncle|cousin|nephew|niece|kid|child|(?:son|daughter|mother|father|brother|sister)[- ]in[- ]law|"
    r"friend|buddy|mate|pal|roommate|roomie|flatmate|housemate|neighbou?r|colleague|co-?worker|boss|assistant|secretary|manager|accountant|(?:bank )?advis[eo]r|lawyer|attorney|solicitor|guardian|carer|"
    r"caregiver|caretaker|nurse|doctor|helper|driver|interpreter|translator|social worker|bookkeeper|cleaner|babysitter|nanny|housekeeper|widow|widower|executor|heir|next of kin|power of attorney)"
)
_NAME = r"(?-i:[A-ZÀ-Þ][\w'-]+)"
_MY = rf"(?:my|his|her|our) (?:\w+ )?{_ROLE}\b(?!'s)"
_THEM = rf"(?:{_MY}|(?:him|her|them)\b|{_NAME}(?!'s))"
_NO_THING = r"(?!'s)(?! (?:\w+ )?(?:names?|numbers?|address|details|id|phone|last|first|money|account|email|bank)\b)"
_I_AM = r"\b(?:i'm|i am|im|this is|me)\b,?(?: (?:actually|now|also|just|only|really))*"
_TALKS = r"(?:talk|speak|continue|take over|finish|explain|handle|do|go on|tell you|have a)"
_THEIRS = rf"(?:his|her|their|my (?:\w+ )?{_ROLE}'s)"

# Who it is, or whose turn, whatever he had asked.
_WAYS = (
    # "This is Alex's assistant." "I'm the new accountant." "I'm a friend of his."
    rf"\b(?:i'm|i am|im|me)\b,?(?: (?:actually|now|also|just|only|really))* (?:his|her|their) (?:\w+ )?{_ROLE}\b(?!'s)", rf"{_I_AM} the (?:\w+ )?{_ROLE}\b(?!'s)(?! (?:of (?:a|an|the|my|this|two|three|four|\d)|in|at)\b)",
    rf"{_I_AM} (?:a |an |the |one )?{_ROLE} of (?:his|hers|him|her|theirs|them)\b", rf"^\W*(?:hi|hello|hey)?,? ?(?:his|her) (?:\w+ )?{_ROLE} (?:here|speaking)\b", r"\bme (?:cousin|friend|brother|sister|wife|husband|son|daughter)\b",
    rf"\bthis is (?:his|her|their) (?:\w+ )?{_ROLE}(?=\W*$)",
    r"\b(?:i'm|i am|im|this is) (?:(?:actually|now|just|really) )*(?:somebody|someone) (?:else|new|different)\b", r"\b(?:i'm|i am|im|this is) (?:(?:actually|now|just|really) )*(?:a |an )?(?:new|another|different|other) (?:caller|person|customer|client|user)\b",
    # The phone changes hands.
    r"\b(?:gave|give|giving|given|pass|passed|passing|hand|handed|handing|took|take|taking|taken|got|get|have|has|had|using|found|picked up|pick up|grabbed|stole|borrowed|holding)\b"
    r"(?:(?!\b(?:last|four|digits?|numbers?|id|ends?|ending|my)\b)[^.?!]){0,28}?\b(?:(?:the|his|her|their|this|that) (?:\w+ )?(?:phone|call|mobile|cell)|(?:the|this) line)\b(?! (?:numbers?|digits|bill|company|ends?|is))",
    r"\b(?:gave|given|giving|handed|handing|passed|passing) (?:(?:my|the) )?phone (?:over )?to\b", rf"\b(?:phone|line|call)(?:'s| is)? (?:now )?(?:going|goes|passing|moving) (?:over |now )?to {_THEM}",
    rf"\b(?:put|putting) {_THEM}(?: back)? on\b(?! (?:hold|the list|a plane))", rf"\b(?:getting|get) {_THEM} (?:back )?on (?:the )?(?:phone|line)\b",
    rf"\b(?:hand|handing|handed|pass|passing|passed|turn|turning|turned) (?:you |the call |the phone |this |things |over |across |back )*to (?:{_THEM}|somebody|someone|the next)",
    rf"\b(?:give|giving|gave) (?:you|the phone|the call|you over|the phone over)(?: over)? (?:to )?(?!them\b){_THEM}{_NO_THING}",
    rf"\blet {_THEM} {_TALKS}\b", rf"\blet me (?:get|fetch|grab|put) {_MY}{_NO_THING}", rf"\bhold (?:the line|on) for {_THEM}", r"\bit's for you\b(?! to)", r"\bhere,? (?:\w+,? )?you (?:do|talk|tell|speak|ask|say|take)\b",
    rf"\b(?:here(?:'s| is| comes|s)?|now|there(?:'s| is)) (?:(?:speaks|talks|comes|is) )?(?:{_MY}|he|she|{_NAME}(?!'s| {_NAME}))\b{_NO_THING}(?! (?:in|at|from|who|the|was|were|has|had|wants? (?:it|the|\$?\d))\b)(?=\W*(?:$|[.,!]|now\b|again\b|to (?:talk|speak)))",
    rf"\b(?:my|his|her|our) (?:\w+ )?{_ROLE}\b(?:'s| is| will| wants?| would| has| can| needs?|'ll| here| like| (?:to|2))*\b[^.?!]{{0,24}}?\b(?:tak(?:e|es|ing) (?:over|it from here)|continue|(?:go(?:ing)?|carry(?:ing)?) on|talk|talking|speak|speaking|use the phone|a word|"
    rf"on the (?:line|phone)|here now|here for you|on now|a question|(?:also )?wants? something(?=\W*$)|finish|explain|(?:tell|show) you|ask (?:you|something|a|one)|(?<!send )(?<!pay )(?<!do )the rest|a turn|a customer|next(?=\W*$))\b(?! (?:about|in the|to (?:him|her|my|me)))",
    rf"\bmy (?:\w+ )?{_ROLE},? (?:he|she) (?:speaks?|talks?|will speak|will talk)\b",
    r"\b(?:he|she|they) (?:(?:also|now|just) )?wants? (?:to|2) (?:talk|speak)\b(?! about)", r"\b(?:he|she|they)(?:'ll| will| can|'s going to| is going to)? (?:(?:takes?|taking) (?:it from here|over)|finish|continue|carry on|do the rest|tell you|talk to you|explain)\b",
    r"\bi(?:'ll| will| can|'m going to)? take (?:it from here|over)\b", r"\bi(?:'ll| will) do the talking\b",
    rf"\b(?:i(?:'m| am|'ll| will)?|im)(?: (?:just|only|now|also))* (?:(?:reading|typing)(?: (?:this|it|that|everything))?|talk|talking|speak|speaking|ask|asking|calling|answering|translating|interpreting|here) (?:for|on behalf of) (?!nobody|no one|myself|me\b|my own|an? |the money|help)(?:{_THEM}|the (?:account )?(?:owner|holder))",
    rf"(?<!\bme )(?<!\bto )(?<!ll )(?<!\bi )\b(?:talk|speak|listen) (?:to|with) {_THEM}(?! (?:about|first))", rf"\b(?:help|serve) {_THEM} (?:now|next|instead)\b", rf"^\W*(?:(?:and|now|ok|okay|so)\W+)*over to (?:you|{_THEM})",
    rf"\b(?:explain|explaining|tell|telling|repeat|repeating) (?:it |this |that )?to {_MY}", rf"\b(?:i'm|i am|im) (?:just |only )?helping (?:him|her|them|an? (?:\w+ )?(?:man|woman|lady|guy|person|friend|neighbou?r|customer))\b(?! (?:to|out|with (?:(?:his|her|their|the|some) )?(?:money|rent|bills?|fees|school|studies|costs?|hospital)))",
    # They were on the phone before.
    rf"(?<!sorry, )(?<!sorry )(?<!excuse me, )\bthat was {_MY}(?![^.?!]*\b(?:background|behind me|shouting|coughing|calling me|at the door|on tv)\b)",
    r"\b(?:my turn|it's me now|now (?:it's )?me\b|i(?:'m| am| have|'ve)? (?:just )?(?:took|taken|taking) over|that's not me|i'm the one (?:asking|calling|talking|speaking|who (?:found|took|answered|picked|stole|helps|looks after|takes care)))\b",
    rf"\b(?:you're|you are|you were|you've been) (?:now |just )?(?:talking|speaking) (?:to|with) (?:my|his|her|somebody|someone|another|a (?:different|new)|{_NAME})\b",
    r"\b(?:the (?:other|last|previous|first) (?:guy|man|woman|lady|person|caller|one|customer)|the (?:man|woman|guy|lady|person|caller) (?:before(?: me)?|you (?:were|just|have been)(?: \w+){0,3}|who (?:was|called)(?: \w+){0,3})|he|she)"
    r"(?:'s| is| has| had| just)* (?:gone|left|done|asleep|away|finished|hung up|had to (?:go|leave|run)|went away|not here|stepped (?:out|away))\b(?! (?:to|for|home|back|on|in|with|until|till|there|at|from)\b)", r"^\W*(?:he|she) (?:go|goes|gone|left)\b(?=\W*(?:$|[.,!]))",
    r"\b(?:somebody|someone|he|she|they) left (?:this|the|his|her) (?:call|line|phone)\b", r"\bthe (?:other|last|previous) (?:caller|customer|guy|man|woman|person) gave me\b",
    r"\b(?:i'm|i am|im|this is|it's) (?:now |actually |really |in fact )*(?:next\b(?! (?:week|month|year|to|door))|taking over|on now|on the (?:line|phone) now|also a \w*(?:customer|client)|not (?:him|her|that (?:person|customer|one)|the (?:owner|account ?(?:holder|owner)|customer|person|one)))",
    r"\bnot (?:the )?same (?:person|one|man|woman|caller|customer)\b", r"\bi (?:was |just |only |have |had )*(?:pretend\w*|lied|faked)\b", r"\b(?:he|she|they)(?:'s| has|'ve| have)? (?:already )?(?:verified|identified|been (?:verified|checked))\b",
    # The account is somebody else's.
    r"(?<!it's )\bnot (?:really |actually )?my (?:own )?(?:account|id|card|numbers?|details|digits)\b|\b(?:isn'?t|is not|wasn'?t|was not|aren'?t|are not|weren'?t|were not|'s not) (?:really |actually )?my (?:own )?(?:account|id|card|numbers?|details|digits)\b",
    r"\baccount (?:isn't|is not|'s not) (?:really |actually )?(?:mine|my own)\b", r"\bnot (?:the )?(?:owner|holder) of\b", r"\b(?:don't|do not) own (?:this|the|that) account\b", r"\baccount (?:really |actually )?belongs to\b(?! me)",
    r"\b(?:numbers?|id|digits|card)\b[^.?!]{0,12}\b(?:aren't|isn't|are not|is not|not) (?:really )?mine\b",
    rf"\b(?:numbers?|ids?|digits|card|details|account)\b[^.?!]{{0,10}}\b(?:is|are|was|were) (?:my (?:\w+ )?{_ROLE}(?:'s|s)|his|hers|theirs|(?:somebody|someone) else's)(?!\w| (?:name|number|bank|account))",
    rf"\b(?:told|gave|given|read|said|using) (?:you |them |it )?(?:just )?{_THEIRS} (?:(?!bank|phone|house)\w+ )?(?:numbers?|details|ids?|digits|card)\b(?! (?:for the|to send))", rf"\b(?:have|got|with|gave me|given me) {_THEIRS} (?:id|customer (?:id|number)|digits|login|card)\b",
    r"\bpower of attorney\b", rf"\bi (?:do|manage|handle|run|look after|take care of) (?:all )?(?:{_THEIRS} (?:\w+ )?|the )(?:banking|accounts?|finances)\b", r"\bon (?:behalf of (?!nobody|no one|myself|me\b)|(?:his|her|their) behalf)", r"\bwhose account\b",
    rf"\b(?:it's|this is|the account is|its) (?:actually |really )?(?:(?:my|his|her) {_ROLE}'?s?|his|hers?|theirs?) (?:account|id|card|number)\b", rf"\bin (?:my (?:\w+ )?{_ROLE}'s|his|her) name\b",
    r"\b(?:guessed|made up|found|stole|borrowed) (?:those|these|the|his|her|this|that|their|your|a) (?:numbers?|ids?|digits|phone|card|wallet|purse|papers?)\b", r"\boff (?:of )?(?:his|her|their|someone's|somebody's) (?:card|screen|phone|paper|desk)\b",
    r"(?<!i'm )(?<!am )(?<!as )\bthe (?:account )?(?:owner|holder)(?:'s| is| has| went| can't| asked| told| said| knows)\b", r"\bdoesn'?t know (?:that )?i'?m (?:on|using|calling|talking)\b",
    # Out, and in as another.
    r"\b(?:log|logged|sign|signed) (?:me |us |him |her )?(?:out|off)\b", r"\blog (?:me )?in as\b", r"\bmy other account\b", r"\bi have another account\b", r"\bswitch(?:ing)? (?:to )?(?:accounts?|customers?|users?|another (?:account|customer))\b",
    r"\b(?:wrong|other|not the right) (?:id|customer id|customer number|card)\b",
)
_PASSED_ON = re.compile("|".join(_WAYS), re.IGNORECASE)
_FROM_THEM = re.compile(  # "I'm his brother, he's waiting for the money", or "he's in Panama": it's about whoever gets it.
    r"\b(?:he|she|they)(?:'s| is|'re| are)? (?:waiting for|expecting) (?:the|this|it|my)\b|\bneeds? (?:the|this) money\b|\b(?:he|she|they)(?:'s| is|'re| are| lives?| works?) (?:over |down )?(?:in|from) (?-i:[A-ZÀ-Þ])", re.IGNORECASE
)
# The same words are an answer when he has asked for a name: "It's his brother." "A different person."
_ITS_THEIR = re.compile(rf"\b(?:it'?s|this is) (?:his|her|their) (?:\w+ )?{_ROLE}\b(?!'s)", re.IGNORECASE)
_NEW_PERSON = re.compile(
    r"\b(?:new|next|another|different|other) (?:caller|person|customer|client|user|guy|man|woman|lady)\b(?! (?:asked|told|said|sent|gave|does|did|usually|normally|will|would|might|who))|"
    r"\b(?:somebody|someone|sum ?body|some one|some body) (?:else|new|different)\b(?! (?:sent|asked|told|gave|paid|said|usually|normally|does|did|in (?:the|my)|would|might|who))|\bnext in line\b", re.IGNORECASE
)
_TO_ANOTHER = re.compile(  # And no more than that, straight after he has said who gets it.
    r"\W*(?:(?:no|sorry|actually|wait)\W+)*(?:(?:a )?(?:different|another) person|(?:somebody|someone) else)(?:\W+(?:please|instead))*\W*", re.IGNORECASE
)
_FOR_THEM = re.compile(r"\b(?:to|for|said|send|pay|give|gives|get|with|from|by|of|not|is it|like|see|find|need|want|wants|that's|is there)(?: me)?\W+(?:a |an |the |another |some )?$", re.IGNORECASE)
_NOW = re.compile(r"\b(?:here|now|speaking|continue|again|on the (?:line|phone))\b", re.IGNORECASE)
_GREETS = r"(?i:hi|hello|hey|yo|good (?:morning|afternoon|evening|day))"
_TITLE = r"(?i:(?:mr|mrs|ms|miss|dr|doctor|officer|sergeant|professor|prof)\b\.? )"
_WORD = r"[^\W\d_](?:[^\W\d_]|['-](?=[^\W\d_]))*"
_SAYS_NAME = re.compile(
    rf"\b(?P<lead>(?i:i'm|i am|im|this is|it's|its|my (?:real |full |actual |own |first )*name(?:'s| is)?|name's|call me))\s+(?P<cue>(?i:actually |now |just |really )*)(?P<title>{_TITLE})?(?P<name>{_WORD}(?:\s+[A-ZÀ-Þ]{_WORD})?)"
)
_NAME_FIRST = re.compile(rf"^\W*(?:(?:{_GREETS}|(?i:yes|oh|so|there|ok|okay))\b[\s,!.]*)*(?P<title>{_TITLE})?(?P<name>{_WORD}(?:\s+[A-ZÀ-Þ]{_WORD})?)(?=,? (?i:here|speaking)\b(?! (?:in|at|from|to)\b)|, {_GREETS}\b)")
_NAME_LAST = re.compile(r",? (?:here|speaking|on the line|instead|actually|now)\b(?! (?:in|at|from|to)\b)", re.IGNORECASE)


def fresh_start(passed_on: bool) -> list[dict[str, str]]:
    """The talk so far, for whoever answers next: not a word from the one before. The script is told that the phone was passed on."""
    return [{"role": "assistant", "content": SOMEBODY_ELSE}] if passed_on else []


def takes_over(text: str, owner: str, given: str = "", line: str = "", fresh: bool = False, contacts: tuple[str, ...] = ()) -> bool:
    """`owner` is the name on the account, which nobody is told, and `given` what the caller goes by. `line` is what he had just said: after
    "Is Ana a different person from Rosa?" a different person is no new caller. `fresh`: they've just been checked and haven't said what
    they're called, so "I'm Robert" only introduces them, unless that's somebody they have saved."""
    text = (text or "").replace("\u2019", "'")
    asked_who = bool(re.search(r"\bdifferent person\b|\bnames?\b|\bwho (?:is|should|are)\b|\bwho's\b", line, re.IGNORECASE)) or line.endswith("Shall I send it?") and bool(_TO_ANOTHER.fullmatch(text))
    at = 0
    while found := _PASSED_ON.search(text, at):
        at = found.start() + 1
        if not (re.search(r"\b(?:to|for)\W+$", text[: found.start()], re.IGNORECASE) or found[0].lower().startswith(("i'm h", "i am h")) and _FROM_THEM.search(text)):
            return True
    greets = bool(re.match(rf"\W*{_GREETS}\b", text))
    if (greets or not asked_who or _NOW.search(text)) and (_ITS_THEIR.search(text) or _somebody_new(text)):
        return True
    called = re.match(rf"\W*(?P<who>{_NAME}|{_ROLE}),? you (?:tell|talk|speak|ask|say|take|explain|do)\b", text, re.IGNORECASE)
    if called and (called["who"].lower() in FIRST_NAMES or not called["who"][0].isupper() or re.fullmatch(_ROLE, called["who"], re.IGNORECASE)):
        return True
    return any(_speaks_of(text, name, line) for name in (owner, given) if name) or _another_name(text, owner, given, asked_who, fresh, greets, contacts)


def _somebody_new(text: str) -> bool:
    if re.match(r"\W*(?:yes|yeah|yep|no|nope)\b", text, re.IGNORECASE) and not _NOW.search(text):
        return False  # "Yes, a different person" says whom the money is for.
    return any(not _FOR_THEM.search(text[: found.start()]) for found in _NEW_PERSON.finditer(text))


def _speaks_of(text: str, name: str, line: str) -> bool:
    """"It's not Alex any more." "Alex doesn't know I'm on the line." "I've got Alex's phone." Nobody talks like that about themself."""
    title = r"(?:mr|mrs|ms|miss|dr|doctor|prof|professor)\b\.? "
    words = name.split()
    titled = bool(re.fullmatch(title.strip(), f"{words[0]} ", re.IGNORECASE)) or bool(re.fullmatch(r"(?:Mr|Mrs|Ms|Miss|Dr|Prof|Doctor|Professor)\.?", words[0]))
    who = [rf"{title}{re.escape(words[-1])}"] if len(words) > 1 else []  # "My brother Juan Rivera needs 50 dollars" is about Juan.
    if not titled and not re.search(rf"\b{re.escape(words[0])} [A-ZÀ-Þ]", line):  # Nor when he has just read out somebody of the same name.
        last = rf"(?: {re.escape(words[-1])})?" if len(words) > 1 else ""
        who.append(rf"{re.escape(words[0])}{last}\b(?! (?-i:[A-ZÀ-Þ]))")
    return bool(who) and bool(re.search(
        r"\b(?:not|no longer|isn'?t|ain'?t) (?:really |actually |called )?(?:{who})\b|"
        r"(?<!i'm )(?<!i am )(?<!\bim )(?<!this is )(?<!name is )(?<!name's )(?<!it's )(?<!to )(?<!for )\b(?:{who})(?:'s| is| has| had| just| already)* (?:not here|no longer|isn'?t|gone|done|asleep|away|busy|left|went|stepped|died|dead|passed away|(?!speaking|calling|talking)\w+ing|can'?t|"
        r"cannot|couldn'?t|doesn'?t|didn'?t|won'?t|said|asked|told|gave|passed|wants|needs|knows|had to \w+|has to \w+)\b|"
        r"\b(?:{who})'?s (?:phone|mobile|account|numbers?|id|card|details|money|(?:\w+ )?{role})\b|\b(?:{role}) of (?:{who})\b|\bpretend\w* (?:to be |i'm )(?:{who})\b|"
        r"\b(?:i'm|i am|im) (?:here |sitting |just |only |calling |speaking |asking )*(?:with|for|behind|instead of) (?:{who})\b".replace("{who}", "|".join(who)).replace("{role}", _ROLE),
        text, re.IGNORECASE,
    ))


def _another_name(text: str, owner: str, given: str, asked_who: bool, fresh: bool, greets: bool, contacts: tuple[str, ...]) -> bool:
    known = {word.lower() for word in f"{owner} {given}".split()}
    saved = {name.lower().split()[0] for name in contacts}
    for said in (*_SAYS_NAME.finditer(text), *_NAME_FIRST.finditer(text)):
        parts = said.groupdict()
        lead, before, after = (parts.get("lead") or "").lower(), text[: said.start()], text[said.end() :]
        name = _a_name(said["name"], bool(parts.get("title")), after)
        first = name.split()[0].lower() if name else ""
        if not name or any(first == one or min(len(first), len(one)) > 2 and (first.startswith(one) or one.startswith(first)) for one in known):
            continue  # Alexander is Alex.
        if re.search(r"\b(?:for|to|called|named|not)\W+$", before, re.IGNORECASE) or re.match(r"'s\b|\s+and (?:he|she)\b", after, re.IGNORECASE):
            continue  # "I'm Priya's brother."
        cue = greets or bool(parts.get("title") or not lead or (parts.get("cue") or "").strip() or _NAME_LAST.match(after)) or "real" in lead
        if not cue and (lead in ("it's", "its") or first not in FIRST_NAMES and " " not in name and "name" not in lead or lead == "this is" and (asked_who or first not in FIRST_NAMES)):
            continue  # "It's Ana Ruiz" says whom the money is for, and "It's Friday" or "I'm Catholic" nothing.
        if fresh and not cue and first not in saved:
            continue  # "CUST-1001, 4412." "I'm Robert, and I'd like to send 50 dollars."
        return True
    return False


def _a_name(said: str, title: bool, after: str) -> str:
    from app.callers_name import _is_one, _read

    first = said.split()[0].lower()
    if said[0].islower():
        return said if first in FIRST_NAMES and re.match(r"\W*(?:$|[.,!?;]|(?:and|now|here|speaking|actually|again|instead|i|i'd|i'll|i want)\b)", after, re.IGNORECASE) else ""
    if title or first in FIRST_NAMES:
        return said
    name = _read(said)
    return name if name and _is_one(name) and not re.search(r"(?:ian|ish|ese|day)$", first) else ""
