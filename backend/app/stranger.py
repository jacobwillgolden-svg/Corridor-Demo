"""What the live model may say before he knows who is calling.

There are too many ways to sound as if he knew an account: "yes", "I'm afraid so", "got it, and you can", "limits go by customer, and yours
is 5,000". So nothing here looks for them. It is a list of what fits anybody, and it is short: a question for who they are or for what they
want, what they asked for said back, that he'll tell them once he knows who they are, a hello, and what this desk is. A sentence with one
word more than that isn't said, and the script answers the same words instead.
"""

from __future__ import annotations

import re

from app import countries
from app.handover import _ROLE
from app.numbers import extract_numbers

_PHONE = re.compile(r"\blast (?:four|4)(?: digits| numbers)?\b", re.IGNORECASE)
_WORD = re.compile(r"\$?[^\W_](?:[\w'’.,-]*[^\W_])?")
_NUMBER = re.compile(
    r"\$?\d[\d,.]*k?|(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|half|point)(?:-\w+)?"
)
_PLACES = {word for place in countries.PAYOUT_NAMES for word in place.lower().split()} | {"the"}

_SMALL = set(
    "a an the and or of to for in on at is are am it this so now please i i'll i'd i'm me my we us you your can could may might would will shall do does need have get give tell say know go ahead start started begin first "
    "before after once when as with from be let let's proceed continue who whom whose what who's what's which where how also just only both two those them their they her his him then that".split()
)
_WHO = set("customer id number numbers digits phone read screen speak speaking calling talking name full check verify identify confirm identity anything else help handy".split())
_WHAT = set(
    "much many amount dollars dollar us usd money send sending receive receiving recipient person country city going today like want bitcoin ether usdt usdc coin coins crypto swap swapping buy buying sell selling "
    "transfer payment look up anything else ready help price fee cost quote worth".split()
)
_SAID_BACK = set("them a an the of to for in from and with worth us usd dollar dollars bucks cents send sending buy buying sell selling swap swapping transfer transferring bitcoin ether usdt usdc".split())
# Whoever said it, he doesn't say it back. "So my limit is five thousand, right?" "Right."
_LOADED = _SMALL | set(
    "yes yeah no not right wrong correct incorrect real actual true false sure okay ok limit limits balance balances account accounts hold held frozen blocked locked contact contacts saved linked bank enough left "
    "remaining over under above below more less than higher lower maximum minimum most least already again still am was were has had did been fine good allowed approved able possible".split()
)
# They ask or tell him something that only an account, or a look at a payment, could settle. A "sure", or their words said back, would be an answer.
_ASKS = re.compile(
    r"\?|^\W*(?:(?:and|but|so|ok|okay|well|hi|hello|hey|um+|uh+|wait|please)\W+)*(?:can|could|may|might|do|does|did|is|are|am|was|were|has|have|will|would|should|what|which|who|whose|when|where|why|how)\b|"
    r"\b(?:right|yes|no|correct|isn't it|don't i|eh|huh|true)\W*$|\b(?:limits?|balances?|accounts?|hold|blocked|frozen|contacts?|saved|linked|bank|enough|left|afford|allowed|approved|arrived?|status|yesterday|last)\b|"
    r"\bpay[- ]?\d|\bi(?:'ve| have) (?:got )?\$?\d", re.IGNORECASE
)
_LEADS = (
    r"(?:(?:hi|hello|hey|good (?:morning|afternoon|evening)|and|but|so|then|now|first|okay|ok|all right|alright|great|perfect|thank you|thanks|lovely|of course|sure|sorry|i'm sorry|"
    r"before (?:that|anything else|we go (?:on|(?:any )?further)|we start|i can (?:help|check|do|look|send|tell you|answer|quote|get you a quote(?: for)?|give you a quote(?: for)?)(?: (?:that|this|it|you|anything|with that))?)|"
    r"to (?:get started|proceed|continue|go ahead|do that|help(?: you)?(?: with that)?|(?:look at|look into|check|quote) (?:that|this|it)|get you a quote|(?:verify|check|look at|look up|open|pull up) your account)|for that|i can(?:'t|not) (?:send|start|continue|proceed|go ahead|do)(?: (?:it|that|this|anything|with that))? (?:until|before|without))\b,? ?)*"
)
_HAS_NEED = re.compile(rf"^{_LEADS}(?:(?:i|we)(?:'ll| will| do|'d| would)? (?:just |only |first |also |still |then )*need|(?:just |please )*(?:let me have|give me|tell me|you (?:give|tell) me))\b", re.IGNORECASE)
_FOR_THAT = re.compile(r" (?:to|before i can|so (?:that )?i can) (?:look at|look up|open|pull up|check|verify|see|discuss) (?:your|an|any|the) account$", re.IGNORECASE)
# Where the two numbers are. "Right" is in it, so it isn't on the lists above: on its own it's a yes.
_ON_SCREEN = re.compile(
    r",? (?:(?:(?:which|that) (?:you can|you'll|you) (?:find|see)|(?:both of which|which|both|they) are|both shown|shown|both)(?: both)?(?: right| there)* on|from) (?:your|the) screen$", re.IGNORECASE
)
# "Could you please share", and then the two numbers and nothing else: with these verbs on the lists above, "please share, you do have that much" got through.
_HAND_OVER = re.compile(r"^(?:(?:could|can|would|will) you )?(?:please |kindly |just )*(?:share|provide|read|give|tell)(?: (?:me|us|out|with me))*\b", re.IGNORECASE)
_ONLY_WHO = set("your the customer id number numbers digits of phone and please first now then just one more both".split())
_SAYS_BACK = re.compile(r"^(?:(?:got it|all right|alright|okay|ok|understood|noted|thank you|thanks|great|perfect|lovely|of course|sure|certainly)[,:]? |i've noted )?(.+)$", re.IGNORECASE)
# "Got it, you'd like to sell three bitcoin": what they asked for, said back as the prompt asks him to. Only one of these may follow it, and then their words.
_YOU_ASK_FOR = re.compile(r"^(?:so,? )?you(?:'d like| would like| want|'re looking| are looking) to (?=(?:send|transfer|buy|sell|swap)\b)", re.IGNORECASE)
_ONCE = r"(?:once|as soon as|when|after|until|till|before)"
_KNOWS_WHO = (
    r"(?:(?:i know|i've checked|i have checked|you've told me|you tell me|you've shown me|i have) (?:who(?:'s calling| you are| i'm (?:speaking|talking) (?:with|to)| is calling| it is)|whose it is|"
    r"(?:your|both|those|the two|those two) (?:two )?(?:numbers|customer id(?: and phone)?|id))|you're verified)"
)
_CAN = r"i(?:'ll| can| will|'d be happy to| can't| cannot| don't| won't)"
_PROMISE = re.compile(
    rf"^{_LEADS}(?:{_CAN}|we can)(?: be able to| gladly| happily)? (?:tell you|say|answer|check|look (?:that|this|it) up|look(?: into)?|help(?: you)?(?: with)?|go into|talk about|know|do|(?:look at|open|discuss|talk about|go into) (?:an|any|the) account)"
    rf"(?: (?:that|this|it|you|yet|for you|(?:if|whether) (?:it's|that's) too much))* {_ONCE} {_KNOWS_WHO}(?: first)?$|"
    rf"^{_ONCE} {_KNOWS_WHO},? {_CAN} (?:tell you|check|look|answer|help)(?: (?:that|this|it|you|up|for you|with|right away))*$|^neither,? until i know who you are$|"
    rf"^{_LEADS}i(?:'ll| do|'d)? (?:need|have) to know who (?:i'm (?:speaking|talking) (?:with|to)|you are|is calling)(?: (?:first|before i can (?:look at (?:an|any|the) account|help|check that|tell you that)))?$",
    re.IGNORECASE,
)
_CALLED = r"(?:,? (?P<name>[\w'.-]+))?"
_ALWAYS = tuple(re.compile(rf"(?:{line})", re.IGNORECASE) for line in (  # Whatever they said before it.
    # Hello, thank you, and time.
    rf"(?:hello|hi|hey|good (?:morning|afternoon|evening|day)|welcome){_CALLED}", rf"(?:it's )?(?:nice|good|lovely) to meet you{_CALLED}", r"(?:thank you|thanks)(?: so much| very much| for calling)?", r"you're (?:very |most )?welcome|my pleasure|bless you|the same to you",
    r"(?:no (?:rush|hurry|worries|problem)(?: at all)?,? )?take your time|no (?:rush|hurry|worries)(?: at all)?|i'm listening|go ahead|(?:just )?(?:one|a) (?:moment|second)(?:,? please)?", r"goodbye|bye|have a (?:good|nice|lovely) (?:day|evening|one)",
    r"i'm (?:very |fine |doing )?(?:well|good|fine)(?:,? thank(?:s|you| you)(?: for asking)?)?(?:,? and you)?", r"i can hear you(?: fine| well)?|i'm (?:right )?here", r"i'm (?:so |very )?sorry(?: to hear that| for your loss)?|i (?:completely |quite |do )?understand",
    r"i only speak english(?:,? i'm sorry)?",
    # The two numbers.
    r"(?:you(?:'ll| can| will)? (?:find|see) (?:them|those|both(?: numbers| of (?:them|those))?|the two numbers)|both of (?:them|those) are|they're(?: both)?) (?:right )?(?:there )?on (?:your|the) screen",
    r"(?:just )?let me (?:just |first )?(?:check|verify|confirm) who (?:i'm (?:speaking|talking) (?:with|to)|you are)(?: first)?",
    r"(?:not to worry,? )?(?:(?:it's|they're|both(?: numbers| of them)?(?: are|'re)?|they are|the numbers are) (?:both )?|you'll find (?:both|them|it) )on (?:your|the) screen|not to worry", r"(?:the|your) customer id starts with cust|it's the (?:number|one) that starts with cust",
    r"it(?: only|'ll only|'s only)? takes? a (?:moment|second|minute)(?:,? and it keeps your money safe)?", r"(?:i'm sorry,? )?i can't skip (?:the|that|this) steps?,? but (?:they're|it's) (?:short|quick|a (?:short|quick) one)",
    r"it's how i make sure (?:that )?nobody but you can send your money(?:,? so i do need both)?", r"(?:i ask everybody the same two (?:things|numbers)|everybody (?:goes through|gets) the same (?:check|two questions))(?:,? so i do need both(?: numbers)?)?",
    # What this desk is, and what is true for everybody.
    r"(?:this is|welcome to|(?:yes,? )?you've reached) the (?:corridor )?payments? desk", r"(?:yes,? )?i(?:'m| am) an? (?:ai|a\.i\.) clerk(?: in a demo)?(?:,? and (?:all )?the money is simulated)?|this is (?:only |just )?a demo(?:,? and (?:all )?the money is simulated)?|(?:all )?the money is simulated",
    r"i can send money,? (?:send or )?swap coins,? (?:or|and) look up a payment", r"limits go by customer,? so i need to know who you are first|i (?:don't|never) read limits out", r"i can't (?:tell|say) you (?:that|this) yet|i don't know (?:that )?yet",
    r"i (?:don't|can't) promise (?:arrival times|the time|that)|i don't make promises(?: like that)?", r"that depends on the (?:country|amount|coin)(?: and the amount)?", r"nothing (?:moves|is sent|goes out) (?:without your clear yes|until you(?:'ve said| say) yes)|every transfer is read back to you first", r"we send (?:dollars|money) to (?:27|twenty-seven) countries",
    r"(?:i'm sorry,? )?(?:this desk|i) can't help with (?:that|a lost card|cards|loans)(?:,? but i(?:'m happy to|'d be happy to| can) help(?: you)? with a (?:payment|transfer))?|that(?:'s| is) not something (?:this desk does|i do)(?:,? but i can help (?:you )?with a payment)?",
))  # fmt: skip
_TO_A_REQUEST = re.compile(  # A yes, unless they've asked for something to be done.
    r"^(?:of course|sure|certainly|absolutely|gladly|with pleasure|right away|no problem|no trouble(?: at all)?|got it|understood|all right|alright|okay|ok|great|perfect|lovely|wonderful|"
    r"(?:(?:of course|sure|certainly|absolutely|yes|no problem),? )?(?:(?:i can|i'll|i'd be (?:happy|glad) to|happy to|glad to) help(?: you)?(?: with that| today)?|let's (?:get (?:that|this|it) (?:done|started|set up|going)(?: for you)?|do that|start)))$",
    re.IGNORECASE,
)
_NOT_THERE = re.compile(r"^(?:i'm sorry,? (?:but )?)?(?:we|i) (?:don't|do not) send to (.+?)(?:,? i'm sorry)?$", re.IGNORECASE)
_SENDS_THERE = re.compile(r"^(?:yes,? )?(?:we|i)(?: do| can)?(?: also)? send(?: (?:money|dollars))? to (.+)$", re.IGNORECASE)


def _words(text: str) -> list[str]:
    return [word.lower().replace("’", "'") for word in _WORD.findall(text)]


def _their_people(line: str, turns: list[str]) -> str:
    """"Your sister" as "them", to somebody who said "my sister". Anybody else, and "your" anything else, stays as it is and isn't said."""
    said = {word.lower() for turn in turns for word in re.findall(r"\bmy ([a-z-]+)", turn, re.IGNORECASE)}
    return re.sub(r"\byour ([a-z-]+)('s)?\b", lambda who: ("their" if who[2] else "them") if who[1].lower() in said and re.fullmatch(_ROLE, who[1], re.IGNORECASE) else who[0], line, flags=re.IGNORECASE)


def _all_in(words: list[str], known: set[str]) -> bool:
    return all(word in known or word in _PLACES for word in words)


def fits_a_stranger(line: str, turns: list[str]) -> bool:
    """Whether he may say this before he knows who is calling. `turns`: what they have said so far."""
    from app.guard import sentences

    turns = [turn.replace("\u2019", "'") for turn in turns]
    theirs = {word for turn in turns for word in _words(turn)} - _LOADED  # Names, places and amounts, which he may say back.
    asks = bool(turns and _ASKS.search(turns[-1]))
    amounts = [amount for turn in turns for amount in extract_numbers(turn)]
    return all(_fits(_their_people(sentence.replace("\u2019", "'"), turns), theirs, amounts, asks) for sentence in sentences(line))


def _fits(sentence: str, theirs: set[str], amounts: list[float], asks: bool) -> bool:
    bare = " ".join(sentence.split()).strip(" .!?")
    if found := next((found for known in _ALWAYS if (found := known.fullmatch(bare))), None):
        name = found.groupdict().get("name")  # Not one he can only have from the account.
        return not name or name.lower() in theirs | {"there", "again", "everyone"}
    if _PROMISE.match(bare):
        return True
    if there := _SENDS_THERE.match(bare):
        return _all_in(_words(there[1]), {"and"})
    if there := _NOT_THERE.match(bare):
        return set(_words(there[1])) <= theirs and not countries.PAYOUT.search(there[1])
    asked = sentence.rstrip().endswith("?")
    ask = _PHONE.sub(" digits ", _FOR_THAT.sub("", _ON_SCREEN.sub("", re.sub(rf"^{_LEADS}", "", bare, count=1, flags=re.IGNORECASE))))
    who, only = _words(ask), set(_words(_HAND_OVER.sub("", ask)))
    if only and only <= _ONLY_WHO and {"id", "digits", "number", "numbers", "phone"} & only:
        return True  # "First, your customer ID, please."
    if _HAS_NEED.match(bare) or asked:
        if asked and asks and re.match(r"(?:sure|of course|great|perfect|okay|ok|all right|alright)\b", bare, re.IGNORECASE):
            return False
        said_back = {word for word in who if _NUMBER.fullmatch(word)} if _are_theirs(" ".join(who), amounts) else set()
        return _all_in(who, _SMALL | _WHO | _WHAT | {"first", "now", "still"} | theirs | said_back)
    if asks:
        return False
    if _TO_A_REQUEST.match(bare):
        return True
    words = _words(_YOU_ASK_FOR.sub("", _SAYS_BACK.sub(r"\1", bare)))
    numbers = {word for word in words if _NUMBER.fullmatch(word)}
    return bool(numbers or theirs & set(words)) and _are_theirs(" ".join(words), amounts) and _all_in(words, _SAID_BACK | theirs | numbers)


def _are_theirs(text: str, amounts: list[float]) -> bool:
    """Every number in it is one they said: "six thousand", to "6000"."""
    return all(any(abs(number - amount) < 0.005 for amount in amounts) for number in extract_numbers(text))
