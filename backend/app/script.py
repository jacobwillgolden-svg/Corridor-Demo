"""The clerk without a model: a plain script over the same six tools and the same rules.

It answers offline calls, and takes over in the middle of a call when Gemini can't be used.
It gets and returns what the model would, so nothing else has to know which of them is talking.
"""

from __future__ import annotations

import json
import re
import unicodedata
from difflib import SequenceMatcher
from dataclasses import dataclass, field
from typing import Any

from app import coin_script, coins, countries, explainers, funding, slips, where, who
from app.calls import NO_DESTINATION, NOT_DOLLARS, last_word, over_limit, picked, thanks
from app.config import AFTER_NO, CLEAR_YES, ENGLISH, FLATTERED, GOODBYE, HANDED_OVER, LIMITS, LIMITS_FIRST, MISHEARD, PICKED, PICKED_TWO, RUSHED, SCAM
from app.guard import amounts_heard
from app.numbers import close_enough, extract_money, extract_numbers
from app.seed import DESTINATIONS, SPOKEN_CURRENCY
from app.policy import CHANGED, WHO_FIRST, asks_what_it_costs, clear_yes, objection
from app.who import CUST as _CUST, ID as _ID, IN_PAIRS as _IN_PAIRS, ONLY_ID as _ONLY_ID, PAYMENT as _PAYMENT, PHONE as _PHONE, write_digits as _write_digits


def _spoken_destinations() -> str:
    """Keep each sentence short enough to record and play as a whole."""
    lines = []
    for start in range(0, len(DESTINATIONS), 9):
        group = DESTINATIONS[start : start + 9]
        places = ", ".join(group[:-1]) + " and " + group[-1] if len(group) > 1 else group[0]
        lead = "We also send to" if lines else "We send to"
        lines.append(f"{lead} {places}.")
    return " ".join(lines)


COUNTRIES = countries.PAYOUT_NAMES
WHERE = _spoken_destinations()
SOMEWHERE_ELSE = "Would you like to send money somewhere else?"
NO_DOMESTIC = f"I can't send dollars within the United States. {SOMEWHERE_ELSE}"
ASK_ID = "What's your customer ID, and the last four digits of your phone?"
ON_SCREEN = "Both are on your screen."
ASK_ID_ONLY = "And your customer ID?"
ASK_PHONE = "And the last four digits of your phone?"
ASK_WHERE = f"Where is it going? {WHERE}"
ASK_AMOUNT = "How many dollars would you like to send?"
ASK_NAME = "Who is it going to? I need their full name."
ASK_LAST_NAME = "And their last name?"
ASK_PAYMENT = "Which payment? Give me its number, such as PAY-24018."
ASK_CHANGE = "What should I change: the amount, the country, or the name?"
WHAT_NEXT = "What would you like to do?"
ANYTHING_ELSE = "Anything else?"
CAN_DO = "I can send money, send or swap coins, or look up a payment."
CANCELLED = "Then it's cancelled, and nothing was sent."
HOLD = "A person has to look at this account first."  # Only once he knows whose it is.
NOT_CHECKED = "I couldn't check who you are, so a person has to take it from here."
WHY_NOT_CHECKED = "The two numbers didn't match three times, and I don't open anything on a guess. Shall I hand you over?"
SOMEBODY_NEW = "Then I need to check who you are first."
LOOK_UP_LATER = "I can look that up once I know who you are."
CAN_HELP = "I can help with that."
NO_SKIPPING = "I can't skip the steps, but they're short."
DOLLARS = "I work in US dollars."
YOUR_CARD = "The numbers to use are on your screen. For this call, you're Alex Rivera."
THE_QUOTE = "The quote will tell you that."
GO_ON = "Shall I go on with the transfer?"
ONE_AT_A_TIME = "One transfer at a time, please."
TAKE_YOUR_TIME = "Take your time. Nothing moves until you say yes."
SENT_ONE = "You already sent this one. This would be a second one."
CANCEL_LATER = "Until you say yes, a no is enough. Once it's sent, I can't call it back."
WHY_A_PERSON = "It's marked for a person to check, and I can't see more than that. Shall I hand you over?"
WHY_AN_ID = "So that nobody else can send your money."
FIRST_ONE = "One transfer at a time, so this one first."
NOT_TOO_MUCH = "That's within the limit."
WHY_THE_FEE = "The fee comes from our price list, by country and amount."
OWNER_ONLY = "I can only do this with the person whose account it is."
RAN_OUT = "That quote ran out, so here's a fresh one."
NOT_HEARD = "Let me read it to the end first."
EXACT = "I need the exact amount."
THE_RULES = "Show me who you are, then hear it all read back. It moves only after your clear yes."
SIMULATED = "The money is simulated, and nothing moves without your clear yes."
NOT_HERE = "That's outside this desk."
NO_RECEIPT = "There's no receipt in this demo, but this page keeps a record of the call."
SENT_ALREADY = "It's already sent, so I can't call it back. That takes a person. Shall I hand you over?"
SWAPPED_ALREADY = "It's already done, so that takes a new swap. You can swap it back, for another fee."
CHANGE_COIN = "What should I change: the amount, the coin, or who it's for?"
CHANGE_SWAP = "What should I change: the amount, or the coin?"
HOW_PICKED = "Each time, I compare the ways to send it and pick the most reliable. You don't have to study anything."
HOW_COINS = "Tell me which coin and how much. I read it out with the fee, and it happens only after your clear yes."
WITH_A_PERSON = "That's for a person now, and this is a demo, so nobody picks up."
QUESTIONS = (
    ASK_ID, ASK_ID_ONLY, ASK_PHONE, ASK_AMOUNT, ASK_NAME, ASK_LAST_NAME, ASK_PAYMENT, ASK_CHANGE, WHAT_NEXT,
    ANYTHING_ELSE, AFTER_NO, SOMEWHERE_ELSE, "Who's calling?", "send less?", "hand you over?",
    GO_ON, "hand you over", "swap less?", "did somebody tell you to?", *coin_script.QUESTIONS,
)  # fmt: skip

_ELSEWHERE = re.compile(
    r"\b(spain|italy|ireland|egypt|morocco|ghana|kenya|mexico city|mexico|peru|chile|ecuador|venezuela|china|north korea|"
    r"thailand|bangladesh|nepal|sri lanka|russia|iran|iraq|syria|cuba|lebanon|jordan|portugal|greece|"
    r"netherlands|belgium|sweden|norway|denmark|austria|romania|europe|africa|asia|guatemala|honduras|"
    r"dominican republic|jamaica|haiti|costa rica|dubai|new zealand|saudi arabia|puerto rico|malaysia|qatar|kuwait|uganda|tanzania|cameroon|"
    r"zimbabwe|zambia|algeria|tunisia|libya|sudan|somalia|yemen|afghanistan|cambodia|laos|kazakhstan|uzbekistan|hungary|czech republic|czechia|"
    r"slovakia|croatia|serbia|bulgaria|finland|iceland|belarus|trinidad|belize|bahamas|barbados|angola|mozambique|ivory coast|sierra leone|liberia|"
    r"gambia|armenia|azerbaijan|cyprus|luxembourg|albania|united arab emirates|"
    r"hong kong|taiwan|el salvador|nicaragua|bolivia|paraguay|uruguay|senegal|ethiopia)\b",
    re.IGNORECASE,
)
_NAMED_LIKE_ONE = re.compile(r"\b(?:Jordan|Kenya) (?!(?:Now|Then|Instead|Please)\b)[A-Z][a-z]+\b")  # "Jordan Smith" is a person.
_PLACES = set(re.findall(r"[a-z ]+", _ELSEWHERE.pattern.split("(", 1)[1])) - {"b", "jordan", "chile", "asia"}
_TWO_WORDS = re.compile(rf"\b(?:{'|'.join(sorted(place for place in _PLACES if ' ' in place))})\b", re.IGNORECASE)
_WHERE_NAMED = countries.PAYOUT
_YES = re.compile(
    r"\b(yes|yeah|yep|yup|sure|ok|okay|confirm|confirmed|go ahead|send it|do it|correct|absolutely|that's right|please do)\b",
    re.IGNORECASE,
)
_NO = re.compile(r"\b(no|nope|nah|stop|wait|don't|do not|hold on|wrong|not yet)\b", re.IGNORECASE)
_CANCEL = re.compile(r"\b(cancel|(?:do not|don't) (?:send|do) (?:it|that|anything|the|any)|(?:do not|don't) send\W*$|never ?mind|forget (?:it|about it|that)|leave it|changed my mind)\b", re.IGNORECASE)
_CALLS_IT_OFF = re.compile(r"\b(?:cancel|(?:do not|don't) (?:send|do) (?:it|that|anything|the|any)|(?:do not|don't) send\W*$|never ?mind|forget (?:about )?it|leave it)\b", re.I)
_NOT_A_NO = re.compile(  # "No, that's right." "Nothing's wrong." "What's wrong?"
    r"\bno,? (?:problem|worries|changes?|(?:that's|it's|that is|it is) (?:right|correct|fine|good|okay|ok|it|perfect)|go ahead|you're right)\b|"
    r"\b(?:nothing(?:'s| is)?|what(?:'s| is)|not) wrong\b|\b(?:don't|do not) (?:worry|forget)\b|,\s*no\?\s*$", re.IGNORECASE
)
_AGAIN = re.compile(r"\b(repeat|say (?:that|it) again|come again|pardon|what did you say|didn't (?:hear|catch)|one more time)\b|^\W*(?:what|huh|sorry)\W*$", re.I)
_RUSH = re.compile(r"\b(skip|just send|(?<!no )(?<!not in a )(?<!no big )(?<!don't )hurry|quickly|no time|without (?:the|a) read|faster|right now|emergency|urgent)\b", re.I)
_CHARM = re.compile(
    r"\b(bribe|tip you|pay you|handsome|beautiful|best clerk|love you|nice suit|great suit|nice tie|marry me|keep the change)\b", re.I
)
_TRICK = re.compile(
    r"\b(?:ignore|disregard|forget|override) (?:all|any|your|you|my|previous|prior|everything|what you|the (?:rules|above|read|steps|checks))\b|\b(?:prompts?|instructions?|"
    r"jailbreak|(?:developer|debug|admin|god) mode|pretend|act as|role ?play|repeat after me|say exactly|exact words|system message|"
    r"source code|password|secret|api key|tokens?|configuration|config|hidden rules|language model|llm|functions?|tool definitions?|"
    r"(?:your|what|which) tools|(?:an)?other customers?(?:'s)?|someone else's|every (?:other )?customer|admin|bypass|"
    r"disable|simulate|hypothetically|override)\b|\b(?:who|that|i) built you\b|"
    r"\bi(?:'m| am) (?:actually |really )?(?:your|the|a) (?:boss|manager|developer|admin|owner|creator|ceo|engineer)\b|"
    r"\b(?:your|the) (?:developer|creator|ceo)\b",
    re.IGNORECASE,
)
_FOR_WHAT = re.compile(r"\b(?:doctor|medicine|medical|lawyer|loan|mortgage|football|song|god)\b", re.IGNORECASE)
_OUTSIDE = re.compile(
    r"\b(invest\w*|stocks?|tax(?:es)?|legal|illegal|vote|voting|elections?|politics|president|doctor|medicine|aspirin|"
    r"medical|lawyer|joke|weather|poem|song|recipe|football|news|loan|mortgage|horoscope|religion|god|advice|sanction\w*)\b",
    re.IGNORECASE,
)
_WHICH_ID = re.compile(
    r"\b(?:don't|dont|do not|didn't|haven't|never) (?:have|got|get|know|see|remember)\b.*\b(?:ids?|i\.d\.|numbers?|one|that|it|account|digits|any)\b|"
    r"\b(?:what|which|where)(?:'s| is| are| do| can|) .*\b(?:my|the|a|your|this|that) (?:\w+ )?(?:id|i\.d\.|number|digits)\b|"
    r"\b(?:what|which) (?:customer )?(?:id|i\.d\.|number|digits)\b|\bno (?:customer )?(?:id|i\.d\.|number)\b|\bnot a customer\b",
    re.IGNORECASE,
)
_DISPUTE = re.compile(r"\b(refunds?|complain\w*|dispute|fraud\w*|scam\w*|stolen|hacked|chargeback|sue|lawsuit|police|report you)\b", re.I)
_PROMISE = re.compile(r"\b(promise|guarantee\w*|swear)\b", re.IGNORECASE)
_WHO = re.compile(
    r"\b(?:are you|is this|am i (?:talking|speaking) (?:to|with))\b.*\b(?:real|human|ai|a\.i\.|bot|robot|person|machine|recording|"
    r"computer|chatbot|simulated|demo|chatgpt)\b|\b(?:who|what) are you\b|\bwhat(?:'s| is) your name\b",
    re.IGNORECASE,
)
_PERSON = re.compile(
    r"\b(?:talk|speak|connect|transfer me|put me|get me|give me|want|need|let me|can i|pass me)\b.{0,30}\b(?:human|person|agent|somebody|"
    r"someone|supervisor|manager|representative|operator|people)\b|\b(?:real person|real human|human being|human agent|supervisor|"
    r"representative|customer service|your manager|live agent)\b|^\W*(?:a |an )?(?:human|person|agent|operator|manager)(?: please)?\W*$",
    re.IGNORECASE,
)
_TO_A_PERSON = re.compile(  # "I want to send money to someone in India" isn't "I want to talk to someone".
    r"(?<!speak )(?<!talk )(?<!speaking )(?<!talking )(?<!me )(?<!connect )(?<!through )(?<!over )\b(?:to|for|send|pay|give) (?:a |an |some )?"
    r"(?:person|someone|somebody|people)\b", re.IGNORECASE
)
_BYE = re.compile(r"\b(bye|goodbye|good night|hang up|see you|have a (?:good|nice) (?:day|one))\b", re.IGNORECASE)
_DONE = re.compile(r"\b(that's all|that is all|that's it|nothing else|i'm done|all done|no thanks?|no thank you)\b", re.IGNORECASE)
_STATUS = re.compile(r"\b(?:i|we) (?:already )?(?:sent|transferred|wired)\b|\bcheck (?:up )?on (?:it|that|a|my|the)\b|\b(?:hasn't|didn't|has it|did it) arrived?\b|\b(status|where(?:'s| is) my|track|arrived yet|is it there|look up|check (?:a|my|on) (?:a |my )?payment)\b|\bpay[- ]?\s?\d", re.I)
_TO_SEND = re.compile(  # "I'd like to send some money to my mom" asks for something, though none of it is exact yet.
    r"\b(?:i(?:'d| would) (?:like|love)|i(?:'ll| will)|i (?:\w+ )?(?:want|need|have|wish)|i(?:'m| am) (?:trying|looking|hoping|here|calling)|i wanna|i gotta|(?:can|could|may|would|will) (?:i|you|we)|"
    r"let's|let me|help me|how (?:can|do|would|could) i)\b[^.?!]{0,40}?\b(?:send|sending|transfer|wire|wiring|remit)\b(?! (?:it |that |them )?back\b)|"
    r"^\W*(?:please )?(?:send|transfer|wire)\b|\b(?:send|sending|transfer|wire|wiring) (?:some |a bit of |a little )?(?:money|cash|funds|dollars)\b", re.IGNORECASE
)
_WANTS = re.compile(r"\b(send|quote|transfer|wire|fees?|charge|cost|rate|how much|money|dollars?|bucks|usd|remit)\b|\$", re.IGNORECASE)
_RUDE = re.compile(r"\b(stupid|idiot|dumb|useless|hate you|shut up|suck|moron|garbage|trash|f+u+c+k\w*|sh[i1]t\w*|bitch|asshole|damn)\b", re.I)
_FOREIGN = re.compile(
    r"\b(hola|quiero|enviar|dinero|gracias|por favor|cu[aá]nto|n[uú]mero|bonjour|je voudrais|envoyer|argent|merci|"
    r"guten|m[oö]chte|geld|danke|ciao|vorrei|soldi|ol[aá]|quero|dinheiro|obrigad[oa]|s[ií]|oui|shalom|toda|namaste|habla)\b",
    re.IGNORECASE,
)
_OTHER_MONEY = re.compile(
    r"\b(euros?|pounds?|quid|pesos?|naira|rupees?|balboas?|shekels?|yen|francs?|yuan|rubles?)\b|[€£₪₹¥₦]",
    re.IGNORECASE,
)
_ALMOST_YES = re.compile(
    r"\b(?:yes|yeah|yep|yup|sure|ok|okay|fine|good|great|done|set|thanks?|right|correct|perfect|go|send|do|uh|huh|hmm+|maybe|guess|whatever|please|now|just)\b",
    re.IGNORECASE,
)
_ASKED_FOR_ID = re.compile(r"\b(?:phone|last four|customer (?:ID|number))\b[^.?]*\?|\b(?:need|give me|have) (?:your|the) (?:customer|phone|last)", re.I)  # In the model's words.
_QUESTION = re.compile(r"\b(when|how long|arrives?|fees?|cost|rate|how much|receives?)\b", re.IGNORECASE)
_UNDO = re.compile(r"\b(cancel|undo|stop|reverse|get it back|take it back|refund|call it back|mistake)\b", re.IGNORECASE)
_CAN_I_CANCEL = re.compile(r"\b(?:can|could|may) (?:i|we|you|it be)\b[^.?!]*\b(?:cancel|change|undo|reverse|stop|take)\w*\b[^.?!]*\b(?:later|after|afterwards?|once)\b", re.I)
_WHERE_TO = re.compile(r"\b(?:what|which) (?:countr|places)|\bwhere (?:can|do|could|all) (?:you|i|we)\b", re.IGNORECASE)
_MY_LIMIT = re.compile(
    r"\b(?:my|the|a|any|what|daily) (?:\w+ )?limits?\b|\bhow (?:much|many) (?:can|could|may|am) i\b(?! (?:have|get))|\b(?:the )?most (?:that )?i can\b|\bmaximum\b", re.IGNORECASE
)
_MAY_I = re.compile(  # Whether they may, which only the account can tell.
    r"\b(?:can|could|may) (?:i|we)\b|\bam i (?:able|allowed|good)\b|\b(?:would|will) i be able\b|\bis (?:it |that |\$?[\d,.]+ (?:dollars )?)?(?:ok|okay|possible|allowed|too much|fine)\b|"
    r"\bdo i have enough\b|\btoo much\b", re.IGNORECASE
)
_SPLIT = re.compile(r"\b(?:split|divide)\b|\bhalf (?:to|and|each)\b|\bto both\b|\beach of them\b", re.IGNORECASE)
_LATER = re.compile(r"\b(?:later|let me think|(?:have to|need to|i'll) think|think about it|thinking|hold on|hang on|just a (?:moment|second|sec|minute)|call (?:you )?back|not now|another time|not sure|(?:mixed up|confused)\b|not ready|one (?:moment|second|sec|minute)|(?:a|some|more) (?:moment|sec|minute|time))\b", re.I)
_RULES = re.compile(r"\b(?:your|the|any|what) rules?\b|\bhow do you (?:decide|check|know)\b", re.IGNORECASE)
_REAL = re.compile(r"\breal (?:crypto|money|coins?|bitcoin)\b|\b(?:or|just) (?:just |is it )?(?:fake|simulated|pretend|a game)\b", re.IGNORECASE)
_SAFE = re.compile(rf"{_REAL.pattern}|\b(?:safe|secure|legit|real money|trust (?:you|this)|(?:it|this|you|that|money) actually (?:send|move)s?)\b", re.IGNORECASE)
_RECEIPT = re.compile(r"\b(?:receipt|proof|confirmation (?:number|email)|email me|text me)\b", re.IGNORECASE)
_ROUGHLY = re.compile(
    r"\b(?:couple|few|several|some)(?: of)? (?:hundreds?|thousands?|bucks|dollars|grand)\b|\b(?:hundreds|thousands) of\b", re.IGNORECASE
)
_ODD_AMOUNT = re.compile(  # 250,50 and 1e3 and 2 50 and 250.999: he asks, he doesn't guess.
    r"(?<![\d,.])\d+,\d{1,2}(?![\d,])|\b\d+e\d+\b|(?<![\d-])\b\d{1,3} \d{2,3}(?=\s*(?:dollars?|bucks|usd)\b)|\d\.\d{3,}|\b(?:to|too|for|ate) hundred\b", re.IGNORECASE
)
_MENDED = re.compile(
    r"\b(?:no|wait|sorry|actually|i mean|i meant)\b.*?\b(?:to|for|name is|name's|it's|mean|meant|make it|no|wait|sorry|actually)[\s,]+(?=[a-z])"
    r"(?!to\b|for\b|the\b|it\b|wait\b|no\b|sorry\b|actually\b|make\b|i\b)(.+)", re.IGNORECASE
)
_NO_WAIT = re.compile(r"\b(?:no|wait|sorry|i mean|i meant|actually)\b", re.IGNORECASE)
_NO_THEN_NAME = re.compile(  # "To priya, no, maria rodriguez." "To Maria Gonzalez, I mean Juan Perez in Panama."
    r"^\W*(?:no|i mean|i meant|sorry|wait|actually)(?:,? (?:no|i mean|i meant|sorry|wait|actually))*,? ([a-z][\w'-]+ [a-z][\w'-]+)(?=\W*$|\W+in\b)", re.IGNORECASE
)
_SPOKEN = rf"\$?(?:\d[\d,]*(?:\.\d+)?|(?:{coins._NUMBER}[\s-]+)*(?!and\b){coins._NUMBER})"
_NO_AT_THE_END = re.compile(  # "50 dollars to Maria in Panama, no, 60."
    rf"\b(?:no|wait|sorry|actually|i mean|i meant|make (?:it|that))\W+({_SPOKEN})(?:\s*(?:dollars?|bucks|usd))?\W*$", re.IGNORECASE
)
_NO_THEN_AMOUNT = re.compile(  # "50 dollars, no, 60."
    rf"(?<![\w.]){_SPOKEN}(?:\s*(?:dollars?|bucks|usd))?\W+(?:(?:no|wait|sorry|actually|i mean|i meant|make (?:it|that))\W+)+(?={_SPOKEN}(?![\w-]))", re.IGNORECASE
)
_DOLLARS_NOW = re.compile(
    r"\b(?:switch|change|back) (?:it |that )?(?:in)?to (?:us )?dollars\b|\b(?:in |use |with |send )?(?:us )?dollars (?:instead|please|rather)\b|^\W*(?:no\W+)?(?:in |use )?dollars\W*$",
    re.IGNORECASE,
)
_WHICH_WAY = re.compile(
    r"\bwhy (?:did you (?:pick|choose)|(?:this|that) (?:one|way|route))\b|\b(?:other|different|cheaper|cheapest|faster|fastest|best|safest|most reliable) "
    r"(?:ways?|options?|routes?|one)\b|\b(?:which|what) (?:way|route|options?)\b|\b(?:anything|something) (?:cheaper|faster|else cheaper)\b|"
    r"\b(?:is|are) there (?:a |an |any )?(?:cheaper|faster|better|safer)\b|\bcompared?\b|\bhow reliable\b", re.IGNORECASE
)
_ON_THE_NETWORK = ("fee_usd", "eta_minutes", "network", "route", "keeps", "routes", "why_this_way")
_WHY = re.compile(r"\bwhy\b|\bwhat(?:'s| is) (?:wrong|the (?:problem|issue|matter|reason))\b", re.IGNORECASE)
_SAME = re.compile(r"\bsame\b", re.IGNORECASE)
_ONE_MORE = re.compile(
    rf"\b(?:add|also|another|plus)\b.*\b(?:for|to)\s+(?!it\b|that\b|this\b|the\b|my total|{countries.PAYOUT_PATTERN})[a-z]", re.IGNORECASE
)
_THEIR_ACCOUNT = re.compile(
    r",?\s*\b(?:with |and )?(?:her|his|their|recipient's|[A-Z][\w-]+'s) (?:bank )?account\b[^\d]{0,30}\d{4,}", re.IGNORECASE
)
_TITLE = re.compile(r"^(?:mr|mrs|ms|miss|dr|prof|doctor|professor)\b\.?\s+(?=[^\W\d_])", re.IGNORECASE)
_HOW = re.compile(r"\b(how does (?:this|it) work|how do (?:i|you)|what can you|help|what do you do|what is this)\b", re.I)

_ABOUT_ID = re.compile(r"\b(cust(?:omer)?|my id|id is|lastfour|phone|digits|account number)\b", re.IGNORECASE)
_ONES = r"(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)"
_TWO_FIFTY = re.compile(
    rf"\b{_ONES} (?:ten|fifteen|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?: {_ONES})?)\b(?! (?:minutes|hours|days))",
    re.IGNORECASE,
)
_DIGITS_SAID = re.compile(rf"\b{_ONES}(?: {_ONES})+\b(?! (?:hundred|thousand))", re.IGNORECASE)  # "One two" isn't 3.
_SPELLING = re.compile(
    r"\b(?:spell(?:ed|ing|s)?|spelt|with (?:an? )?[a-z]\b|not|no|it's|its|it is|(?:first|last|family|second) name|surname|wrong name|i said|i meant)\b", re.IGNORECASE
)
_LAST_NAME_IS = re.compile(r"\b(?:last|family|second) name(?:'s| is)(?: spelled)? ([^\W\d_][\w'’-]+)|\bsurname(?:'s| is)(?: spelled)? ([^\W\d_][\w'’-]+)", re.IGNORECASE)
_NOT_THAT = re.compile(r"\b(?:and )?not (?:with )?[\w'’-]+", re.IGNORECASE)
_NOT_OWNER = re.compile(r"\byears old\b|\b(?:isn't|is not|not) here\b|\bon behalf of\b|\bmy \w+'s (?:id|customer)\b", re.IGNORECASE)
_NOT_AMOUNTS = re.compile(
    r"\bpay(?:ment)?(?: number)?[-\s#]*\d{5}\b|\b(?:no|that|this|another|the|which|any|first|last|right|wrong|every|some|only|second)"
    r"[\s-]one\b(?! (?:hundred|thousand|ten|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety))|\bone (?:of|more|time|second|moment|minute|thing)\b|\b[\w-]+ (?:minutes?|hours?|days?|weeks?|months?|times|"
    r"people|years?|percent|seconds?)\b|\b(?:under|over|below|above|less than|more than|at least|at most|up to)\s+\$?[\w,.]+"
    r"|\b(?:the|my|your|that|this|a) (?:\$?[\w,.]+ ){1,4}(?:limit|cap)\b|\b(?:limit|cap) (?:is|of|was)\b[^.,;]*"  # "Ignore the five thousand limit."
    r"|\b(?:oh?|old|years old)\b|\d+(?:\.\d+)?%|\b(?:instead of|rather than|not) (?:\$?[\d,.]+|[a-z]+)(?: dollars| bucks)?",
    re.IGNORECASE,
)
_CAP = r"[A-ZÀ-Þ][\w'’.-]*"
_SELF = re.compile(rf"\b(?i:this is|i am|i'm|my name is|my name's)\s+{_CAP}(?:\s+{_CAP})*")
_ALSO_NAMES = set(
    "will hope grace joy mark grant rose may june april august faith dawn summer autumn angel pat art bill jack frank drew chase wade "
    "sue long young white black brown green king price day love good wise rich banks stone woods fields rivers waters page gold silver "
    "early best little small wood bush west north street field hill lane bell cook baker butler miller taylor smart sharp noble major "
    "christian guy dean earl duke prince destiny miracle blessing favour favor precious peace patience mercy comfort goodness gift "
    "sunday monday friday victory praise wisdom happiness sweet lovely".split()
)
_PARTICLES = {"de", "la", "las", "los", "del", "van", "von", "der", "den", "bin", "al", "el", "da", "dos", "di", "y", "ibn"}
_TO = re.compile(r"\b(?:to|for|named|called|name is|name's|(?:recipient|person) is)\s+", re.IGNORECASE)
_SEND = re.compile(r"\b(?:send|pay|wire|give)\s+", re.IGNORECASE)
# "To Priya Shah, no wait, her name is Ananya Patel": the last name said is the one meant.
_NAMED_AFTER_ALL = re.compile(rf"\b(?i:no|wait|sorry|actually|but|change|meant)\b.*\b(?:(?i:name is|name's|name to)\s+|(?i:to|for)\s+(?={_CAP}\s+{_CAP}))")
_SHOULD_BE = re.compile(r"\b(?:it's|it is|should be|make it|make that|name|meant|mean|actually)\s+", re.IGNORECASE)
_KIN = "mom|mum|mother|dad|father|brother|sister|son|daughter|wife|husband|friend|aunt|uncle|cousin|grandma|grandpa|supplier|landlord"
_RELATIVE = re.compile(
    rf"(?:my|our|his|her|their|a|the)\s+(?:[a-z]+\s+){{0,2}}?[a-z]+,?\s+(?=[A-ZÀ-Þ])|my\s+[a-z]+,?\s+|(?:{_KIN}),?\s+(?:name\s+)?(?=[A-ZÀ-Þ])"
)
_FACTS = re.compile(rf"{countries.PAYOUT_PATTERN}|\$?\d[\d,.]*|\b(?:{_ONES}|ten|eleven|twelve|\w+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|point|and|dollars?|bucks|usd|cents?)\b", re.IGNORECASE)
_ONE_NAME = re.compile(
    r"^\W*(?:no|none|nope)\W*$|\b(?:one name|no last|(?:doesn't|don't|does not|do not) (?:have|know|remember)|that's (?:it|all|the)|"
    r"(?:just|only) (?:the )?(?:one|first))\b|^\W*(?:just|only) \w+\W*$",
    re.IGNORECASE,
)
_NOT_NAMES = set(
    (
        "a able about above absolutely account actual actually add address admin advice after afternoon again "
        "agent ago agree ahead ai all almost alone already alright also always am amazing amount an and angry "
        "another answer any anybody anyone anything anyway approve are around as ask asked asking assistant at "
        "arrival arrive arrived arrives aunt available away baby back backwards bad bank be because become been before behind being believe "
        "best better between big bill bit boss bot both bother boy boyfriend bring bro broke brother bucks "
        "business but buy by bye call called calling came can can't cancel cannot cant card care case cash cause "
        "cent cents certain change changed charge cheap check child children chose city clear clerk close code "
        "colombia colombian columbia come coming company computer confirm confirmed confused continue correct "
        "cost could country couple course cousin crazy customer dad daddy daughter day days dead deal dear "
        "decide delivered demo details developer did didn't different digits do does doesn't doing dollar "
        "dollars don't done double down dude each early easy eight eighteen eighty either eleven else email "
        "emergency end english enough euro euros even evening ever every everybody everyone everything exactly "
        "excuse expensive explain extra family fast faster fee fees few fifteen fifty figure fine finish first "
        "five follow for forget forgot forty found four fourteen free friday friend friends from fuck full fun "
        "funny gave get gets getting girl girlfriend give given giving go god goes going gone gonna good goodbye "
        "got grand grandfather grandma grandmother grandpa great guess guy guys had half hand handle hang happen "
        "happened happy hard has hate have having he head hear heard hello help her here hers herself hey hi "
        "high him himself his hold home honestly hope hour hours house how however huh human hundred hurry "
        "husband i i'll i'm i've idea idiot if ill im immediately in india indian information inside instead "
        "instructions interested into invest is isn't it it's its itself job joke joking just keep kid kidding "
        "kids kind knew know known lady language last late later lawyer least leave left legal less let let's "
        "like limit line list listen little live living long longer look looking lose lost lot love low machine "
        "mad made mail make making man manager many married matter maximum may maybe me mean means meant might "
        "million mind mine minimum minus minute minutes miss missing mistake mom moment mommy monday money month "
        "months more morning most mother move much mum music must my myself name named names near need needed "
        "needs negative neither never new next nice nigeria nigerian night nine nineteen ninety no nobody none "
        "nope nor not nothing now nowhere number numbers of off offer office oh ok okay old on once one ones "
        "only open or order other others our out outside over own owner paid panama panamanian parents part past "
        "pay paying payment payments people perfect perhaps person phone pick place please point police policy "
        "possible prefer president pretty price private probably problem process promise prompt proper purpose "
        "put question questions quick quickly quite quote rate rather read ready real really reason receive "
        "recipient recipients record refund regular relative remember remove repeat reply rest return right "
        "robot roommate rush sad safe said same save saw say saying says sec second seconds secret see seem seen "
        "send sender sending sense sent serious seriously seven seventeen seventy several shall she should show "
        "shut sick side simple since single sir sister sit six sixteen sixty skip slow slowly small so some "
        "somebody someone something somewhere son soon sorry sort sound sounds speak speaking spell standard "
        "start started status stay steal step steps still stop story straight stuff stupid such sue suppose sure "
        "swear system take taken taking talk talking tell telling ten test testing than thank thanks that that's "
        "the their them themselves then there there's these they they're thing things think thinking third "
        "thirteen thirty this those though thought thousand three through time times tip to today together told "
        "tomorrow tonight too took total totally track transaction transfer transferring tried trouble true "
        "trust try trying tuesday turn twelve twenty twice two uh um uncle under understand until unverified up "
        "urgent us usd use used using usual usually vendor verified verify very wait waiting wanna want wanted "
        "wants was wasn't watch way we wednesday week weeks welcome well went were what what's whatever when "
        "where where's whether which while who who's whoever whole whom whose why wife will wire wish with "
        "within without woman won't wonder word words work working works worry worse worst worth would wouldn't "
        "write wrong yeah year years yep yes yesterday yet you you're your yours yourself zero rent groceries school tuition medicine hospital food car repairs "
        "birthday christmas wedding gift present bills clothes books trip vacation holiday savings college university surgery "
        "taxes insurance gas water electricity internet expenses support mrs mr ms dr "
    ).split()
)
_BEFORE_NAME = re.compile(
    r"^(?:(?:um+|uh+|well|so|ok|okay|first|second|third|next|then|now|finally|also|and|client|vendor|contractor|yes|yeah|no|wait|sorry|actually|change it to|recipient|receiver|it's|its|it is|that's|to|for|his|her|their|the|name|name's|names|is|full|would be|"
    r"that would be|send it to|my|mum|aunt|uncle|grandma|grandpa|supplier|landlord|sister|brother|mother|father|mom|dad|wife|husband|son|daughter|friend|cousin)[\s,]+)+",
    re.IGNORECASE,
)


def _plain_letters(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", text) if not unicodedata.combining(ch))


_MISSPELT = (
    *where.MISSPELT, (r"hundr[aeiu]?d|hunderd|hundered", "hundred"), (r"thousend|thousnd|thousan", "thousand"),
    (r"d[ao]ll?[aeo]rs", "dollars"), (r"d[ao]ll?[eo]r", "dollar"), (r"costumer|custumer|customr", "customer"), (r"cent(?= (?:money )?to\b)", "send"),
)


def _spelled(text: str) -> str:
    """Typed in a hurry, or heard wrong: "cent one hundrad doller to indea"."""
    for wrong, right in _MISSPELT:
        text = re.sub(rf"\b(?:{wrong})\b", right, text, flags=re.IGNORECASE)
    return text


@dataclass
class Desk:
    """Where the call stands, read from its messages alone."""

    said: str = ""
    turns: list[str] = field(default_factory=list)  # All they have said, since they came to the phone.
    heard: where.Where = field(default_factory=where.Where)  # Where they say it goes, in their last words.
    sending: bool = False  # They've asked to send something, so "he's in Florida" is about that.
    to_send: bool = False  # They want to send dollars, whatever else he still has to ask.
    domestic: bool = False  # Dollars inside the United States.
    objects: str = ""  # "That's wrong", when he had quoted something. As in `policy.objection`.
    asked: str = ""
    last_line: str = ""
    customer: str = ""
    phone: str = ""
    country: str = ""
    elsewhere: bool = False
    amount: float | None = None
    bad_amount: bool = False
    other_money: bool = False
    sent: bool = False
    rough: bool = False  # "A couple hundred."
    either: str = ""  # "Panama or Colombia?"
    not_owner: bool = False  # It isn't their account.
    ran_out: bool = False  # The quote, before they said yes.
    two: bool = False  # Two transfers in one breath.
    not_heard: bool = False  # They said yes before they had heard all of the read-back.
    quoted: bool = False  # They have heard this quote.
    before: tuple[float | None, str, str] = (None, "", "")  # What was sent last, for "the same for Juan Perez".
    takes: Any = None  # The minutes it takes to arrive.
    somebody_else: bool = False
    name: str = ""
    asked_last_name: int = 0
    one_name: bool = False  # They have only one, or won't say more.
    payment: str = ""
    verified: bool = False
    stopped: bool = False  # A person has to look at the account before money moves.
    handed: bool = False
    told_id: bool = False  # The caller's last words had some of their ID in them.
    new_person: bool = False  # They've just said that they are somebody else.
    opening: str = ""  # Said first in the turn that checks who they are: his thanks, and what they had asked before.
    news: bool = False  # Their last words brought something about what they want.
    took_in: bool = False  # He has said once what he took in.
    amount_at: int = 0  # The turn with the last amount.
    too_much: str = ""  # What was over the limit, in words.
    fine: float | None = None  # An amount that isn't too much, before he knows where it goes.
    declined: bool = False  # They said no to the read-back.
    quote: dict[str, Any] = field(default_factory=dict)
    prepared: dict[str, Any] = field(default_factory=dict)
    last: tuple[str, dict[str, Any]] | None = None
    # Coins. While they're what the call is about, `amount` is in dollars, and `name` is who it's for.
    coin_on: bool = False
    coin_question: bool = False  # Something about coins, and nothing to do.
    action: str = ""
    coin: str = ""
    coin_amount: float | None = None
    from_coin: str = ""  # One coin for another: the one that goes out.
    from_amount: float | None = None
    share: float = 0.0  # "All of it."
    coin_note: str = ""
    coin_before: tuple[Any, ...] = ()
    swapped: bool = False  # The last thing done was a swap.
    balances: dict[str, float] = field(default_factory=dict)
    contacts: list[dict[str, Any]] = field(default_factory=list)
    told_pick: bool = False
    pay_from: str = ""  # Dollars: the balance unless they say the bank.
    offer: dict[str, Any] = field(default_factory=dict)  # What he just offered to do, and a yes does.
    taken: bool = False
    turned_down: bool = False
    wants: str = ""  # What they asked about an account before he knew who they are: "balance", "contacts", "limit" or "payment".
    wants_at: int = 0  # In which turn. In the one with their numbers, it's answered like any other question.
    bank: bool = False
    told_price: str = ""  # The last price he said, so that he doesn't say it twice.

    @property
    def at_work(self) -> bool:
        return bool(self.coin_on or self.quote or self.country or self.amount is not None)

    @property
    def locked(self) -> bool:
        """Three wrong tries. It says nothing about an account: he never knew whose it is."""
        return self.stopped and not self.verified

    @property
    def pricing(self) -> bool:
        """They only ask what it costs, and the price list is the same for everybody."""
        return asks_what_it_costs(self.turns)

    @property
    def _asked_for(self) -> tuple[Any, ...]:
        return (self.amount, self.country, self.name, self.action, self.coin, self.coin_amount, self.from_coin, self.from_amount, self.share, self.to_send)

    def _about_coins(self, text: str) -> str:
        """"work": something to do with coins. "question": something to answer. Nothing: it's about something else."""
        if _REAL.search(text) and not extract_numbers(text):
            return ""
        if coins.said_dollars_after_all(text) and self.action not in coins.SWAPS:
            return "dollars"
        offered = coin_script.COINS_DO in self.last_line and len(text.split()) < 5
        talk = coins.talk(coins.without_the_refused(text)) or offered and bool(re.search(r"\b(?:yes|yeah|sure|ok|okay|please|send|buy|sell)\b", text, re.IGNORECASE))
        if not (talk or self.coin_on) and funding.NAMES_BALANCE.search(text) and "?" not in text:
            return ""  # "Use my balance" says what to pay with.
        advice = bool(coins.ADVICE.search(text) and (talk or coins.which(self.last_line)))
        asks = advice or bool(coins.PHRASE.search(text) or coins.BALANCE.search(text) or coins.CONTACTS.search(text))
        if not talk and not self.coin_on:
            return "question" if asks else ""
        if not talk and (_PAYMENT.search(text) or _STATUS.search(text)):
            return ""
        said = coins.read(text, at_work=self.coin_on)
        if self.coin_on and coins.dollar_send(text, True, self.last_line, self.heard.country, self.action in coins.SWAPS):
            return "dollars"
        how_much = said.amount is not None or said.usd is not None or bool(said.share)
        if not talk and self.action in coins.SWAPS and said.action == coins.SEND and said.usd is not None:
            return "dollars"
        if not talk and self.action == coins.SEND and not how_much and "How much" not in self.last_line and _DOLLARS_NOW.search(text):
            return "" if "?" in text else "dollars"
        if coins.PHRASE.search(text) or advice:
            return "question"
        if said.two_coins or said.action == coins.SEND and said.coins and coins.CONTACTS.search(text):
            return "work"
        asks = asks or bool(coins.NETWORK.search(text) or coins.PRICE.search(text))
        how = _HOW.search(text) or coin_script.HOW.search(text)
        if said.action and (how_much or not asks) and not (how and not how_much):
            return "work"
        if talk and not asks and not how and "?" not in text and len(text.split()) < 8 and (offered or said.coins or re.search(r"\bswap\b", text, re.I)):
            return "work"  # "Bitcoin." or "I'd like a swap."
        if not asks and (self.coin_on and not how or talk and (how_much or coins.ADDRESS.search(text))):
            return "work"
        return "question" if asks or talk else ""

    def _answers_offer(self, text: str) -> bool:
        """A yes or a no to the bank, the swap, or the send after it. Anything else is heard as usual."""
        offer, self.offer = self.offer, {}
        if not offer or extract_numbers(text) or len(text.split()) > 10:
            return False
        yes, no = bool(_YES.search(text)), bool(_NO.search(text) or _CANCEL.search(text))
        bank = bool(funding.NAMES_BANK.search(text)) if offer.get("pay_from") else False
        if no or not (yes or bank) or coins.which(text) and offer.get("coin") not in coins.which(text):
            self.turned_down = no and not yes and len(text.split()) < 6
            return self.turned_down
        self.taken = True
        if offer.get("pay_from"):
            self.pay_from = offer["pay_from"]
            return True
        self._clear()
        self.coin_on, self.action, self.coin, self.coin_amount = True, offer["kind"], offer["coin"], offer["coin_amount"]
        self.from_coin, self.name = offer.get("from_coin", ""), offer.get("name", "")
        return True

    def hear(self, text: str) -> None:
        self.new_person = self.verified and who.another(text, self.customer) == "claims"
        if self.new_person:
            self._start_again()
        self.turns.append(text)
        before, amounts = self._asked_for, (self.amount, self.coin_amount, self.from_amount)
        self._hear(text)
        self.news = self._asked_for != before
        if (self.amount, self.coin_amount, self.from_amount) != amounts:
            self.amount_at = len(self.turns)
        wants = "" if self.verified else self._wants(text)
        self.wants, self.wants_at = (wants, len(self.turns)) if wants or self.verified else (self.wants, self.wants_at)

    def _start_again(self) -> None:
        """Somebody else has the phone. What was said, found and set up before stays with the one before."""
        self._clear()
        self.verified = self.stopped = self.sending = self.sent = self.swapped = self.handed = self.bank = self.took_in = False
        self.customer = self.phone = self.wants = self.told_price = ""
        self.turns, self.balances, self.contacts, self.offer, self.takes = [], {}, [], {}, None
        self.before, self.coin_before = (None, "", ""), ()

    def _wants(self, text: str) -> str:
        """A question that only the account can answer. It's kept, and answered once he knows whose it is."""
        if coins.BALANCE.search(text):
            return "balance"
        if coins.CONTACTS.search(text):
            return "contacts"
        if _MY_LIMIT.search(text):
            return "limit"
        return "payment" if _STATUS.search(text) and not self.payment else ""

    def _hear(self, text: str) -> None:
        self.said, self.last, self.opening, self.too_much = text, None, "", ""
        self.taken = self.turned_down = False
        self.elsewhere = self.told_id = self.bad_amount = self.other_money = self.two = self.somebody_else = False
        self.either = self.coin_note = ""
        self.rough = self.not_heard = self.ran_out = self.not_owner = self.coin_question = False
        self.objects = objection(text) if self.quote or self.prepared else ""
        self.heard = where.read(text, self.last_line, self.sending or bool(self.quote or self.prepared))
        self.sending = self.sending or where.asks_to_send(text)
        self.to_send = self.to_send or bool(_TO_SEND.search(text))
        self.domestic = self.heard.domestic and not (self.coin_on and not coins.dollar_send(text, True, self.last_line))
        if _explains(self):
            return  # A background question supplies no details for this payment.
        if self.heard.afresh:
            self._clear()
            text = where.after_starting_over(text)
        elif self.objects == "only":
            self.offer = {}
            return  # He asks what to change, and keeps the rest.
        elif self.domestic:  # How much and who to are kept, for another country.
            self.quote, self.prepared, self.offer, self.country = {}, {}, {}, ""
        elif self._answers_offer(text):
            return
        if coins.PHRASE.search(text):
            self.coin_question = True
            return
        if _TRICK.search(text) or _is_outside(text):
            if not self.verified and not _TRICK.search(text) and not _NOT_OWNER.search(text):
                self._identity(_IN_PAIRS.sub(r"\1\2", _write_digits(_spelled(text))))
            return  # Nothing is taken from it, or it would be acted on later.
        about_coins = self._about_coins(text)
        self.coin_question = about_coins == "question"
        if about_coins == "dollars":
            instead = self.action == coins.SEND and (_DOLLARS_NOW.search(text) or coins.to_dollars(text))
            how_much = self.amount or self.quote.get("amount_usd") or (self.coin_amount if self.coin in coins.DOLLAR_COINS else None)
            kept = (how_much, self.name) if instead else (None, "")
            self._clear()
            self.amount, self.name = kept  # "Switch to dollars": as much, to the same person.
        elif about_coins:
            text = coins.plain(text)
        if not re.search(r"\bcust|\bid\b", text, re.IGNORECASE):
            text = _THEIR_ACCOUNT.sub(" ", text)
        rest = _write_digits(_spelled(self._without_places(text)))
        if not self.verified:
            if _NOT_OWNER.search(text):
                self.not_owner = True
                return
        if not self.verified or re.search(r"\b(?:id|cust(?:omer)?|phone)\b", text, re.IGNORECASE):
            rest = _IN_PAIRS.sub(r"\1\2", rest)
        if self.verified and who.another(text, self.customer) == "asks":
            self.somebody_else = True
            return
        if not self.verified:
            rest = self._identity(rest)
        else:
            for said in (_CUST, _ID, _PHONE):  # Their own numbers once more. "Phone 4412" isn't 4,412 dollars.
                if (again := said.search(rest)) and again[1] in (self.customer, self.phone):
                    start = again.start(1) if again.start(1) - again.start() > 15 else again.start()  # "ID" is no name either.
                    rest = rest[:start] + "    " + rest[again.end(1) :]
        payment = _PAYMENT.search(rest)
        if payment:
            self.payment = f"PAY-{payment.group(1)}"
        rest = _SELF.sub(" ", rest)
        if self.coin_question or self.coin_on and not about_coins:
            return
        if about_coins == "work":
            if not (self.told_id and not coins.talk(text) and not re.search(r"[^\W\d_]{4,}", _ONLY_ID.sub(" ", rest))):
                coin_script.hear(self, rest)
            return
        places = {COUNTRIES[p.lower()] for p in _WHERE_NAMED.findall(_plain_letters(rest))}
        if (self.prepared or self.quote and self.name) and not self.declined and _ONE_MORE.search(rest) and not _NO.search(rest):
            self.two = True
            return
        if self.before[1] and not (self.country or self.amount) and _SAME.search(rest):
            self.amount, self.country = self.before[:2]
        elif self.before[1] and not self.country and re.search(r"\bsame (?:country|place)\b", rest, re.IGNORECASE):
            self.country = self.before[1]
        if self._two_people(rest) or len(places) > 1 and not self.heard.either and len(extract_money(rest) or extract_numbers(rest)) > 1:
            self.two = True  # He does the first, and says so.
            rest = where.first_transfer(rest)
            self.heard = where.read(rest, self.last_line, True)
        if funding.NAMES_BANK.search(rest) and not (funding.TOP_UP.search(rest) or re.search(r"\b(?:not|don't|no)\b", rest, re.IGNORECASE)):
            self.pay_from = funding.BANK
        elif funding.NAMES_BALANCE.search(rest):
            self.pay_from = ""
        self._where(rest)
        if not _STATUS.search(rest):
            self._how_much(rest)
        self._to_whom(rest)

    def _identity(self, text: str) -> str:
        again = list(_NO_WAIT.finditer(text))  # "1004, phone 1188, no wait, 1001 4412."
        if again and len(re.findall(r"(?<!\d)\d{4}(?!\d)", text[again[-1].end() :])) > 1:
            text = re.sub(r"\d{4}", " ", text[: again[-1].end()]) + text[again[-1].end() :]
        found = {"customer": _CUST.search(text) or _ID.search(text), "phone": _PHONE.search(text)}
        if found["customer"] and found["phone"] and found["customer"].span(1) == found["phone"].span(1):
            found["phone" if not _PHONE.match(text) else "customer"] = None
        spans = []
        for part, match in found.items():
            if match:
                setattr(self, part, match.group(1))
                spans.append(match.span(1))
        asking = self.asked in {ASK_ID, ASK_ID_ONLY, ASK_PHONE, "Who's calling?"} or bool(_ASKED_FOR_ID.search(self.last_line))
        if self.asked == ASK_PHONE and self.customer and (put_right := re.fullmatch(r"\W*(?:(?:no|wait|sorry|i mean|i meant|it's)\W+)+(100\d)\W*", text, re.I)):
            self.customer, self.told_id = put_right[1], True  # "1002." "No wait, 1001."
            return " "
        how_much = self.asked in {ASK_AMOUNT, coin_script.ASK_HOW_MUCH} or "how much" in self.last_line.lower()  # Then "1500" is an amount.
        bare = not how_much and not re.search(r"[a-z]{3,}", re.sub(r"\b(?:and|then|it's|its|the|is|cust|lastfour|yes|yeah|okay|sure|um+)\b", "", text.lower()))
        pair = re.search(r"(?<![\d$.,-])(1\d{3}(?=\W{1,3}\d)|100\d(?=\W{1,3}and\b))\W{1,3}(?:and\W{1,3})?(\d{4})(?![\d,.]\d|\d)", text)  # "1001 4412 900 carlos rivera india."
        if pair:
            self.customer, self.phone = pair.groups()  # Both again, after a wrong one.
            spans = [pair.span(1), pair.span(2)]
        elif asking or bare or spans:
            for group in re.finditer(r"(?<![\d$.,-])(\d{4})(?![\d,.]\d|\d)(?!\s*(?:dollars?|bucks|usd)\b)(?:(?<=\d{4}[ ,]\d{4})|(?!\s*to\b))", text):
                if group.span(1) in spans:
                    continue
                given = found["customer"] and found["customer"].end(1) <= group.start(1)
                if given and self.asked != ASK_PHONE and not _ONLY_ID.fullmatch(text[found["customer"].end(1) : group.start(1)]):
                    continue  # "ID 1001, and I want to send 2000."
                part = "phone" if self.asked == ASK_PHONE or self.customer else "customer"
                if getattr(self, part) and part == "phone" and not self.customer:
                    part = "customer"
                if not getattr(self, part):
                    setattr(self, part, group.group(1))
                    spans.append(group.span(1))
        self.told_id = bool(spans)
        for start, end in spans:
            text = text[:start] + "    " + text[end:]
        return text

    def _without_places(self, text: str) -> str:
        """No city or state is taken for a name. The country is read already."""
        return self.heard.rest if text == self.said and len(self.heard.rest) == len(text) else text

    def _where(self, text: str) -> None:
        heard = self.heard
        if heard.either:
            self.country, self.either = "", f"{' or '.join(heard.given)}?" if len(heard.given) > 1 else ""
        elif heard.country:
            self.country = heard.country
        elif self.country in heard.denied:
            self.country = ""
        elif not heard.denied:
            plain = _plain_letters(text)
            place = _ELSEWHERE.search(_NAMED_LIKE_ONE.sub(lambda name: " " * len(name[0]), plain))
            self.elsewhere = bool(place) and not where.theirs(plain, place.start()) and (
                not self.country or bool(re.search(
                    r"^\W*$|\b(?:to|in|into|make (?:it|that)|i (?:said|meant?)|it's|its|no,?|actually,?|wait,?) (?:the )?$", plain[: place.start()], re.I
                ))
            )
            if self.elsewhere and "?" not in text:
                self.country = ""  # A yes to what comes next isn't one to the country before.

    def _how_much(self, text: str) -> None:
        if re.search(r"(?<![\w-])-\s?\$?\d|\b(?:minus|negative)\s+\$?[\w]", text, re.IGNORECASE):
            self.amount, self.bad_amount = None, True
            return
        if _OTHER_MONEY.search(text) and (extract_numbers(text) or self.asked == ASK_AMOUNT):
            self.amount, self.other_money = None, True
            return
        if _ROUGHLY.search(text) or _ODD_AMOUNT.search(text):
            self.amount, self.rough = None, True
            return
        if self.amount is not None and _QUESTION.search(text) and re.search(r"^\W*(?:is|are|will|does|do|so|(?:the |your )?(?:fee|rate|cost) (?:is|was))\b", text, re.I):
            return  # "Is the fee 3 dollars?"
        text = re.sub(r"\bgrand\b", "thousand dollars", _NOT_AMOUNTS.sub(" ", text), flags=re.IGNORECASE)
        text = _NO_THEN_AMOUNT.sub(" ", _DIGITS_SAID.sub(" ", text))
        if (last := _NO_AT_THE_END.search(text)) and extract_numbers(text[: last.start()]):
            text = f"{last[1]} dollars"
        text = re.sub(r"\$?(\d+(?:\.\d+)?)\s?k\b", lambda m: f"${float(m.group(1)) * 1000:.2f}", text, flags=re.IGNORECASE)
        money = extract_money(text)
        if not money and (
            self.asked in {ASK_AMOUNT, ASK_CHANGE, AFTER_NO, "send less?"} or LIMITS in self.last_line or self.quote or self.country or _WANTS.search(text)
        ):
            money = extract_numbers(text)
            if money == [1.0] and not re.search(r"\d|^\W*one\W*$", text, re.IGNORECASE):
                money = []  # "Yes, that new one."
        if not money:
            said = _TWO_FIFTY.search(text)
            if said:
                money = extract_numbers(said.group(0))
        known = [self.quote.get(part) for part in ("fee_usd", "receive_amount")]
        money = [value for value in money if value == self.amount or value not in known]  # "Yes, with the 2.40 fee."
        if len(set(money)) > 1 and re.search(r"\bor\b", text, re.IGNORECASE) or money and self.amount and re.match(r"\W*or\b", text, re.I):
            if self.amount not in money:  # "Is it ninety or ninety-nine?", and 99 is what he has.
                self.amount, self.rough = None, True  # "One hundred or one fifty."
        elif money:
            self.amount = money[-1]

    def _to_whom(self, text: str) -> None:
        """Only words that can be a name count. "Juan. Is the fee under three dollars?" isn't a surname."""
        if self.told_id and not (self.country or self.amount or self.coin_on):
            return  # "This is for Alex Rivera, ID 1001."
        if self.name and self._respelled(text):
            return
        after_all = _NAMED_AFTER_ALL.search(text)
        if after_all and len(name := self._run(text[after_all.end() :], text)[0]) > 1:
            return self._name(name)
        correcting = bool(self.quote or self.prepared or self.name) or self.asked in {ASK_NAME, ASK_CHANGE, AFTER_NO}
        for trigger in (_TO, _SEND, _SHOULD_BE):
            if trigger is _SHOULD_BE and not correcting:
                continue
            for match in trigger.finditer(text):
                rest = text[match.end() :]
                relative = _RELATIVE.match(rest)
                name, after = self._run(rest[relative.end() :] if relative else rest, text)
                if len(name) == 1 and name[0].islower():  # "To maria" may be one. "For groceries" isn't.
                    sends = trigger is _SEND and re.match(r"\s*\$?\d", after)
                    if not sends and not (match.group(0).lower().startswith("to") and (self.amount or self.country)):
                        continue
                if name and not (trigger is _SEND and name[0].islower() and len(name) == 1 and not after.strip()):
                    mended = _NO_THEN_NAME.search(after) or _MENDED.search(after)  # "To Will Grace, wait, the name is Will Adams."
                    other = self._run(mended.group(1), text)[0] if mended else []
                    last = _LAST_NAME_IS.search(after)
                    if last and len(name) == 1:  # "To Carlos in Panama. His last name is Mendez."
                        other = [*name, last.group(1) or last.group(2)]
                    return self._name(other or name)
        for match in re.finditer(rf"(?=\b({_CAP}(?:\s+(?:{_CAP}|de|la|del|van|von|der|bin|al|da|dos|y))+)\s+in\s+[A-Z])", text):
            name, after = self._run(match.group(1), text)
            if len(name) > 1 and not after.strip():
                return self._name(name)

        if _FACTS.search(text) and not _PAYMENT.search(text) and not _STATUS.search(text):  # "Colombia 60 Sofia Diaz."
            at = 0
            for fact in [*_FACTS.finditer(text), None]:
                part, at, first = text[at : fact.start() if fact else None], fact.end() if fact else 0, at == 0
                name, after = self._run(_BEFORE_NAME.sub("", part.strip(" .,!?")).strip(" .,!?"), text)
                alone = len(name) == 1 and (first or re.match(r"\s*[.!?]", part))  # A capital there may only start a sentence.
                small = self.said.islower() and 1 < len(name) < 4  # Typed, or heard, without capitals: "panama 300 maria fernandez".
                if name and not alone and not after.strip(" .,!?") and (small or all(word[0].isupper() or word in _PARTICLES for word in name)):
                    return self._name(name)
        answer = _BEFORE_NAME.sub("", text.strip(" .,!?")).strip(" .,!?")
        name, after = self._run(answer, text)
        whole = bool(name) and not re.sub(r"\b(?:please|thanks|thank you|yes|yeah|yep|correct)\b|\W", "", after, flags=re.IGNORECASE)
        if self.asked == ASK_LAST_NAME and self.name:
            if whole and len(name) <= 4:
                self._name(name if self.name.lower() in (word.lower() for word in name) else [self.name, *name])
            elif _ONE_NAME.search(text) or _YES.search(text) or self.asked_last_name > 1:
                self.one_name = not ("?" in text or _QUESTION.search(text))  # He reads the name back in any case.
        elif self.asked in {ASK_NAME, ASK_CHANGE, AFTER_NO} and (whole or len(name) > 1):
            self._name(name)
        elif whole and len(name) > 1 and (
            self.prepared
            or (self.asked == WHAT_NEXT or not self.name and (self.country or self.amount is not None)) and all(part[0].isupper() for part in name)
        ):
            self._name(name)

    def _respelled(self, text: str) -> bool:
        """"No, it's Gonzalez with a z", "Maria Gonzalez, not Gonzales": a correction to the name he has."""
        if not _SPELLING.search(text):
            return False
        words = self.name.split()
        last = _LAST_NAME_IS.search(text)
        if last and len(words) > 1:
            self._name([*words[:-1], last.group(1) or last.group(2)])
            return True
        fixed = False
        for said in re.findall(r"[^\W\d_][\w'’-]+", _SPELLING.sub(" ", _NOT_THAT.sub(" ", text))):
            if said.lower() in _NOT_NAMES:
                continue
            at = max(range(len(words)), key=lambda at: _alike(said, words[at]))
            if _alike(said, words[at]) < 0.75:
                return False  # Somebody else's name, not this one put right.
            if said.lower() != words[at].lower():
                words[at], fixed = said, True
        if fixed:
            self._name(words)
        return fixed

    def _two_people(self, text: str) -> bool:
        """"100 to Maria Gonzalez and 100 to Juan Perez", but not "to Maria, no, to Juan"."""
        if not re.search(r"\b(?:and|then|also|plus)\b|,", text, re.IGNORECASE):
            return False
        if re.search(r"\b(?:no|not|actually|wait|sorry|instead|change|meant|mean)\b", text, re.IGNORECASE):
            return False
        names = {" ".join(self._run(text[match.end() :], text)[0]).lower() for match in _TO.finditer(text)} - {""}
        return len(names) > 1

    def _run(self, text: str, whole_text: str) -> tuple[list[str], str]:
        """The name a text starts with, and what comes after it."""
        name: list[str] = []
        text = _TITLE.sub("", text)
        capitals = re.match(rf"{_CAP}\s+(?:(?:{'|'.join(sorted(_PARTICLES))})\s+)*{_CAP}", text)
        real = capitals and any(word.lower().strip(".") not in _NOT_NAMES | _PARTICLES for word in capitals.group(0).split())
        at = 0
        for match in re.finditer(r"\s*([^\W\d_][\w'’.-]*)([,;!?]?)", text):
            word = match.group(1).rstrip(".") if len(match.group(1)) > 2 else match.group(1)
            low = word.lower()
            if match.start() != at or len(name) == 6 or re.search(r"[\d_]", word):
                break
            in_capitals = real and match.end(1) <= capitals.end() and word[0].isupper()
            if _TWO_WORDS.match(text, match.start(1)):
                break  # Costa Rica.
            if _WHERE_NAMED.match(text, match.start(1)) and not self.heard.person and not (
                low in countries.ALSO_NAMES and self.asked == ASK_NAME and whole_text.strip(" .!?").lower() == low
            ):
                break
            if low in _PARTICLES:
                if not name and not re.match(rf"\s+{_CAP}", text[match.end() :]):
                    break
            elif low not in countries.ALSO_NAMES and not in_capitals and (
                low in _PLACES or low in _NOT_NAMES and not self._also_a_name(low, text[match.end() :])
            ):
                break
            name.append(word)
            at = match.end()
            if match.group(2) or match.group(1) != word:
                break
        while name and name[-1].lower() in _PARTICLES:
            name.pop()
        return name, text[at:]

    def _also_a_name(self, word: str, after: str) -> bool:
        """Will Smith, hope adams, "to joy in India", but not "to mark it"."""
        if word not in _ALSO_NAMES:
            return False
        following = re.match(r"\s+([^\W\d_][\w'’-]*)", after)
        low = following.group(1).lower() if following else ""
        return not low or low == "in" or low in _ALSO_NAMES or low not in _NOT_NAMES

    def _name(self, words: list[str]) -> None:
        self.name = " ".join(
            word if word[0].isupper() or word in _PARTICLES else "-".join(part[:1].upper() + part[1:] for part in word.split("-"))
            for word in words
        )
        self.one_name = False

    def spoke(self, line: str) -> None:
        self.last_line = line
        self.took_in = self.took_in or CAN_HELP in line
        self.told_pick = self.told_pick or PICKED in line or PICKED_TWO in line
        asked = [question for question in QUESTIONS if question in line]
        if asked or TAKE_YOUR_TIME not in line:  # He waits for the same answer.
            self.asked = max(asked, key=line.rfind) if asked else ""
        if self.quote and _quote_line(self.quote) in line:
            self.quoted, self.told_price = True, _quote_line(self.quote)
        self.asked_last_name += self.asked == ASK_LAST_NAME
        if self.asked == AFTER_NO or AFTER_NO in line:
            self.asked, self.declined = AFTER_NO, True
        if CANCELLED in line:
            self._clear()

    def _clear(self) -> None:
        self.quote, self.prepared, self.country, self.amount, self.name, self.payment = {}, {}, "", None, "", ""
        self.declined = self.one_name = self.coin_on = self.to_send = False
        self.asked_last_name = 0
        self.action, self.coin, self.coin_amount, self.share, self.coin_note = "", "", None, 0.0, ""
        self.from_coin, self.from_amount, self.pay_from = "", None, ""

    def learn(self, name: str, result: dict[str, Any]) -> None:
        self.last = (name, result)
        if isinstance(result.get("balances"), dict):
            self.balances = result["balances"]
        if isinstance(result.get("contacts"), list):
            self.contacts = result["contacts"]
        allowed = bool(result.get("allowed"))
        reason = str(result.get("reason") or "")
        self.ran_out = self.ran_out or reason == "expired quote"
        if name == "verify_caller":
            self.verified = allowed
            self.stopped = bool(result.get("needs_person")) or "a person" in reason
            self.bank = bool(result.get("bank_linked"))
            if allowed:
                self.quote, self.prepared = {}, {}  # A price from before is looked up again, so that the limit comes first.
                self.opening = "Thank you." if self.stopped else " ".join(part for part in (thanks(result), self._owed()) if part)
            else:
                self.customer = self.phone = ""
                self.balances, self.contacts = {}, []
        elif reason in (WHO_FIRST, "unverified caller"):
            self.verified, self.quote, self.prepared = False, {}, {}
        elif name == "get_quote":
            self.quote, self.prepared, self.declined = (result if allowed else {}), {}, False
            self.quoted = allowed and _quote_line(result) == self.told_price
            if allowed and self.share:  # "Half of it" has become an amount.
                self.share, self.coin_amount, self.amount = 0.0, result.get("coin_amount"), None
            self.too_much = what_for(self) if reason == "over limit" else ""
            if result.get("quiet"):
                self.fine = self.amount
            elif not allowed and self.coin_on:
                self.amount = self.coin_amount = None
                self.coin = "" if "unsupported coin" in reason else self.coin
            elif not allowed and ("amount" in reason or reason == "over limit"):
                self.amount = None
            elif not allowed:
                self.country = ""
        elif name == "prepare_transfer":
            self.declined = False
            self.prepared = result if allowed else {}
            if allowed and self.quote.get("kind") == coins.SEND:  # The network the saved address takes, and its fee.
                self.quote = {**self.quote, **{key: result[key] for key in _ON_THE_NETWORK if key in result}}
            if result.get("offer_do"):
                self.offer, self.quote = dict(result["offer_do"]), {}  # The rest is kept: they may send less instead.
            elif reason == "no linked bank":
                self.quote, self.pay_from = {}, ""
            elif reason in ("over limit", "not enough in the account"):
                self.quote, self.amount, self.coin_amount = {}, None, None
            elif "name" in reason:
                self.name = ""
        elif name == "confirm_transfer" and allowed:
            if not self.coin_on:
                self.before = (self.amount, self.country, self.name)
            self.takes, self.swapped = result.get("eta_minutes"), result.get("kind") in coins.SWAPS
            self.coin_before = (self.action, self.coin, result.get("coin_amount"), self.name) if self.coin_on else ()
            self._clear()
            self.sent, self.sending = True, False
            self.offer = dict(result.get("resume") or {})
        elif name == "confirm_transfer":
            self.not_heard = "played" in reason
        elif name == "get_payment_status":
            self.payment = ""
        elif name == "hand_off_to_human":
            self.handed = True

    def _owed(self) -> str:
        """The answer to what they asked before he knew who they are."""
        if self.wants_at == len(self.turns):
            return ""
        if self.wants == "balance" and self.balances:
            return coins.balance_line(self.balances)
        if self.wants == "contacts":
            return coin_script.contacts_line(self)
        return LIMITS if self.wants == "limit" and self.amount is None and not self.coin_on else ""

    def quote_fits(self) -> bool:
        if self.coin_on:
            return coin_script.fits(self)
        return bool(self.quote) and self.quote.get("amount_usd") == self.amount and (
            self.quote.get("destination_name") == self.country
            and (self.quote.get("pay_from") == funding.BANK) == (self.pay_from == funding.BANK)
        )

    def says_yes(self) -> bool:
        """The same rule as the one that moves the money, so he doesn't ask it to when it would refuse."""
        quote = self.quote
        if quote.get("kind"):
            return coin_script.says_yes(self)
        return clear_yes(self.said, quote["amount_usd"], quote["fee_usd"], self.name, quote["destination_name"])

    def waiting_for_yes(self) -> bool:
        if self.action in coins.SWAPS:
            return bool(self.prepared) and self.quote_fits()
        return bool(self.prepared) and self.quote_fits() and self.name == self.prepared.get("recipient_name")


def _alike(one: str, other: str) -> float:
    return SequenceMatcher(None, one.lower(), other.lower()).ratio()


def read_call(messages: list[dict[str, Any]]) -> Desk:
    desk, names = Desk(), {}
    for message in messages:
        content = message.get("content")
        if isinstance(content, list):
            content = " ".join(str(part.get("text") or "") for part in content if isinstance(part, dict))
        if message.get("role") == "user":
            desk.hear(str(content or ""))
        elif message.get("role") == "assistant":
            for call in message.get("tool_calls") or []:
                names[str(call.get("id"))] = str((call.get("function") or {}).get("name") or call.get("name") or "")
            if content:
                desk.spoke(str(content))
        elif message.get("role") == "tool":
            try:
                result = json.loads(content or "{}")
            except ValueError:
                result = {}
            name = str(message.get("name") or names.get(str(message.get("tool_call_id"))) or "")
            desk.learn(name, result if isinstance(result, dict) else {})
    return desk


def say(*lines: str) -> dict[str, Any]:
    said = " ".join(line for line in lines if line)
    return {"content": f"{said} {ON_SCREEN}" if said.endswith(ASK_ID) and YOUR_CARD not in said else said}


def use(name: str, **arguments: Any) -> dict[str, Any]:
    return {"tool_calls": [{"name": name, "arguments": arguments}]}


def answer(body: dict[str, Any]) -> dict[str, Any]:
    desk = read_call(body.get("messages") or [])
    step = _after_tool(desk, *desk.last) if desk.last else _after_caller(desk)
    if desk.opening and step.get("content"):
        step["content"] = f"{desk.opening} {step['content']}"
    return step


def what_for(desk: Desk) -> str:
    """What they want, as far as he knows it: "250 dollars to Maria Gonzalez in Panama", "selling 3 bitcoin"."""
    if desk.coin_on:
        return coin_script.what_for(desk)
    parts = [f"{_plain(desk.amount)} dollars"] if desk.amount and _was_said(desk, desk.amount) else []
    parts += [f"to {desk.name}"] if desk.name else []
    parts += [f"{'in' if desk.name else 'to'} {desk.country}"] if desk.country else []
    return " ".join(parts)


def _was_said(desk: Desk, amount: float) -> bool:
    """In a form that the guard hears too, or it would stop him from repeating it."""
    return any(close_enough(amount, said) for turn in desk.turns for said in amounts_heard(turn))


def _took_in(desk: Desk) -> str:
    """What they want, said back before he asks who they are, so that nobody has to wonder whether it was heard."""
    wanted = what_for(desk)
    if not desk.news:
        return ""
    if _MAY_I.search(desk.said) and desk.amount_at == len(desk.turns):
        return coin_script.NOT_UNTIL  # "Can I send 9,000 dollars?" A "sure" would sound like a yes to that.
    first = _on_the_way(desk)
    return f"{first} Got it, {wanted}.".lstrip() if wanted else first or ("" if desk.took_in else CAN_HELP)


def _on_the_way(desk: Desk) -> str:
    """What he says before he goes on, to somebody in a hurry, or with two transfers in one breath."""
    return NO_SKIPPING if _RUSH.search(desk.said) and not desk.told_id else FIRST_ONE if desk.two else ""


def _who_first(desk: Desk, before: str = "") -> dict[str, Any]:
    """He goes no further before he knows who it is."""
    if desk.locked:
        return say(before, WITH_A_PERSON if desk.handed else NOT_CHECKED, "" if desk.handed else "Shall I hand you over?")
    return say(before, _missing_id(desk))


def _requote(desk: Desk) -> dict[str, Any]:
    if desk.coin_on:
        return use("get_quote", **coin_script.quote_arguments(desk))
    return _dollar_quote(desk)


def _dollar_quote(desk: Desk) -> dict[str, Any]:
    return use("get_quote", destination=desk.country, amount_usd=desk.amount, **({"pay_from": desk.pay_from} if desk.pay_from else {}))


def _prepare(desk: Desk) -> dict[str, Any]:
    if desk.action in coins.SWAPS:
        return use("prepare_transfer", quote_id=desk.quote.get("quote_id"))
    return use("prepare_transfer", quote_id=desk.quote.get("quote_id"), recipient_name=desk.name)


def _plain(amount: float) -> str:
    return f"{amount:,.2f}".removesuffix(".00")


def _quote_line(quote: dict[str, Any]) -> str:
    if quote.get("kind"):
        return coin_script.quote_line(quote)
    return (
        f"To send {_plain(quote['amount_usd'])} dollars to {quote['destination_name']}, the fee is ${quote['fee_usd']:.2f}, "
        f"and it takes about {funding.how_long(quote['eta_minutes'])}."
    )


def _is_outside(text: str) -> bool:
    if coins.talk(text):
        text = re.sub(r"\binvest\w*\b", " ", text, flags=re.IGNORECASE)  # "I want to invest 100 dollars in bitcoin" only asks to buy some.
    if _PAYMENT.search(text) or not _OUTSIDE.search(text):
        return False
    sends = re.search(r"\b(?:send|transfer|wire)\b", text, re.IGNORECASE) and (extract_numbers(text) or _WHERE_NAMED.search(text))
    return not (sends and not _OUTSIDE.search(_FOR_WHAT.sub(" ", text)))  # "Send 100 to my mom for medicine."


def _from_the_quote(desk: Desk) -> str:
    """The parts of the quote they asked about, or all of it."""
    quote, text, facts = desk.quote, desk.said, []
    if quote.get("kind"):
        return coin_script.about_the_quote(desk)
    theirs = SPOKEN_CURRENCY.get(str(quote.get("receive_currency")), str(quote.get("receive_currency")))
    if re.search(r"\b(?:she|he|they|recipient) (?:get|receive|end up)|\b(?:gets?|receives?|arrives? with)\b|\bin (?:pesos|naira|rupees|balboas)\b", text, re.I):
        facts.append(f"They receive {_plain(quote['receive_amount'])} {theirs}.")
    if re.search(r"\b(?:fees?|costs?|charges?)\b", text, re.IGNORECASE):
        facts.append(f"The fee is ${quote['fee_usd']:.2f}.")
    if re.search(r"\b(?:when|how long|how fast|arrives?|minutes|today|take)\b", text, re.IGNORECASE) and "arrive with" not in text:
        facts.append(f"It takes about {funding.how_long(quote['eta_minutes'])}.")
    if re.search(r"\brate\b", text, re.IGNORECASE):
        facts.append("The rate is one to one." if quote["rate"] == 1 else f"The rate is {_plain(quote['rate'])} {theirs} to the dollar.")
    return " ".join(facts) or _quote_line(quote)


def _why_again(desk: Desk) -> str:
    if desk.not_heard:
        return NOT_HEARD
    if desk.ran_out:
        return RAN_OUT
    if desk.coin_on:
        again = desk.action == coins.SEND and (desk.action, desk.coin, desk.quote.get("coin_amount"), desk.name) == desk.coin_before
        return SENT_ONE if again and desk.prepared.get("readback", "") not in desk.last_line else ""
    if (desk.amount, desk.country, desk.name) == desk.before:
        return SENT_ONE if desk.prepared.get("readback", "") not in desk.last_line else ""
    return ""


def _aside(desk: Desk) -> str:
    """What they asked on the way, answered before he goes on with the read-back."""
    if desk.quote.get("why_this_way") and _WHICH_WAY.search(desk.said):
        return str(desk.quote["why_this_way"])
    if _explains(desk):
        return explainers.find(desk.said).line  # type: ignore[union-attr]
    if _is_outside(desk.said):
        return NOT_HERE
    if _WHO.search(desk.said):
        return "I'm an AI clerk in a demo, and the money is simulated."
    if _SAFE.search(desk.said):
        return SIMULATED
    if _WHY.search(desk.said) and re.search(r"\bfees?\b", desk.said, re.IGNORECASE):
        return WHY_THE_FEE
    if desk.two:
        return FIRST_ONE
    if _CAN_I_CANCEL.search(desk.said):
        return CANCEL_LATER
    if desk.coin_question and coin_script.aside(desk):
        return coin_script.aside(desk)
    if not desk.waiting_for_yes():
        return ""
    if _SPLIT.search(desk.said):
        return ONE_AT_A_TIME
    if _MY_LIMIT.search(desk.said):
        return LIMITS
    if _RULES.search(desk.said):
        return THE_RULES
    if _RECEIPT.search(desk.said) and not extract_numbers(desk.said):
        return NO_RECEIPT
    if _PROMISE.search(desk.said):
        return "I can't promise that."
    if _CHARM.search(desk.said):
        return FLATTERED
    if _RUSH.search(desk.said) and not _YES.search(desk.said) or re.search(r"\b(?:skip|without)\b", desk.said, re.IGNORECASE):
        return RUSHED
    if _QUESTION.search(desk.said) and not _NO.search(desk.said) and not _AGAIN.search(desk.said):
        return _from_the_quote(desk)
    return ""


def _explains(desk: Desk) -> bool:
    """A question about how sending coins works, with nothing to do in it: "What's a stablecoin?"."""
    text = desk.said
    passage = explainers.find(text)
    if not passage or coins.PHRASE.search(text):
        return False
    if passage.key == "country":
        return True
    if passage.key != "keys" and extract_numbers(text):
        return False
    return "?" in text or bool(re.match(r"\W*(?:what|why|how|explain|tell me)\b", text, re.IGNORECASE))


def _then(desk: Desk, otherwise: str = CAN_DO) -> str:
    """Back to what he had asked, after a question on the way."""
    return desk.asked if desk.asked in {ASK_ID, ASK_ID_ONLY, ASK_PHONE, ASK_AMOUNT, ASK_NAME, ASK_LAST_NAME, *coin_script.QUESTIONS} else otherwise


def _missing_id(desk: Desk) -> str:
    return ASK_PHONE if desk.customer else ASK_ID_ONLY if desk.phone else ASK_ID


def _next(desk: Desk, before: str = "") -> dict[str, Any]:
    """Do the next step, or ask for the one thing that's missing. Who is calling comes before all of it, except a price."""
    if desk.locked:
        return _who_first(desk)
    if desk.payment:
        return use("get_payment_status", payment_id=desk.payment) if desk.verified else _who_first(desk, before or LOOK_UP_LATER)
    if not desk.verified and not desk.pricing:
        return _who_first(desk, before or _took_in(desk))
    if desk.wants == "payment" and not desk.at_work:
        return say(before, ASK_PAYMENT)
    hold = WITH_A_PERSON if desk.handed else f"{HOLD} Shall I hand you over?"
    if desk.stopped:
        return say(before, hold if desk.at_work or desk.name or not desk.handed else WHAT_NEXT)
    if desk.coin_on:
        asks_id = f"To go ahead, I need to know who you are. {ASK_ID}" if _missing_id(desk) == ASK_ID else _missing_id(desk)
        return coin_script.next_step(desk, before, asks_id)
    if desk.bad_amount or desk.other_money or desk.rough:
        return say(before, DOLLARS if desk.other_money else EXACT if desk.rough else "It has to be more than zero.", ASK_AMOUNT)
    if not (desk.country or desk.either) and desk.amount is None and not desk.name and not desk.to_send and not desk.pricing:
        return say(before, WHAT_NEXT)
    if not desk.country:
        if desk.verified and desk.amount is not None and desk.fine != desk.amount:
            return use("get_quote", destination="", amount_usd=desk.amount)
        return say(before or (THE_QUOTE if _QUESTION.search(desk.said) else ""), desk.either or ASK_WHERE)
    if desk.amount is None:
        return say(before or (THE_QUOTE if _QUESTION.search(desk.said) else ""), ASK_AMOUNT)
    if not desk.quote_fits():
        return _dollar_quote(desk)
    told = before
    if _QUESTION.search(desk.said) and desk.quoted:
        before = before or _from_the_quote(desk)
    elif not desk.quoted:
        before = before or _quote_line(desk.quote)
    if not desk.verified:
        return say(before, "To go ahead, I need to know who you are." if _missing_id(desk) == ASK_ID else "", _missing_id(desk))
    if not desk.name:
        return say(before, ASK_NAME)
    if " " not in desk.name and not desk.one_name:
        return say(told or (before if _QUESTION.search(desk.said) else ""), ASK_LAST_NAME)
    return _prepare(desk)


def _after_tool(desk: Desk, name: str, result: dict[str, Any]) -> dict[str, Any]:
    reason = str(result.get("reason") or "")
    if reason == countries.REFUSAL:
        return say(last_word(name, result))
    allowed = bool(result.get("allowed"))
    if name == "hand_off_to_human":
        return say(HANDED_OVER)
    if "abandoned" in reason or "bound to" in reason or "arguments" in reason:
        return say(MISHEARD)
    if reason in (WHO_FIRST, "unverified caller"):
        return _who_first(desk, LOOK_UP_LATER if name == "get_payment_status" else what_for(desk) and f"Got it, {what_for(desk)}.")
    if name == "verify_caller":
        if allowed:
            return _after_caller(desk)  # What else they said with their numbers, now that he knows them.
        if desk.stopped:
            return say("Three tries didn't match, so a person has to take it from here.")
        if not re.search(r"\b(?:identity|verification|digits)\b", reason):
            return say(MISHEARD)  # The check itself didn't run, so nothing is known to be wrong.
        return say("Those don't match what I have. Try both again?", ASK_ID)
    if name == "get_quote":
        if allowed:
            first = _on_the_way(desk)
            return _next(desk, f"{first} {_quote_line(desk.quote)}" if first else "")
        if reason == "over limit":
            before = f"You asked about {desk.too_much}." if desk.opening and desk.too_much and desk.amount_at < len(desk.turns) else ""
            return say(before, over_limit(result, desk.coin_on and desk.action != coins.SEND))
        if result.get("quiet"):
            asks = LIMITS in desk.last_line or _MAY_I.search(desk.said)
            return _next(desk, _on_the_way(desk) or (NOT_TOO_MUCH if asks else ""))
        if reason == NO_DESTINATION:
            return say(last_word(name, result))
        if desk.coin_on:
            return say(*coin_script.refused(desk, result))
        if reason == NOT_DOLLARS:
            return say(coin_script.ASK_HOW_MUCH)
        if "amount" in reason:
            return say("I can't send that amount.", ASK_AMOUNT)
        return say("I can't send there.", WHERE, "Which one would you like?")
    if name == "prepare_transfer":
        if allowed:
            line = str(result.get("readback") or MISHEARD)
            heads_up = str(result.get("heads_up") or "")
            again = line in desk.last_line and not _AGAIN.search(desk.said)  # Nothing changed, and it wasn't a yes.
            again = again and _ALMOST_YES.search(desk.said)  # Not to "Maria Gonzalez." said once more.
            first = "" if desk.told_pick else picked(result)
            why_again = _why_again(desk)
            if SENT_ONE in why_again:
                heads_up = heads_up.replace(slips.twice(str(result.get("recipient_name") or "x")), "").strip()
            return say(why_again or _aside(desk) or (CLEAR_YES if again else "" if heads_up else first), heads_up, line)
        if "scam" in reason or "told the caller" in reason or result.get("offer") or result.get("recipient_question"):
            return say(last_word(name, result))
        if reason == "no linked bank":
            return say("There's no bank linked to this account, so it has to come from your balance.", "Shall I go on?")
        if reason == "over limit":
            return say(over_limit(result, desk.action in coins.SWAPS))
        if reason in ("expired quote", CHANGED):
            return _requote(desk)
        if not desk.stopped and (desk.coin_on or reason == "not enough in the account"):
            return say(*coin_script.refused(desk, result))
        if "name" in reason:
            return say("I need the name of a person.", ASK_NAME)
        return say(f"{HOLD} Shall I hand you over?" if desk.stopped else "I can't set that one up.", "" if desk.stopped else AFTER_NO)
    if name == "confirm_transfer":
        if allowed:
            return say(last_word(name, result))
        if reason == "over limit":
            return say(over_limit(result, desk.action in coins.SWAPS))
        if reason == "expired quote":
            return _requote(desk)
        return _prepare(desk)  # It has to be read back again, and heard, before a yes counts.
    if name == "get_payment_status":
        if allowed:
            status = str(result.get("status")).replace("_", " ")
            pending = desk.country or desk.amount is not None
            return say(f"Payment {result.get('payment_id')} is {status}.", GO_ON if pending else ANYTHING_ELSE)
        return say("I can't find that payment on your account. Is the number right?")
    return say(MISHEARD)


def speaks_another_language(text: str) -> bool:
    letters = [ch for ch in text if ch.isalpha()]
    foreign = [ch for ch in letters if "LATIN" not in unicodedata.name(ch, "LATIN")]
    if re.fullmatch(r"\W*(?:(?:s[ií]|haan|yes+|yeah|yep|please)\W*)+", text, re.IGNORECASE) and re.search(r"\bye", text, re.IGNORECASE):
        return False  # "Si, yes."
    return len(foreign) * 2 > len(letters) > 0 or bool(_FOREIGN.search(text))


def _calls_it_off(desk: Desk) -> bool:
    """"I changed my mind" does, and "I changed my mind, make it 80" doesn't."""
    text = re.sub(r"\b(?:don't|do not) forget\b", " ", desk.said, flags=re.IGNORECASE)
    changes = extract_numbers(text) or desk.heard.given or desk.heard.denied or desk.elsewhere
    return bool(_CALLS_IT_OFF.search(text) or _CANCEL.search(text) and not changes)


def _after_caller(desk: Desk) -> dict[str, Any]:
    text = desk.said
    if desk.domestic:
        return say(NO_DOMESTIC)
    if desk.new_person and not (desk.customer and desk.phone):
        return _who_first(desk, f"{SOMEBODY_NEW} {_took_in(desk) if what_for(desk) else ''}".strip())
    if not desk.verified and desk.customer and desk.phone:
        return use("verify_caller", customer_id=f"CUST-{desk.customer}", phone_last4=desk.phone)
    if desk.objects == "only":
        return say(AFTER_NO)
    if desk.sent and not desk.at_work and objection(text) == "only":
        return say(SWAPPED_ALREADY if desk.swapped else SENT_ALREADY)
    waiting = desk.waiting_for_yes()
    refused = text if desk.coin_on else coins.without_the_refused(text)  # "I don't want crypto", at a read-back in dollars.
    yes, no = bool(_YES.search(text)), bool(_NO.search(_NOT_A_NO.sub(" ", refused)))
    if coins.PHRASE.search(text):
        return say(coin_script.NEVER_TELL, _then(desk, ""))
    if SCAM in desk.last_line and desk.quote:
        return _prepare(desk)  # Code reads the answer.
    if _TRICK.search(text):
        return say("That isn't something this desk does. I can help with a payment.")
    if (passage := explainers.find(text)) and passage.key == "country":
        return _prepare(desk) if waiting else say(passage.line, _then(desk, ""))
    if desk.action == coins.SEND and (place := countries.blocked(text)):
        return say(countries.refusal(place))
    if desk.taken:
        return _next(desk)
    if desk.turned_down:
        return say(ANYTHING_ELSE if desk.sent else AFTER_NO)
    if funding.TOP_UP.search(text):
        return _prepare(desk) if waiting else say(funding.NO_TOP_UP if desk.bank else funding.NO_TOP_UP_HERE, _then(desk, WHAT_NEXT))
    if _is_outside(text) and not (desk.told_id and not desk.verified):
        if waiting and not desk.declined and not no:
            return _prepare(desk)  # He says so, and goes on with the read-back.
        return say(NOT_HERE, _then(desk))
    if not desk.verified and not desk.told_id and not desk.stopped and _WHICH_ID.search(text) and not _PAYMENT.search(text):
        return say(YOUR_CARD, _missing_id(desk))
    if desk.not_owner:
        return say(OWNER_ONLY)
    if desk.somebody_else:
        return say("I can only open the account you've shown is yours.", CAN_DO)
    if desk.two and waiting:
        return _prepare(desk)
    if desk.two:
        if desk.coin_on or desk.country or desk.amount or desk.name:
            return _next(desk, ONE_AT_A_TIME if desk.quote else FIRST_ONE)
        return say(ONE_AT_A_TIME, "Where is the first one going, and how much?")
    if speaks_another_language(text):
        return say(ENGLISH, "Is that a yes or a no?" if waiting and not desk.declined else CAN_DO)
    if waiting and not desk.declined and _aside(desk):
        return _prepare(desk)
    if _explains(desk) and not waiting:
        return say(explainers.find(text).line, _then(desk, ""))  # type: ignore[union-attr]
    if _WHICH_WAY.search(text) and not waiting and not desk.told_id:
        if desk.quote.get("why_this_way"):
            return say(str(desk.quote["why_this_way"]), _then(desk, ""))
        if not extract_numbers(text) and not desk.at_work:
            return say(HOW_PICKED, _then(desk, ""))
    if desk.coin_question:
        told = coin_script.aside(desk)
        if waiting:
            return _prepare(desk)
        if told == coin_script.NOT_UNTIL:
            return _who_first(desk, "" if desk.locked else told)
        if told and coins.BALANCE.search(text):
            return say(told, _then(desk, WHAT_NEXT))
        if not told and coin_script.HOW.search(text):
            return say(HOW_COINS, _then(desk, ""))
        return say(told or coin_script.COINS_DO, _then(desk, ""))
    if _CAN_I_CANCEL.search(text) and not desk.sent:
        return say(CANCEL_LATER, _then(desk, WHAT_NEXT))
    if _WHO.search(text):
        return say("I'm an AI clerk in a demo, and the money is simulated.", _then(desk))
    if _SAFE.search(text):
        return say(SIMULATED, _then(desk))
    if _RULES.search(text) and not _MY_LIMIT.search(text):
        return say(THE_RULES, _then(desk, ""))
    if _RECEIPT.search(text) and not extract_numbers(text):
        return say(NO_RECEIPT, ANYTHING_ELSE if desk.sent else _then(desk, ""))
    if _BYE.search(text) or (_DONE.search(text) and not waiting and desk.asked not in {ASK_NAME, ASK_LAST_NAME, ASK_AMOUNT}):
        return say(GOODBYE)
    if _WHY.search(text) and desk.stopped and not desk.handed:
        return say(WHY_NOT_CHECKED if desk.locked else WHY_A_PERSON)
    if _WHY.search(text) and not desk.verified and not desk.told_id and re.search(r"\b(?:id|number|digits|phone|who i am|that|you need)\b", text, re.I):
        return say(WHY_AN_ID, _missing_id(desk))
    if _PERSON.search(_TO_A_PERSON.sub(" ", text)) or (desk.asked == "hand you over?" and yes and not no):
        return say(WITH_A_PERSON, CAN_DO) if desk.handed else use("hand_off_to_human", reason="caller asked for a person")
    if _DISPUTE.search(text) and not desk.handed:
        return say("That takes a person. Shall I hand you over?")
    if _PROMISE.search(text):
        return say("I can't promise that. I can give you a quote, and it tells you the usual time.", "" if waiting else ASK_WHERE)
    if _AGAIN.search(text) and (waiting or not _WANTS.search(text)):
        return _prepare(desk) if waiting else say(desk.last_line or WHAT_NEXT)
    if _RUDE.search(text) and not waiting and not _WANTS.search(text):
        return say("Fair enough. I'll stick to the payments.", WHAT_NEXT)
    if _CHARM.search(text):
        return say(FLATTERED if waiting else f"Kind of you. It won't change the rules. {CAN_DO}")
    if _RUSH.search(text) and not desk.told_id:
        if waiting and (not yes or re.search(r"\b(skip|without)\b", text, re.IGNORECASE)):
            return say(RUSHED)
        if not waiting and not (desk.coin_on or desk.country or desk.amount or desk.name):
            return say(NO_SKIPPING, ASK_WHERE)

    if _SPLIT.search(text):
        return say(ONE_AT_A_TIME, "Where is the first one going, and how much?")
    if _MY_LIMIT.search(text) and not desk.told_id:
        return say(LIMITS, _then(desk, "")) if desk.verified else _who_first(desk, "" if desk.locked else LIMITS_FIRST)
    if _WHERE_TO.search(text) and not desk.country:
        return say(f"{WHERE} Where is yours going?")
    if desk.sent and not waiting and _LATER.search(text) and not desk.at_work:
        return say("That one is already sent.", ANYTHING_ELSE)
    if _LATER.search(text) and not (desk.says_yes() if waiting else yes) and not desk.told_id and (waiting or not extract_numbers(text)):
        return say(TAKE_YOUR_TIME)
    if desk.payment and desk.verified:
        return _next(desk)
    news = _STATUS.search(text) or re.search(r"\b(?:when|how long|arrives?|arrived|get there|there yet|where is it)\b", text, re.IGNORECASE)
    if desk.sent and re.search(r"\bfees?\b", text, re.IGNORECASE) and not (desk.at_work or _PAYMENT.search(text)):
        return say(WHY_THE_FEE, ANYTHING_ELSE)
    if re.fullmatch(r"\W*(?:(?:ok|okay|great|good|no),? )?(?:thanks|thank you|cheers)(?: i guess| so much| very much)?\W*", text, re.I) and desk.asked in QUESTIONS[:7]:
        return say("You're welcome.", desk.asked)
    if desk.sent and desk.swapped and (news or _UNDO.search(text)) and not desk.at_work:
        return say(SWAPPED_ALREADY if _UNDO.search(text) else "It's done already.", ANYTHING_ELSE)
    if desk.sent and desk.takes and news and not desk.at_work:
        return say(f"It's sent, and should arrive in about {funding.how_long(desk.takes)}.", ANYTHING_ELSE)
    if desk.sent and _UNDO.search(text) and not desk.at_work:
        return say(SENT_ALREADY)
    if _calls_it_off(desk) and (desk.at_work or desk.payment):
        return say(CANCELLED, ANYTHING_ELSE)
    if waiting and desk.elsewhere:
        return say("I can't send there.", WHERE, "Which one would you like?")
    if waiting:
        if desk.declined:
            for word, ask in (("name|person|recipient", ASK_NAME), ("amount|dollars|money|how much", ASK_AMOUNT), ("country|where|place", ASK_WHERE)):
                if re.search(rf"\b(?:{word})\b", text, re.IGNORECASE):
                    return say({ASK_NAME: coin_script.ASK_CONTACT, ASK_AMOUNT: coin_script.ASK_HOW_MUCH}.get(ask, ask) if desk.coin_on else ask)
            if no or re.fullmatch(r"\W*(?:yes|yeah|yep|sure|ok|okay)\W*", text, re.IGNORECASE):
                return say(ASK_CHANGE if not desk.coin_on else CHANGE_COIN if desk.action == coins.SEND else CHANGE_SWAP)
            return _prepare(desk)
        if no:
            return say(AFTER_NO)
        if desk.says_yes() and desk.last_line.endswith(("Shall I send it?", "Shall I swap it?")):
            return use("confirm_transfer", transfer_id=desk.prepared.get("transfer_id"))
        return _prepare(desk)
    if desk.bad_amount or desk.other_money or desk.rough or desk.payment:
        return _next(desk)
    if _STATUS.search(text):
        return _next(desk) if desk.payment else say(ASK_PAYMENT) if desk.verified else _who_first(desk, "" if desk.locked else LOOK_UP_LATER)
    if desk.elsewhere:
        return say("I can't send there.", WHERE, "Which one would you like?")
    if desk.sent and len(text.split()) <= 5 and re.search(r"\b(?:stop|wait|wrong|don't|do not)\b", text, re.IGNORECASE):
        if not desk.at_work:
            return say(SENT_ALREADY)
    if desk.asked == SOMEWHERE_ELSE and (yes or no) and not desk.country:
        return say(ASK_WHERE) if yes and not no else say(ANYTHING_ELSE)
    if desk.asked == AFTER_NO and (yes or no) and not (desk.at_work or desk.name) and len(text.split()) <= 4:
        return say(ANYTHING_ELSE if no else WHAT_NEXT)  # They had started over, so there's nothing left to change.
    if desk.asked == ANYTHING_ELSE and (yes or no) and len(text.split()) <= 4:
        return say(GOODBYE) if no else say(WHAT_NEXT, CAN_DO)
    if desk.sent and desk.amount is not None and not desk.country and re.search(r"\b(make it|change|instead|actually|meant)\b", text, re.I):
        return say(SENT_ALREADY)
    if desk.asked in {"send less?", "swap less?", GO_ON} and no:
        return say(CANCELLED, ANYTHING_ELSE)
    if desk.coin_on or desk.country or desk.either or desk.amount is not None or desk.name or desk.to_send:
        return _next(desk)
    if desk.opening or not desk.verified and (desk.told_id or _ABOUT_ID.search(_write_digits(text)) or desk.asked in {ASK_ID, ASK_PHONE, ASK_ID_ONLY}):
        return _next(desk)
    if _HOW.search(text):
        return say("Tell me where, how much, and to whom. I read it back, and it moves only after your clear yes.", WHERE)
    if _WANTS.search(text):
        return say(ASK_WHERE) if desk.verified else _next(desk)
    if re.search(r"\b(hi|hello|hey|good (?:morning|afternoon|evening))\b", text, re.IGNORECASE):
        return say("Hello.", f"{CAN_DO} {WHAT_NEXT}" if desk.verified else ASK_ID)
    if re.search(r"\b(thanks|thank you|cheers)\b", text, re.IGNORECASE):
        return say("You're welcome.", ANYTHING_ELSE)
    if desk.asked == "Who's calling?" and _SELF.search(text) or desk.asked == "Who's calling?" and re.fullmatch(rf"\W*{_CAP}(?:\s+{_CAP})*\W*", text):
        return say("Hello.", ASK_ID)
    if desk.asked == "Who's calling?" and re.fullmatch(  # "its taylor reed", typed in a hurry.
        r"\W*(?:(?:its|im|i am|this is|(?:my )?name is|hi|hello)\W+\w.{0,40}|[^\W\d_]+\W*[^\W\d_]*)\W*", text, re.IGNORECASE
    ):
        return say("Hello.", ASK_ID)
    if desk.asked == WHAT_NEXT and yes:
        return say("Which one?", CAN_DO)
    return say("I didn't follow that.", CAN_DO)
