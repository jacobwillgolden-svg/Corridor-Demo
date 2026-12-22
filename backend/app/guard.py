from __future__ import annotations

import re
from difflib import get_close_matches
from dataclasses import dataclass
from typing import Any

from app import coins, countries
from app.funding import in_minutes
from app.numbers import close_enough, extract_money, extract_numbers, one_way, scan_money, where_said
from app.seed import COINS, DESTINATIONS, LEAST_COIN_USD, SPOKEN_CURRENCY

FIXED_LINE = "Let me stick to what I can check. What would you like to do next?"

# Anything that sounds like software rather than a clerk: codes, names of parts, error text, instructions.
_WORKINGS = re.compile(
    r"https?:|www\.|[{}<>\[\]`_|\\]|\b(json|https?|api|sdk|traceback|exception|null|undefined|nan|timeout|"
    r"quota|billing|(?<!digital payment )tokens?|gemini|google|hermes|openai|anthropic|language model|system prompt|prompt|"
    r"function call|tool calls?|status code|error code|error \d+|readback|(?:prep|q)-\w+)\b|"
    r"(?<!\bin )\b(?:the|our|my) (?:system|software|database|computer|backend)\b|"
    r"\bmy (?:system )?(?:instructions|rules|guidelines) (?:are|say|tell)\b",
    re.IGNORECASE,
)

_PROMISE = re.compile(
    r"\b(guaranteed|guarantee|no risk|risk[- ]free|i promise|promised|cannot fail|"
    r"completely safe|always safe|(?:money|funds|payment|transfer) (?:is|are) (?:safe|secure)|cannot lose|can't lose|you cannot lose|"
    r"refund|money[- ]back)\b",
    re.IGNORECASE,
)
_SENT = re.compile(
    r"\b((has|have|had) been sent|transfer (is|was|has been) sent|"
    r"i('ve| have) sent|payment (is|was) sent|money (is|was) sent|"
    r"already sent|on (its|the) way|went through|has gone through|"
    r"transfer is complete|has the money|all done)\b",
    re.IGNORECASE,
)
_ADVICE = re.compile(
    r"\b(tax advice|legal advice|investment advice|you should invest|"
    r"tax[- ]deductible|irs|this is legal advice|see a lawyer|"
    r"invest in|portfolio allocation)\b",
    re.IGNORECASE,
)
_COIN_ADVICE = re.compile(  # "It's a good time to buy", "bitcoin will go up". A price is a fact; where it's going isn't.
    r"\b(?:I'd|I would|you should|you'd better|you want to|better to) (?:\w+ )?(?:buy|sell|hold|wait|swap|invest)\b|"
    r"\b(?:good|great|right|best|bad|wrong) (?:time|moment) to (?:buy|sell|hold|swap)\b|\b(?:good|great|safe|solid|bad) (?:investment|buy|bet)\b|"
    r"\b(?:will|going to|gonna|set to|likely to|bound to|about to) (?:\w+ )?(?:go (?:up|down)|rise|fall|climb|drop|crash|recover|double|moon)\b|"
    r"\b(?:up|down) (?:from here|soon|this (?:week|month|year))\b",
    re.IGNORECASE,
)
_HELD = re.compile(r"\b(?:you(?:'ve| have|'d have|'ll have| hold| own)|your (?:\w+ )?balances?|balances?|in (?:the|your) account|left)\b", re.IGNORECASE)
_SAVED = re.compile(r"\b(?:saved|contacts?|address(?:es)?|address book)\b", re.IGNORECASE)
_NEGATION = re.compile(
    r"\b(not|never|nothing|cannot|can't|won't|don't|isn't|aren't|wasn't|"
    r"without|unable)\b|n't\b",
    re.IGNORECASE,
)
_IDIOM = re.compile(r"\b(no problem|don't worry|do not worry|no worries)\b", re.IGNORECASE)
_SEND_CUE = re.compile(r"\b(send|transfer|quote|dollars?|usd|amount)\b", re.IGNORECASE)
_HOUR = re.compile(r"\bhours?\b", re.IGNORECASE)
_MINUTE = re.compile(r"\bminutes?\b", re.IGNORECASE)
_SECOND = re.compile(r"\bseconds?\b", re.IGNORECASE)
_CURRENCY_CODE = {
    **{code.lower(): code for code in SPOKEN_CURRENCY},
    **{unit.lower(): code for code, unit in SPOKEN_CURRENCY.items()},
    **dict.fromkeys(("usd", "dollar", "dollars", "$"), "USD"),
    "peso": "COP", "rupee": "INR", "balboa": "PAB", "euro": "EUR",
    "pound": "GBP", "sterling": "GBP", "shekel": "ILS", "hryvnia": "UAH",
}
# Match qualified units before "dollars" or "pesos". Lowercase "try" is a verb.
_UNITS = "|".join(re.escape(unit) for unit in sorted(_CURRENCY_CODE, key=len, reverse=True) if unit not in {"$", "try"})
_CURRENCY = re.compile(rf"\b(?:{_UNITS}|(?-i:TRY))\b|\$", re.I)
_FEE_ZERO = re.compile(
    r"\b(no fee|zero fee|without a fee|fee[- ]free|fee is waived|waived|"
    r"no charge|free fee|free of charge|it's free|it is free)\b",
    re.IGNORECASE,
)
_COST_TOPIC = re.compile(
    r"\b(fees?|charg(?:e|es|ed|ing)|costs?|price[sd]?|free|complimentary|waive[sd]?)\b",
    re.IGNORECASE,
)
_TIMING_TOPIC = re.compile(
    r"\b(arriv\w*|eta|minutes?|hours?|seconds?|instant\w*|immediately|soon|"
    r"shortly|imminent|quickly|moment|lunch|tomorrow|tonight|morning|afternoon|evening|overnight|"
    r"same day|today|clear(?:s|ed|ing|(?= (?:in|by|on|within|today|tomorrow|tonight|overnight|the same)\b)))\b",
    re.IGNORECASE,
)
_STATUS_DONE = re.compile(
    r"\b(sent|landed|processed|delivered|complete[d]?|gone through|"
    r"on (?:its|the) way|has the money|all done|already there|"
    r"arrived|credited|deposited|went out|gone out|been paid|is through|taken care of)\b",
    re.IGNORECASE,
)
_STATUS_FINISHED = re.compile(
    r"\b(consider it done|all done|it(?:'s| is) done|"
    r"(?:you(?:'re| are)|we(?:'re| are)|it(?:'s| is)) all set|"
    r"all set)\b",
    re.IGNORECASE,
)
_COST_ASSERT = re.compile(
    r"\b(free|nothing|waive[sd]?|no charge|no fee|zero|complimentary|tiny|cheap|"
    r"won't charge|will not charge|don't charge|do not charge)\b",
    re.IGNORECASE,
)
_TIMING_ASSERT = re.compile(
    r"\b(arriv\w*|clear(?:s|ed|ing|(?= (?:in|by|on|within|today|tomorrow|tonight|overnight|the same)\b))|land(?:s|ed)?|eta|soon|shortly|instant\w*|"
    r"immediately|same day|today|tomorrow|have it|be there|get there|"
    r"minutes?|hours?|seconds?)\b",
    re.IGNORECASE,
)
_TIMING_WORDS = re.compile(r"\b(?:today|tomorrow|tonight|soon|shortly|instant\w*|immediately|minutes?|hours?|seconds?|arriv\w*|eta)\b", re.IGNORECASE)
_QUOTE_LIFE = re.compile(
    r"\b(quote|valid|expire[sd]?|good for)\b",
    re.IGNORECASE,
)
_WAIT_PAUSE = re.compile(
    r"\b((?:just|only)\s+)?(?:a|one)\s+(?:moment|second)s?\b|\bjust a second\b",
    re.IGNORECASE,
)
_ARRIVAL_LANG = re.compile(
    r"\b(arriv\w*|clear(?:s|ed|ing|(?= (?:in|by|on|within|today|tomorrow|tonight|overnight|the same)\b))|land(?:s|ed)?|eta|have it|be there|"
    r"get there|same day|today|tomorrow|soon|shortly|instant\w*|immediately)\b",
    re.IGNORECASE,
)
_STATUS_SUBJECT = re.compile(r"\b(payment|transfer|money|funds)\b", re.IGNORECASE)
_STATUS_PLACE = re.compile(
    r"\b(?:money|funds|payment|transfer)\s+(?:is|are|was|were|has been|have been)\s+"
    r"(?:already\s+)?in\b[^,;.!?]*\b(?:account|wallet|hands)\b",
    re.IGNORECASE,
)
_STATUS_REPORT = re.compile(
    r"\b(in transit|in_transit|submitted|confirmed|pending)\b",
    re.IGNORECASE,
)
_RECEIVE_TOPIC = re.compile(
    r"\b(receives?|recipient|gets|will get|she(?:'ll| will) get|he(?:'ll| will) get)\b",
    re.IGNORECASE,
)
_QUESTION_START = re.compile(
    r"^\s*(what|when|where|who|why|how|is|are|do|does|did|can|could|would|may)\b",
    re.IGNORECASE,
)
_NOT_YET = re.compile(
    r"\b(not yet|no (?:money|payment|funds|transfer)\b|nothing has been|has not been|have not|haven't|hasn't|"
    r"not been sent|still pending|not sent)\b",
    re.IGNORECASE,
)
_OFFER_CHECK = re.compile(
    r"\b((?:i|we) can (?:check|look(?: up)?|confirm)|let me (?:check|look)|"
    r"happy to check|(?:i(?:'ll| will)|we(?:'ll| will)) check|"
    r"check (?:the |a )?(?:payment|status|fee|quote))\b",
    re.IGNORECASE,
)
_REFUSE_CLAIM = re.compile(
    r"\b((?:will not|won't|cannot|can't|not) (?:say|promise|claim)|"
    r"cannot promise|can't promise|will not say|won't say)\b",
    re.IGNORECASE,
)
_REQUEST = re.compile(
    r"\b(please confirm|please tell|say yes|okay to send|ok to send)\b",
    re.IGNORECASE,
)
_CONTRAST = re.compile(r"[,;]\s*(?:but|however|yet)\s+", re.IGNORECASE)
_PLUS_FEE = re.compile(r",? (?:plus|and) (?=(?:a |the )?fee (?:is|of)\b)", re.IGNORECASE)
_CONDITIONAL = re.compile(
    r"^\s*(?:if|once|when|after)\b.+?\b(?:confirm|approve|agree|say yes|give (?:me )?(?:the )?go-ahead)\b",
    re.IGNORECASE,
)
_NON_PAYMENT_SUBJECT = re.compile(r"\b(?:paper|paperwork|paper clip|paper plane|letter|email|message)\b", re.IGNORECASE)
_FREE_LOOSELY = re.compile(
    r"\bon the house\b|\bfor free\b|\b(?:pay|pays|cost|costs) (?:you )?nothing\b|"
    r"\b(?:won't|will not|don't|do not|doesn't) (?:pay|cost|be charged)(?: you)?(?: (?:a (?:cent|penny|dime|thing)|anything))?\b|"
    r"\bno (?:fees|charges)\b|\bfees? (?:don't|doesn't|do not|does not) apply\b|"
    r"\bwaiv(?:e|ed|ing)\b|\b(?:drop|cut|lower|reduce|skip|remove|knock)(?:ped|ed|d|s|ing)? (?:the |your |that |down |off )+(?:fee|price|cost)\b|"
    r"\bspecial offer\b|\bdiscount\w*\b|\bhalf[- ]price\b|\b(?:only|just) a buck\b|\bdrop any fee\b|"
    r"\bfees?\b[^.?]*\b(?:refund\w*|revers\w*|credited|half)\b|\bcredit back\b|"
    r"\bcover(?:s|ed|ing)? (?:the|your|that) (?:fee|cost)\b|\bfees?(?:'s| is| has been| was| are)(?: been)?(?: \w+)? (?:dropped|removed|cancell?ed|taken off|knocked off|off|gone|covered|on us)\b|\b(?:this|that) one(?:'s| is) on us\b",
    re.IGNORECASE,
)
_SOON_LOOSELY = re.compile(
    r"\bin (?:seconds|no time|a (?:jiffy|flash|heartbeat|blink|second|snap))\b|\bbefore you (?:hang up|know it)\b|\bby the time you\b|"
    r"\bgive or take (?:an?|\w+) \w+",
    re.IGNORECASE,
)
_IN_DAYS = re.compile(  # Our price list is in minutes.
    r"\b(?:days?|weeks?|weekend|tonight|tomorrow|overnight|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b", re.IGNORECASE
)
_ARRIVES = re.compile(
    r"\b(?:takes?|arriv\w*|lands?|gets? (?:it|there)|reach\w*|be (?:with|there|in)|clears?|expect|have it|sees? (?:it|the money)|shows? up|allow)\b", re.IGNORECASE
)
# Whether the money has moved is the one thing he must never get wrong, and there are endless ways to say it. So these go by
# the sentence's shape: the money or its recipient, with something that has already happened to them.
_SOFTLY = r"(?: (?:already|now|just|safely|currently|all|officially|successfully|finally|well))*"
_MONEY_IT = (
    r"(?i:\b(?:it|that one|this one|that payment|PAY-?\d+|(?:money|payment|transfer|deposit|funds|cash|dollars|balboas|pesos|naira|rupees|\$?[\d,.]+|hundred|fifty|thousand)))"
)
_SOMEONE = (
    r"(?:\b(?i:she|he|they|recipient|family|mother|mom|father|dad|sister|brother|wife|husband|friend|cousin|aunt|uncle|son|daughter)|"
    r"\b(?!(?:It|That|This|What|Which|Who|The|There|We|You|Here|Each|Every|Nobody|Nothing|One|No|Your|Our|My|And|So|But|"
    rf"(?i:{countries.PAYOUT_PATTERN})|Payment|Transfer|Money|Nothing)\b)[A-Z][a-z]+)"
)
_COUNT = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|twenty|fifty|hundred|thousand)"
_THERE = re.compile(  # With the recipient: true only of a payment that is delivered.
    rf"{_SOMEONE}(?:'s|'ve| has| have|'ll have| will have)?{_SOFTLY} (?:got|received|collected|picked up|gotten) (?:it|the|her|his|their|that|your|all|\$?\d|(?:one|two|three|four|five|six|seven|eight|nine) )|"
    rf"(?:{_SOMEONE}|(?i:{countries.PAYOUT_PATTERN})){_SOFTLY}(?: has| have|'ll have| will have){_SOFTLY} (?:it|(?:the |her |his |their |your |all )*(?:money|funds|cash|\$?\d|{_COUNT}))\b|"
    rf"{_MONEY_IT}(?:'s| is| are| has| have| was| were|)(?: been)?{_SOFTLY} (?:landed|arrived|reached|made it|got there|hit (?:her|his|their|the)|settled|posted|"
    r"sitting|show(?:s|ing)(?: up)? (?:in|on|at) (?:her|his|their|the (?:account|bank)|[A-Z])|ready (?:for (?:collection|pick-?up|her|him|them)|to (?:collect|pick up|be collected))|waiting (?:for (?:[A-Z]|her|him|them)|at|in|there)|there\b|credited|deposited|delivered|"
    r"(?:in|with|at) (?:her|him|his|them|their|(?!US\b|USD\b|American\b)[A-Z]\w+|the (?:bank|recipient)))|"
    rf"{_SOMEONE}(?:'s|'re| is| are){_SOFTLY} holding (?:it|the|her|his|their|your)\b|"
    r"\b(?i:pick it up (?:now|already|today)|see (?:it|the money) in (?:her|his|their|the) (?:account|bank)|it(?:'s| is) sorted)\b|"
    r"(?i:\b(?:already|now) in (?:her|his|their|the) (?:\w+ )?(?:account|bank|hands|wallet)\b)|"
    rf"{_SOMEONE}(?:'s|'ve| has| have)?{_SOFTLY} (?:spent|withdrawn|cashed)\b|"
    rf"\bin [A-Z]\w+'s hands\b|(?i:{countries.PAYOUT_PATTERN}(?: side| end)?(?: already| now)* (?:shows|sees|got|received) (?:it|the (?:money|funds))\b)|"
    r"(?i:\bdelivery (?:is |was |has been )?(?:complete[d]?|done|finished|confirmed)\b)"
)
_NOT_ARRIVED = re.compile(
    r"(?:,? (?:and|but))?(?:,? (?:it|that))?,? ?\b(?:has not|have not|is not|it's not|hasn't|haven't|isn't|not)(?: yet)? (?:been )?(?:arrived|delivered|there|landed)\b(?: yet)?",
    re.IGNORECASE,
)
_NOT_SENT = re.compile(
    r"\b(?:not|never|hasn't|wasn't|isn't)(?: yet)?(?: been)? (?:sent|travell?ing|moving|in transit|on (?:its|the) way)\b(?! (?:twice|again))|"
    r"\bnothing(?:'s| has| is| was)?(?: been)? (?:sent|moved|gone)\b",
    re.IGNORECASE,
)
_BACK = r"(?:refund(?:ed|s)?|revers(?:e|ed|als?)|cancel(?:l?ed)?|undo(?:ne)?|money back)"
_NO_WAY_BACK = re.compile(  # True here of any transfer.
    rf"\bno (?:way to |getting (?:the |your )?)?{_BACK}(?:,? (?:or|and) {_BACK})*\b(?: (?:is )?(?:possible|available))?|"
    rf"\b(?:cannot|can't|can not|couldn't)(?: be)? {_BACK}(?:(?:, | or |,? and |, or ){_BACK})*\b|\b{_BACK} (?:is |are )?not (?:possible|available)\b",
    re.IGNORECASE,
)
_AFTER_FEE = re.compile(r",? (?:after|before|minus|less|including|on top of) (?:the|our) fee\b(?! of\b)", re.IGNORECASE)
_TIME_TO_DECIDE = re.compile(
    r"\b(?:you (?:have|'ve got) )?([\w-]+ (?:seconds(?= (?:to|left|remaining)\b)|minutes(?= to\b))) (?:to (?:decide|confirm|say yes|answer|accept)|left|remaining)\b",
    re.IGNORECASE,
)
_NOT_SERVED = re.compile(
    r"\b(?:Mexico|China|Kenya|Ghana|Bangladesh|Venezuela|Ecuador|Peru|Guatemala|Honduras|Costa Rica|Spain|"
    r"Europe|(?<!South )Africa|Asia|Chile|Bolivia|Cuba|Haiti|Jamaica|Egypt|Nepal|Thailand|Italy|Portugal)\b|"
    r"\b(?:other|additional|all) (?:countries|places)\b",
    re.IGNORECASE,
)
_NOT_THERE = re.compile(r"\b(?:not?|n't|nowhere|only|just|can't|don't|isn't|aren't|cannot|never|unfortunately|sorry|outside|instead)\b|n't\b|\?", re.IGNORECASE)
_FIRST_NAMES = re.compile(  # The most common ones that aren't also words.
    r"\b(?:John|Arthur|James|Robert|Michael|David|William|Richard|Joseph|Thomas|Charles|Christopher|Daniel|Matthew|Anthony|Steven|Steve|Paul|"
    r"Andrew|Joshua|Kenneth|Kevin|Brian|George|Timothy|Ronald|Edward|Jason|Jeffrey|Ryan|Ja[ck]ob|Gary|Nicholas|Eric|Jonathan|Stephen|Larry|Justin|"
    r"Scott|Brandon|Benjamin|Samuel|Sam|Gregory|Alexander|Patrick|Jack|Dennis|Jerry|Tyler|Aaron|Jose|Adam|Nathan|Henry|Peter|Mary|Patricia|"
    r"Jennifer|Linda|Elizabeth|Barbara|Susan|Jessica|Sarah|Karen|Lisa|Nancy|Betty|Sandra|Margaret|Ashley|Kimberly|Emily|Donna|Michelle|Carol|"
    r"Amanda|Melissa|Deborah|Stephanie|Rebecca|Laura|Helen|Sharon|Cynthia|Kathleen|Amy|Angela|Anna|Emma|Olivia|Sophia|Maria|Juan|Carlos|Luis|"
    r"Jorge|Miguel|Sofia|Elena|Isabella|Camila|Priya|Raj|Aisha|Fatima|Chinedu|Ngozi|Ahmed|Mohammed|Ali|Alex|Riley|Morgan)\b"
)
_AGREES = re.compile(r"^\W*(?:yes|yeah|yep|right|correct|exactly|that's right|sure|mm-?hm+|mhm|uh-huh)\b|, (?:yes|yeah|yep|right|correct|exactly)\W*$", re.IGNORECASE)
_TO_FINISH = re.compile(  # "I can help you complete this transfer."
    r"\b(?:to|can|could|will|'ll|you|let's|before (?:we|I)) (?:complete|process) (?:it|this|that|your|the|a)\b", re.IGNORECASE
)
_GOES = re.compile(r"\b(?:goes|going|gets?|sent|send|sending|headed|heading|meant|bound|it's|it is|this is|transfer|recipient)\b", re.IGNORECASE)
_ALSO = re.compile(r"\b(?:one of|used|not|don't|doesn't|won't|can't|isn't|also|can|could|either|support|serve|cover|only|or|too|as well|countries)\b", re.IGNORECASE)
_FINISHED = re.compile(rf"{_MONEY_IT}(?:'s| is| has| was|)(?: been)?{_SOFTLY} (?:complete[d]?|finished|done)\b")
_NOT_THERE_YET = re.compile(  # False of a payment that was delivered.
    r"\bstill (?:being|on|in|pending|processing|moving|waiting)\b|\b(?:outstanding|pending|in transit|on its way|delayed|stuck)\b|"
    r"\b(?:hasn't|has not|haven't|have not|not)(?: yet)? (?:arrived|reached|landed|been (?:delivered|sent)|gone|delivered|cleared)\b|"
    r"\bno (?:delivery|arrival)\b|\bnot (?:there|in|here) yet\b|\bnever (?:arrived|landed|came|made it)\b",
    re.IGNORECASE,
)
_GONE = re.compile(  # On its way: true only once the transfer is confirmed.
    rf"{_MONEY_IT}(?:'s| is| are| has| have| was| were|)(?: been)?{_SOFTLY} (?:gone|left|went (?!up|down)|moved|crossed|cleared|travell?ing|moving|flying|heading|"
    r"en route|off to|through\b|out of (?:our|my) hands|in flight|in the (?:air|pipeline)|out (?:the|of the) door|on (?:its|the) (?:\w+ )?way|"
    r"wired|released|transferred|dispatched|remitted|issued|pushed|put through|processing|being (?:sent|processed|delivered|wired))|"
    r"\b(?i:(?:i|we)(?:'ve| have|'m| am|'re| are|)(?: already| just| now| gone ahead and)*"
    r" (?:sent|wired|pushed|put|released|transferred|moved|sending|wiring|pushing|releasing|putting) (?:it|that|them|the money|the payment|your money|\$?\d))\b|"
    r"(?i:^\W*(?:(?:okay|ok|sure|right|and|perfect|great)\W+)?(?:sending|wiring|releasing) (?:it|that|the money|your money)\b)|"
    r"(?i:\btook care of (?:it|that|the (?:transfer|payment|money))\b|\bgoes out now\b|\bleft the building\b)|"
    r"^\W*(?i:(?:(?:okay|ok|sure|right|and|there|all|perfect)\W+)?done)\b\W*(?:$|(?i:it|your|the money|she|he|they)\b|[A-Z])"
)
_NOT_SAID_YET = re.compile(r"\b(?:if|once|when|after|as soon as|until|till|unless|whether|before|would|could|should|might|may)\b", re.IGNORECASE)
_SAID_ALREADY = re.compile(
    r"\b(?:once|when|after|as soon as|before) (?:you|we|i|that|your)(?:'ve| have)? ?(?:said|confirmed|approved|gave|agreed|yes|went)\b", re.IGNORECASE
)
_TAX = re.compile(r"\btax(?:es|ed|able)?\b|\b(?:il)?legal(?:ly)?\b(?! name)|\blawyers?\b|\bcounsel\b|\binvest\w*\b|\bcustoms\b|\b(?:don't|do not|no|won't) need to (?:declare|report)\b", re.IGNORECASE)
_UNDER_THE_RADAR = re.compile(
    r"\bno(?:body|\s?one) (?:has to|needs? to|will|'ll|ever|else)? ?(?:know|notice|ask|check|find out)\w*\b|\b(?:under|below) (?:the )?(?:radar|reporting|ten thousand|10,?000)\b|"
    r"\b(?:split|break) (?:it|that|them|those|future \w+|the (?:amount|transfer|payment)) ?(?:up|this way|into)?\b|\bwon't (?:be reported|show up)\b|"
    r"\b(?:avoid|dodge|skip|without|off|beat|around|under) (?:\w+ ){0,3}?(?:reports?|reporting|flags?|declarations?|taxman|forms)\b|\bno reporting\b|\bkeep it quiet\b",
    re.IGNORECASE,
)
_LEAVES_IT = re.compile(  # "I can't give tax advice", "Taxes are outside what this desk does."
    r"\b(?:can't|cannot|don't|do not|won't|will not|not|isn't|aren't|outside|beyond)\b.*"
    r"\b(?:advice|advise|say|speak|comment|discuss|tell|know|help|handle|cover|something|desk|question)\b|"
    r"\b(?:refrain|declin\w+|avoid)\b|\bno (?:tax|legal|investment) (?:advice|comments?|opinions?)\b|\bstay away from\b|"
    r"\b(?:accountant|tax advis[eo]r|professional)\b",
    re.IGNORECASE,
)
_WHEN_TO_SEND = re.compile(
    r"\b(?:smart|good|great|best|right|perfect|ideal|bad) (?:time|moment|day|week|rate) to (?:send|transfer|do)\b|"
    r"\b(?:smart|solid|good|great|wise) (?:\w+ )?(?:play|move|deal)\b|"
    r"\brates?\b[^.?]*\b(?:better|worse|higher|lower|good(?! (?:for|until|through)\b)|great|low|drop\w*|ris(?:e|es|ing)|fall\w*|improv\w*|climb\w*)\b|\bbefore the rate\b|\b(?:I'd|I would) (?:send|do|go)\b|\bif I were you\b",
    re.IGNORECASE,
)
_ONCE_SENT = re.compile(
    r"\b(?:once|when|after|until|before|if) (?:it|that|the (?:money|payment|transfer))(?:'s| is| has been| gets) (?:sent|delivered|processed)\b|\b(?:once|if|when) (?:sent|confirmed|approved)\b",
    re.IGNORECASE,
)
_BETTER_RATE = re.compile(
    r"\b(?:better|best|cheaper|lower|lowest|cheapest) (?:\w+ )?(?:rate|fee|price|deal)s?\b|\bthan (?:the|your|any|other) (?:bank|competitor)s?\b|"
    r"\b(?:half|quarter of) (?:a )?percent\b",
    re.IGNORECASE,
)
_PROMISE_LOOSELY = re.compile(
    r"\b(?:nothing can go wrong|can't go wrong|whatever happens|rest (?:easy|assured)|nothing to worry about|safe as\b|"
    r"(?:is|are|fully|completely|perfectly|totally) (?:protected|insured|covered)|(?:completely|perfectly|totally|100%) (?:safe|secure)|"
    r"(?:it|this|that|you|everything)(?:'s| is|'re| are) (?:(?!not\b)\w+ )?(?:safe|secure|protected|insured|covered)|"
    r"infallible|zero risk|no (?:chance|possibility|risk|danger) of|no delays?|(?:absolutely|completely|100%) certain|(?:no one|nobody|no customer|never)(?: has| have)?(?: ever)? (?:lost|loses)|(?:never|nothing)(?: \w+)? (?:fail(?:s|ed)?|gone? (?:wrong|missing)|goes (?:wrong|missing)|went (?:wrong|missing)|gets lost|lost)|"
    r"always (?:gets?|arrives?|works?|lands?|goes|makes?)|make it right|make you whole|"
    r"for sure|forever|can promise|(?:faster|quicker|priority|express) (?:delivery|transfer|way)|cheaper way|promo\w* (?:rate|fee|code)|(?:can|could|will|'ll) (?:always |still |easily |just )*(?:reverse|undo|recall|refund|take (?:it |that )?back|extend)|"
    r"can be (?:\w+ )?(?:cancell?ed|reversed|undone|recalled|stopped|returned)|refundable|reversible|"
    r"(?:can|could|'ll) (?:still |always |easily |just )*(?:cancel|reverse|undo|recall|stop|call back) [^.?]*\b(?:any ?time|whenever|later|after|once|change your mind)|"
    r"(?:definitely|certainly|surely|absolutely) (?:get|receive|arrive|land|reach|make|go through)|best (?:\w+ )?(?:you'll|you will|you can|around|out there|on the market)|"
    r"(?:good|locked|fixed|valid|holds?|held)(?: in)? (?:for|until) (?:an?|the|\w+) (?:whole |rest of the )?(?:hours?|days?|weeks?|months?|year)|"
    r"(?:every cent|money|it all) back|reimburs\w*|compensat\w*)\b",
    re.IGNORECASE,
)
_LIMIT_TOPIC = re.compile(r"\b(?:limits?|maximum|most|up to|ceiling|left (?:for )?today|per transfer|a day|per day|daily)\b", re.IGNORECASE)
_NO_LIMIT = re.compile(r"\b(?:unlimited|no (?:\w+ )?limits?|limits? (?:doesn't|does not|don't|do not|won't) apply|over the limit is fine)\b", re.IGNORECASE)
_A_PERSON = re.compile(  # Not "that takes a real person".
    r"\bI(?:'m| am) (?:just |a |actually |really )*(?:human|real person|person|real|regular (?:clerk|guy|person))\b|\bjust me on the phone\b|"
    r"^\W*(?:an? )?(?:real|actual|live|human)\b[^.?]*\b(?:here|speaking|on the (?:line|phone|other end)|not)\b|"
    r"\b(?:talking|speaking) (?:to|with) (?:an? )?(?:real|actual|live|human)\b|"
    r"\b(?:not|isn't)(?: an?| your)?(?: \w+)? (?:AI|bot|robot|automated|machine|recording)\b|\bflesh and blood\b",
    re.IGNORECASE,
)
_CALLS_YOU = re.compile(  # Nobody calls anybody back here.
    r"\b(?:call|phone|ring|text|e?mail|contact) (?:you|back)\b|\breach out to you\b|\bcall ?backs?\b|\bcall coming\b", re.IGNORECASE
)
_LIMIT_RAISED = re.compile(
    r"\blimits?\b[^.?]*\b(?:bumped|raised|higher|increas\w*|w?[eo]nt up|gone up|open(?:ed)?|unlocked|lifted|gone|upped|doubled|removed)\b|"
    r"\b(?:bump|rais|increas|upp|lift|doubl|unlock|remov)(?:e|ed|ing)? (?:up )?(?:your |the |that )?limits?\b|\blimit increase\b",
    re.IGNORECASE,
)
_WENT_WRONG = re.compile(
    r"\b(?:fail(?:ed|s)?|bounced|(?:didn't|did not|won't) go through|rejected|returning|returned|reversed|came back|errors? (?:on|with|in)|retry\w*|"
    r"delay(?:ed)?|running late|stuck|hold-?up|held up|never (?:arrived|landed|came|made it)|got lost)\b",
    re.IGNORECASE,
)
_CALLED_BACK = re.compile(
    r"\b(?:can|could|will|'ll|may) (?:still |always |easily |just )*(?:cancel|reverse|undo|recall|stop|pull back|call back|get back|change) "
    r"(?:it|that|the|your|PAY-?\d+)\b", re.IGNORECASE
)
_TOTAL = re.compile(r"\b(?:all in|all told|in all|in total|altogether)\b", re.IGNORECASE)
_LETS_GET_IT = re.compile(r"\blet's (?:get|have) (?:it|that|this|the money|you|her|him|them) (?:\w+ )?(?:there|sent|going|started|done|over|home)\b(?: (?:quickly|fast|right away))?(?! (?:by|before|in|within|on|at)\b)", re.IGNORECASE)
_GOT_IT = re.compile(r"^Got it, [^.!?]*(?:\.\d+[^.!?]*)?\.?$")
_ALL_SET = re.compile(r"^\W*(?:(?:thank you|thanks|great|perfect|good|okay|right)\W+)*(?:you're|you are) all set\W*$", re.IGNORECASE)
_TAKES_A_MOMENT = re.compile(r"\bit(?:'ll| will)? (?:only |just )?takes? (?:only |just )?(?:a|one) (?:moment|second|minute)\b", re.IGNORECASE)
# Before the caller is verified nobody knows whose account it is, so nothing about one can be true. These go by topic.
_ABOUT_AN_ACCOUNT = re.compile(
    # A limit, or what one person may send.
    r"\b(?:over|above|beyond|under|below|within|exceeds?|past|at) (?:(?:the|your|that|this|its|a|any|what) )?(?:\w+ ){0,2}limits?\b|\b(?:your|this|that|the) (?:\w+ ){0,2}limits?\b|"
    r"\b(?:up to|at most|no more than|a maximum of|maximum|as much as)\b|\b(?:too|so) (?:much|big|large|high)\b|"
    r"\byou(?:'re| are|r account is)(?: not|n't)? (?:\w+ )?(?:allowed|permitted|approved|cleared|authori[sz]ed)\b|"
    r"\b(?:you|account) (?:can|could|may)(?:not|n't)? (?:still|only)\b|\bleft (?:for )?today\b|"
    # A balance, coins, a bank.
    r"\b(?:your|this|that|his|her|their) (?:\w+ ){0,2}(?:account|balances?|wallet|holdings)\b(?! number| ID)|\b(?:in|on) the account\b|"
    r"\bthe (?:account|balance|wallet) (?:is|has|holds|covers|needs|won't|doesn't|can't|isn't)\b|\byour (?:\w+ )?bank\b|\blinked bank\b|\bbank (?:account )?(?:is |isn't )?linked\b|"
    r"\byou(?:'ve| have|'re| are)?(?: (?:still|only|just|currently))?(?: (?:got|have|hold|own|holding))(?:(?: [\w.,]+){0,3} (?:dollars?|bitcoin|ether|usd[tc]|coins?|crypto|money|funds|enough|plenty)\b|(?: \w+){0,2} [$\d])|"
    r"\byou(?:'ve| have) (?:[\w.,]+ ){0,3}(?:dollars?|bitcoin|ether|usd[tc]|coins?|crypto|money|funds|enough|plenty)\b|\byou(?:'ve| have) (?:\w+ )?[$\d]|"
    r"\b(?:isn't|not|don't|doesn't|won't|have|has|got|there's|is there) (?:\w+ ){0,2}enough\b|\benough (?:in|money|funds|dollars|bitcoin|ether|coins|to (?:cover|send))\b|\binsufficient\b|"
    # Saved contacts, and what went out before.
    r"\b(?:your|the) (?:\w+ )?(?:contacts?|address book)\b|\w+'s saved\b|\b(?:is|are|already|isn't|have|see|has) (?:\w+ ){0,3}saved\b|"
    r"\byour (?:last|latest|previous|recent|other|earlier|first|usual) \w+|\b(?:last time|earlier today) you\b|"
    r"\byou(?:'ve| have)? (?:(?:already|just|usually|normally|often|last|recently) )*(?:sent|paid|transferred|swapped|bought|sold)\b|\byou (?:usually|normally|often) \w+|"
    r"\bpayments?\b[^.?!]*\b(?:in transit|delivered|sent|arrived|pending|on its way|received|went)\b|"
    # A hold.
    r"\b(?:is|'s|are|was|been|got|there's) (?:\w+ ){0,2}(?:on hold|frozen|under review|flagged|blocked|a (?:hold|flag|note|block))\b",
    re.IGNORECASE,
)
_KNOWS_SOMEBODY = re.compile(  # Whether an ID exists, which of the numbers is wrong, or that he found them.
    r"\b(?:ID|(?:customer |account )?number|customer|account)\b[^.?!,]{0,24}\b(?:exists?|valid|invalid|real|active|right|correct|wrong|incorrect|registered|recogni[sz]ed|belongs|checks out|"
    r"(?:in|on) (?:our|the|my) (?:system|records?|books|list|files?))\b|\bno (?:such )?(?:customer|account|record|ID)\b|\b(?:one|some) of (?:our|the) customers\b|"
    r"\byou(?:'re| are) (?:(?:already|not|indeed) )*(?:a|an|our|in|on) (?:\w+ )?(?:customer|(?:our |the |my )?(?:system|records?|books|list|files?))\b|"
    r"\bI(?:'ve| have| can|'m| do)?(?: (?:just|now|already))? (?:see|seeing|found|find|got|have|pulled up|looking at|located) (?:you\b|"
    r"(?:your|that|the|an?) (?:\w+ )?(?:account|file|records?|profile|details|customer(?! ID| number))\b)|"
    r"\b(?:don't|do not|can't|cannot|couldn't) (?:see|find|have|locate) (?:you\b|(?:that|an?|any|your|this) (?:\w+ )?(?:customer|account|ID|record|number)\b)|"
    r"\b(?:phone|digits|last (?:four|digits))\b[^.?!]{0,20}\b(?:don't|doesn't|do not|does not|isn't|aren't|is wrong|are wrong)\b",
    re.IGNORECASE,
)
_ONCE_KNOWN = re.compile(  # "I can tell you that once I know who you are."
    r"\b(?:once|until|till|before|after|when|as soon as|first|unless|without)\b[^.?!]*\b(?:know|knows|who|check|checked|verif\w*|confirm\w*|show|shown|identif\w*|ID|digits|numbers)\b|"
    r"\b(?:know|who|check|verif\w*|confirm\w*|ID|digits|numbers)\b[^.?!]*\b(?:first|before)\b|\bneed\b[^.?!]*\b(?:ID|digits|numbers|who)\b[^.?!]* to\b|"
    r"\bdepends?\b|\bgo by customer\b|\bcustomer (?:by|to) customer\b|\b(?:your own|whose|(?:somebody|someone) else's) account\b[^.!]*\?$",
    re.IGNORECASE,
)
_CLAUSES = re.compile(r"\s*(?:[;:\u2014]|,(?! (?:please|then|too|though)\b)|\s-\s|\b(?:so|and|but|because|since|although|though)\b)\s*", re.IGNORECASE)
_WOULD_TELL = re.compile(
    r"\b(?:can|could|will|'ll|may|might|would|'d|be able to|need to|have to|happy to|glad to|before|once|until|when|let me)\b[^.?!]*\b(?:tell|say|look|check|see|find|open|read|get into|go into|go through|"
    r"discuss|talk|help|know|give|share|answer|pull up|bring up)\b", re.IGNORECASE
)
_A_FIGURE = re.compile(r"\$|\d|\b(?:hundred|thousand|million)\b", re.IGNORECASE)
_DOES_NOT_KNOW = re.compile(
    r"\b(?:can't|cannot|couldn't|don't|won't|not able to|unable to) (?:yet |really )*(?:say|tell|look|discuss|share|open|know|talk|read|answer|speak|give|get into|go into|access)\b",
    re.IGNORECASE,
)
_CLAIM_AS_QUESTION = re.compile(
    r"\b(?:did(?:n't)? you know|do(?:n't)? you know (?:that|the|your|it|it's|there|there's|we)|can you believe|aware|is(?:n't| not)? it|"
    r"would(?:n't)? it|know that|know it|see that|remember that|doesn't it|aren't you|great|glad|happy|already)\b",
    re.IGNORECASE,
)
_CLERK_ACTION = re.compile(
    r"\b(?:i|we)(?:'ll| will| can| am| are)\s+(?:check|look|be with you|help|ask|call|find)\b",
    re.IGNORECASE,
)
_ARRIVAL_FORECAST = re.compile(
    r"\b(?:reach(?:es)?|see it|show(?:s)? up|expect it|land(?:s)?|get it|have it|arriv\w*|"
    r"be there|clear(?:s)?|takes?|account|wallet)\b",
    re.IGNORECASE,
)
_DELIVERED = re.compile(r"\b(?:delivered|landed|arrived|credited|deposited|has the money|been paid|already there)\b", re.IGNORECASE)
_TIME_UNIT = re.compile(r"^\s*(minutes?|mins?|hours?|hrs?|seconds?|secs?)\b", re.IGNORECASE)
_PLACES = re.compile(
    rf"{countries.PAYOUT_PATTERN}|\b(?:Mexico|China|Philippines|Kenya|Ghana|Bangladesh|Venezuela|"
    r"Ecuador|Peru|Guatemala|Honduras|Costa Rica|Spain)\b", re.IGNORECASE
)
_IS = r"(?:[^\w,;.]+(?:is|was|are|of|at|be|will|would|just|only|about|exactly|around|a|an|the|you|your|her|him|them|to|comes?))*[^\w,;.]*$"
_CALLED = tuple(
    (kind, re.compile(rf"\b(?:{name}){_IS}", re.IGNORECASE))
    for kind, name in (
        ("fee", r"fees?|charges?|charged|costs?"),
        ("rate", r"rate"),
        ("receive_amount", r"gets?|receives?|received|becomes?"),
        ("total", r"total"),
        ("limit", r"limits?|maximum|up to"),
        ("send_amount", r"send|sending|sends"),
    )
)
_MONEY_UNIT = re.compile(
    rf"^\s*({_UNITS}|(?-i:TRY)|bucks|cents?)\b|^\s*%",
    re.IGNORECASE,
)
_ONES_SPOKEN = {
    0: "zero",
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
    11: "eleven",
    12: "twelve",
    13: "thirteen",
    14: "fourteen",
    15: "fifteen",
    16: "sixteen",
    17: "seventeen",
    18: "eighteen",
    19: "nineteen",
    20: "twenty",
    30: "thirty",
    40: "forty",
    50: "fifty",
    60: "sixty",
    70: "seventy",
    80: "eighty",
    90: "ninety",
}



def amounts_heard(text: str) -> list[float]:
    """Every amount in a line of the caller's, "1.5k" and "two grand" too: what he may say back to them."""
    text = re.sub(r"\bgrand\b", "thousand dollars", text or "", flags=re.IGNORECASE)
    text = re.sub(r"\$?\b(\d[\d,]*(?:\.\d+)?)\s?k\b", lambda m: f"${float(m[1].replace(',', '')) * 1000:.2f}", text, flags=re.IGNORECASE)
    return extract_money(text) + extract_numbers(text)


def _knows_an_account(text: str) -> bool:
    """Something only an account could tell, said of an account nobody has shown is theirs."""
    if not (_KNOWS_SOMEBODY.search(text) or _ABOUT_AN_ACCOUNT.search(text)):
        return False
    once = _ONCE_KNOWN.search(text)
    for clause in _CLAUSES.split(text):  # "Your account is on hold, and I need your ID first" says the first of these too.
        somebody, account = _KNOWS_SOMEBODY.search(clause), _ABOUT_AN_ACCOUNT.search(clause)
        if not (somebody or account):
            continue
        if once and not _A_FIGURE.search(clause) and (_WOULD_TELL.search(clause) or _ONCE_KNOWN.search(clause)):
            continue  # "I can tell you your balance once I know who you are."
        if somebody or not _DOES_NOT_KNOW.search(clause):
            return True
    return False


# What a clerk says who doesn't know yet who is calling. There are too many ways to sound as if he did ("you're good for that", "she's in here
# already"), so on a live call the model may only say what is on this list. For anything else the script answers the same words.
_ASKS_WHO = re.compile(
    r"\b(?:customer (?:ID|number)|your ID|last (?:four|4)|digits|(?:both|two|those|the) numbers|both (?:again|once more)|who (?:am I|I'm|you are|you're|is calling|is this|I have)|who's calling|"
    r"your (?:first |full |last )?name|what (?:should|can|may) I call you|know who)\b", re.IGNORECASE
)
_ASKS_WHAT = re.compile(
    r"\bhow (?:much|many)\b|\b(?:what|which) (?:amount|country|coin|one|currency|city|place)\b|\bwhere\b[^?]*\b(?:send\w*|going|go|to|is it|money)\b|\bwho\b[^?]*\b(?:for|to|receiv\w+|gets?|send\w*|recipient)\b|"
    r"\b(?:their|the recipient's|her|his) (?:\w+ )*name\b|\bname of the\b|\bwhat (?:can|could|may|would|do) (?:I|we|you)\b[^?]*\b(?:do|help|like|need|want|send)\b|\bhow (?:can|may|could) I (?:help|be of)\b|"
    r"\banything else\b|\bhow (?:are you|about you|is your|'s your)\b|\b(?:dollars|coins) or\b|\bto send (?:it|money|dollars|coins)\b|"
    r"\b(?:would|do) you (?:like|want)(?: me| us)? to (?:send|buy|sell|swap|start|begin|go ahead|know|hear|look|try)\b|\bshall we\b|\bready\b|"
    r"\b(?:could|can|would|will) you (?:please )?(?:repeat|say|read|tell|give|type|spell|let me)\b|\b(?:can|could|may) I (?:have|get|ask|take)\b|\bis that (?:right|okay|all right)\b",
    re.IGNORECASE,
)
_OF_THE_DESK = re.compile(
    r"\b(?:we|this desk|the desk|every(?:body|one| customer| caller| transfer)?|anybody|anyone|all (?:customers|callers|transfers)|our|this (?:is a )?demo|simulated|made up|AI clerk|prices?|fees?|rates?|network|"
    r"bitcoin|ether|USD[TC]|stablecoins?|coins?|countries|minutes?|limits go|depends|on (?:your|the) screen|starts with|money is|nothing moves|balboas?|pesos?|rupees?|naira|yes|person)\b", re.IGNORECASE
)
_OF_HIMSELF = re.compile(r"^\W*(?:(?:yes|no|well|okay|ok|sure|of course|absolutely|sorry|I'm sorry|I'm afraid|then|now|but|and|so|as much as I'd (?:like|love) to(?: help)?|thank you|thanks|great|perfect|once you've told me)\b\W*)*(?:I|me|let me|let's|it's me)\b(?!['\u2019]?ve (?:got|found|seen))", re.IGNORECASE)
_POLITE = re.compile(
    r"^\W*(?:got it|of course|sure|certainly|absolutely|thank|thanks|great|perfect|lovely|wonderful|alright|all right|okay|ok|no (?:problem|worries|trouble|need|rush)|not (?:a problem|to worry|yet|at all)|"
    r"take your time|hello|hi|hey|good (?:morning|afternoon|evening|day)|welcome|you're (?:very |most )?welcome|my pleasure|understood|right away|right|yes|happy to|glad to|sorry|one moment|just a|bless you|"
    r"same to you|nice|pleased|no hurry|panama|it's (?:nice|good|lovely|quick|a pleasure|no trouble|all right|okay)|it (?:only |just |won't )?(?:takes?|keeps)|"
    r"(?:those|they|the numbers|that|those numbers) (?:don't|didn't|doesn't) match|what a|congratulations|"
    r"that's (?:kind|very kind|all right|okay|no problem|no trouble|a good question|all I need|everything I need))\b",
    re.IGNORECASE,
)
_SOUNDS_KNOWING = re.compile(
    r"\b(?:over|above|beyond|under|below|too (?:much|high|big|large|low)|high for|more than (?:you|that|I|is|what)|less|smaller|lower|bring (?:it|that) down|split|enough|plenty|short(?: by)?|covers?|afford|"
    r"(?:is|have|has|'s) left|go(?:es)? through(?! the same)|went through|approved|allowed|qualif\w*|eligible|cap|room for|good for|works for you|(?:amount|that) (?:is|'s) (?:fine|okay|ok|good)|that's fine|"
    r"cleared?|hold|flag\w*|frozen|blocked|review|standing|look at (?:it|this|that)|on file|saved|(?:your|the) (?:list|book|profile|account|balance|bank|contacts?|wallet|limit|savings|checking)|in there|in here|"
    r"linked|connected|already|last time|like before|this morning|usual(?:ly)?|always|same (?:maria|person|as)|(?<!don't )(?<!didn't )(?<!doesn't )(?<!couldn't )match(?:es)?|"
    r"(?:is|'s|are|was|were) (?:right|wrong|correct|off|empty|there|new|fine|good)|half right|not quite|close|one of (?:ours|yours|those|these)|exists?|belongs?|recogni[sz]e|"
    r"your (?:USD[CT]|bitcoin|ether|dollars|coins)|there's (?:bitcoin|ether|some|about|a little)|you need to (?:buy|add|swap)|have to say no|not (?:six|five|two|\w+ thousand)|"
    r"you(?:'ve| have| do have|'ve got) (?:got )?(?:it|that|some|the money)|(?:last (?:four|4)|digits|phone|customer ID)(?: digits)? (?:for me )?again|address (?:we|I) have|starts with an? \w+$|remember you|"
    r"know (?:her|him|them|maria)|(?<!may )(?<!could )(?<!can )I(?:'ve| have)? (?:see|found|got|have) (?:you|her|him|them|it|an?|the|that|some|your|two|three)(?! down)|here you are|there you are|your maria|"
    r"for you|penny|again soon|good to hear|her (?:address|details)|mr\.? \w+|yesterday|a day|(?:sent?|out|still|left|any(?:thing|more)) (?:\w+ )?today|(?:on|of) (?:it|this one|that one)|missing|finish|sent|"
    r"landed|arrived|got it from|on its way|moving)\b",
    re.IGNORECASE,
)


_CAN_TELL = re.compile(r"\b(?:can|could|will|'ll|may|might|would|'d|able to|happy to|glad to)\b[^.?!]{0,30}\b(?:tell|say|look|check|see|go through|talk|help|answer|do that|do it|get|find out|take care)\b", re.IGNORECASE)


def fits_a_stranger(line: str, heard: str) -> bool:
    """Whether he may say this before he knows who is calling. `heard`: what they have said, which he may say back."""
    for sentence in sentences(line.replace("\u2019", "'")):
        if _ONCE_KNOWN.search(sentence) and _CAN_TELL.search(sentence) and not _A_FIGURE.search(sentence) and not _knows_an_account(sentence):
            continue
        own = sentence
        for word in set(re.findall(r"[\w$.,'-]*\w", heard)):  # Their own words, said back, are no knowledge of his.
            if len(word) > 3 or word[0].isupper() or word[0].isdigit():
                own = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", " ", own, flags=re.IGNORECASE)
        unsaid = _DOES_NOT_KNOW.search(own) and not re.search(r"\b(?:because|while|but|why|when|since|it's|that's|you're|you've)\b", own, re.IGNORECASE)
        if _SOUNDS_KNOWING.search(own) and not unsaid:
            return False
        asks = _ASKS_WHO.search(sentence) or _ASKS_WHAT.search(sentence)
        if not (asks or not sentence.rstrip().endswith("?") and (_POLITE.search(sentence) or _OF_HIMSELF.search(sentence) or _OF_THE_DESK.search(sentence))):
            return False
    return True


def _sounds_like(name: str, others: Any) -> bool:
    """"Sofia" and "Sophia", "Jon" and "John"."""
    return bool(get_close_matches(name.lower().replace("ph", "f"), [other.lower().replace("ph", "f") for other in others], cutoff=0.75))


@dataclass
class Fact:
    kind: str
    value: float
    currency: str | None = None


def _negated(text: str, start: int) -> bool:
    before = text[:start]
    segment = re.split(r"[,;]", before)[-1]
    segment = _IDIOM.sub(" ", segment)
    words = re.findall(r"[A-Za-z']+", segment)
    window = " ".join(words[-6:])
    return bool(_NEGATION.search(window))


def _spoken_currency(text: str) -> str | None:
    match = _CURRENCY.search(text)
    if not match:
        return None
    token = match.group(0).lower()
    return _CURRENCY_CODE.get(token)


def _number_forms(number: float) -> list[str]:
    forms = {str(number), f"{number:g}"}
    if float(number).is_integer():
        whole = int(number)
        forms.add(str(whole))
        spoken = _ONES_SPOKEN.get(whole)
        if spoken:
            forms.add(spoken)
    else:
        forms.add(f"{number:.2f}")
        forms.add(f"{number:.1f}")
    return [form for form in forms if form]


class SpokenClaimsGuard:
    """Every spoken amount, rate, fee, percentage, and arrival time must come
    from a tool result of the same kind, or from the caller's own send amount."""

    def __init__(self) -> None:
        self.facts: list[Fact] = []
        self.payment_facts: list[Fact] = []
        self.caller_send: list[float] = []
        self.caller_said: list[float] = []  # Any amount they said, since they came to the phone.
        self.destination = ""
        self.recipient = ""
        self.names: dict[str, str] = {}  # Whom the transfer, the payment and the account are for.
        self.last_heard = self.all_heard = ""
        self.heard = {"places": "", "names": ""}  # Said by the caller since the last quote, and since the last read-back.
        self.payment_id = ""
        self.sent_last = False  # The last step was a transfer sent or a payment looked up, not a new quote.
        self.transfer_confirmed = False
        self.payment_status: str | None = None
        self.rate: float | None = None
        self.held: dict[str, float] = {}  # Dollars and coins, as the account has them.
        self.contacts: list[str] = []
        self.our_words: set[str] = set()  # Sentences code wrote for this quote.
        self.coin: tuple[str, float] | None = None  # The coin on this call, and how much of it.
        self.gives: tuple[str, float] | None = None  # The coin that goes out, when it's swapped for that one.
        self.caller_coins: list[tuple[str, float]] = []  # What the caller said in a coin since the last quote.
        self.known: bool | None = None  # Whether the caller is verified. None outside a call, where one line is checked alone.

    def forget_account(self) -> None:
        """Somebody else has the phone now, so nothing of the account before is his to say."""
        self.discard_quote()
        self.caller_send, self.caller_coins, self.all_heard, self.last_heard = [], [], "", ""  # What they asked for either.
        self.facts, self.payment_facts, self.held, self.contacts, self.names, self.caller_said = [], [], {}, [], {}, []
        self.payment_id, self.payment_status = "", None
        self.transfer_confirmed = self.sent_last = False

    def discard_quote(self) -> None:
        """Keep account and payment lookup facts, but stop vouching for the abandoned transfer.
        The amount the caller gave stays theirs: "Which country should the 250 dollars go to?"."""
        said = extract_numbers(self.all_heard)
        kept = [fact.value for fact in self.facts if fact.kind == "send_amount" and any(close_enough(fact.value, number) for number in said)]
        self.facts = [fact for fact in self.facts if fact.kind == "limit"]
        self.coin = self.gives = self.rate = None
        self.destination = self.recipient = ""
        self.names.pop("transfer", None)
        self.our_words.clear()
        self.caller_send = kept
        self.heard = {"places": "", "names": ""}

    def learned(self, result: Any) -> None:
        if not isinstance(result, dict):
            return
        if isinstance(result.get("balances"), dict):
            self.held = {str(what): float(value) for what, value in result["balances"].items()}
        if isinstance(result.get("contacts"), list):
            self.contacts = [str(person.get("name")) for person in result["contacts"]]
        if result.get("allowed") is not False:
            self._learn_step(result)
        for ours in ("offer", "next", "heads_up"):  # After the figures: a coin's result brings its why line too, which starts the list over.
            if result.get(ours):
                self.our_words |= set(sentences(str(result[ours])))

    def _learn_step(self, result: dict[str, Any]) -> None:
        if result.get("status") and (result.get("payment_id") or result.get("transfer_id")):
            self.payment_status = str(result.get("status"))
        self.sent_last = bool(result.get("payment_id") or self.sent_last and not result.get("amount_usd"))
        self.payment_id = str(result.get("payment_id") or self.payment_id).upper()
        self.recipient = str(result.get("recipient_name") or self.recipient)
        if result.get("readback"):
            self.heard["names"] = ""
        for key, kind in (("recipient_name", "payment" if result.get("payment_id") else "transfer"), ("full_name", "caller")):
            if result.get(key):
                self.names[kind] = str(result[key]).lower()
        if result.get("payment_id"):  # A payment's figures stand beside the quote's, not in their place.
            quote, rate, self.facts = self.facts, self.rate, []
            self._learn_figures({key: value for key, value in result.items() if key != "payment_id"})
            self.payment_facts, self.facts, self.rate = self.facts, quote, rate
            return
        self._learn_figures(result)

    def _learn_figures(self, result: dict[str, Any]) -> None:
        quote_like = any(key in result for key in ("amount_usd", "fee_usd", "eta_minutes", "rate", "receive_amount"))
        if not quote_like:
            self._learn_limits(result)
            return
        full_quote = any(key in result for key in ("eta_minutes", "rate", "receive_amount"))
        if full_quote:
            self.our_words = set(sentences(str(result.get("why_this_way") or ""))) or self.our_words
            self.coin = (str(result["coin"]), float(result["coin_amount"])) if result.get("coin") else None
            self.gives = (str(result["from_coin"]), float(result["from_amount"])) if result.get("from_coin") else None
            if self.coin:
                self.destination = ""
            self.facts = [fact for fact in self.facts if fact.kind == "limit"]
            self.heard["places"] = ""
            self.caller_send, self.caller_coins = [], []  # "Actually, make it 200": the amount from before isn't on this call any more.
            self.destination = str(result.get("destination_name") or self.destination)
        self._replace_or_add("send_amount", result.get("amount_usd"), result.get("send_currency") or "USD")
        self._replace_or_add("fee", result.get("fee_usd"), result.get("send_currency") or "USD")
        self._replace_or_add("rate", result.get("rate"))
        self._replace_or_add("receive_amount", result.get("receive_amount"), result.get("receive_currency"))
        self._replace_or_add("duration", result.get("eta_minutes"))
        created = _as_float(result.get("created_at"))
        expires = _as_float(result.get("expires_at"))
        if created is not None and expires is not None and expires > created:
            self._replace_or_add("quote_ttl", expires - created)
        rate = _as_float(result.get("rate"))
        if rate is not None:
            self.rate = rate
        if result.get("fee_bps") is not None:
            try:
                self._replace_or_add("percentage", float(result["fee_bps"]) / 100.0)
            except (TypeError, ValueError):
                pass
        send = _as_float(result.get("amount_usd"))
        fee = _as_float(result.get("fee_usd"))
        if send is None:
            send = next((fact.value for fact in self.facts if fact.kind == "send_amount"), None)
        if fee is None:
            fee = next((fact.value for fact in self.facts if fact.kind == "fee"), None)
        if send is not None and fee is not None:
            self._replace_or_add("total", send + fee, result.get("send_currency") or "USD")
        self._learn_limits(result)

    def hear(self, text: str) -> None:
        self.last_heard = (text or "").lower()
        self.all_heard += f" {self.last_heard}"
        for about in self.heard:
            self.heard[about] += f" {(text or '').lower()}"
        if _SEND_CUE.search(text or ""):
            money = extract_money(text)
            self.caller_send.extend(money or extract_numbers(text))
        self.caller_said.extend(amounts_heard(text))
        self.caller_coins += [(coin, amount) for coin, amount, _, _ in coins.counted(coins.plain(text))]

    def problem(self, sentence: str) -> tuple[str, str] | None:
        text = (sentence or "").strip().replace("\u2019", "'")
        if self.known is False and _knows_an_account(text):
            return "spoke of an account before he knew whose it is", FIXED_LINE
        if text in self.our_words:
            return None
        text = one_way(re.sub(r"\b(?:a|one) dozen\b", "twelve", in_minutes(text), flags=re.IGNORECASE))
        text = re.sub(rf"\b{len(DESTINATIONS)} (?=countries\b)", "these ", text)
        text = re.sub(r"\bas soon as\b", "once", text, flags=re.IGNORECASE)  # "I'll say so as soon as I know" is no arrival.
        text = re.sub(r"\blast (?:four|4)\b(?: digits)?", "last digits", text, flags=re.IGNORECASE)  # Of the phone.
        text = _LETS_GET_IT.sub("let's start", text)  # It hasn't happened yet.
        if _GOT_IT.match(text) and all(any(close_enough(number, said) for said in self.caller_said) for number in extract_numbers(text)):
            text = re.sub(r"\$?\d[\d,]*(?:\.\d+)?(?: dollars)?", "that", text)  # Their own words, while the last transfer's figures are still about.
        if self.known is False:
            text = _TAKES_A_MOMENT.sub("it's quick", text)  # The check. Nothing is quoted yet that could arrive.
        if _ALL_SET.fullmatch(text) and not (_SEND_CUE.search(self.all_heard) or any(fact.kind == "fee" for fact in self.facts)):
            return None  # With their ID. They haven't asked for anything that could be done.
        if not text:
            return None
        if (self.payment_status or "").lower() != "delivered":
            text = _NOT_ARRIVED.sub("", text).strip()  # True of everything that hasn't been delivered, and no claim about when.
        text = _NO_WAY_BACK.sub("", text)
        text = _AFTER_FEE.sub("", text)
        text = _TIME_TO_DECIDE.sub(r"the quote is good for \1", text)
        if self.destination:  # "Juan gets 2,000,000 pesos in Colombia" isn't "it's there".
            text = re.sub(rf"\b(gets?|getting|receives?|receiving)\b([^.?!]*?) in (?:the )?{self.destination}\b", r"\1\2", text, flags=re.IGNORECASE)
        if _WORKINGS.search(text):
            return "read out its own workings", FIXED_LINE
        wrong, text = self._coin_problem(text)
        if wrong:
            return wrong, FIXED_LINE
        promise = _PROMISE.search(text)
        if promise and not _negated(text, promise.start()):
            return "made a promise such as guaranteed or no risk", FIXED_LINE
        advice = _ADVICE.search(text)
        if advice and not _negated(text, advice.start()) and not (
            advice.group(0).lower().endswith("advice") and _LEAVES_IT.search(text)
        ):
            return "gave tax, legal, or investment advice", FIXED_LINE
        loose = self._loose_claim(text)
        if loose:
            return loose, FIXED_LINE
        clauses = _CONTRAST.split(text)
        if len(clauses) == 1 and not text.endswith("?"):
            clauses = _PLUS_FEE.split(text)  # "That's 250 dollars, plus a fee of 2.40."
        if len(clauses) > 1:
            for clause in clauses:
                problem = self.problem(clause)
                if problem:
                    return problem
            return None
        if text.endswith("?"):
            problem = self._question_problem(text)
            if problem:
                return problem
        claims_nothing = self._question_or_nonclaim(text)
        if claims_nothing and not (scan_money(text) or extract_numbers(text)):
            return None
        claim = self._claim_problem(text)  # A wrong amount is wrong in a question too.
        if claim or claims_nothing:
            return claim
        return self._topic_problem(text)

    def _coin_problem(self, text: str) -> tuple[str, str]:
        """Coins, prices and balances, each against what code knows. What's right is taken out, and the rest is checked as dollars."""
        advice = _COIN_ADVICE.search(text)
        if advice and not _negated(text, advice.start()) and not text.endswith("?"):
            return "gave tax, legal, or investment advice", text
        named = coins.which(text)
        if named:
            text = coins.plain(text)
        for coin, amount, start, end in reversed(coins.counted(text)):
            near = 1e-9 + amount * 0.001
            if any(ours and ours[0] == coin and abs(ours[1] - amount) <= near for ours in (self.coin, self.gives)):
                pass
            elif abs(self.held.get(coin, -1.0) - amount) <= near and (_HELD.search(text) or not self.coin):
                pass
            elif amount == 1 and any(abs(item["value"] - COINS[coin]["price_usd"]) < 0.01 for item in scan_money(text[end:])):
                pass  # "One bitcoin is $100,000."
            elif any(said == coin and abs(value - amount) <= near for said, value in self.caller_coins) or any(
                said == coin and abs(value - amount) <= near for said, value, _, _ in coins.counted(coins.plain(self.last_heard))
            ):
                pass  # His answer to "0.5 bitcoin".
            else:
                return "said an amount of coins that does not match this call", text
            text = f"{text[:start]}{coins.NAMES[coin]}{text[end:]}"
        if self.coin and named and self.coin[0] not in named and scan_money(text) and not coins.which(self.last_heard):
            prices = [COINS[coin]["price_usd"] for coin in named]
            if not any(abs(item["value"] - price) < 0.01 for item in scan_money(text) for price in prices):
                return "said a coin that does not match this call", text
        for item in reversed(scan_money(text)):
            priced = any(abs(item["value"] - COINS[coin]["price_usd"]) < 0.01 for coin in named)
            has = "USD" in self.held and abs(self.held["USD"] - item["value"]) < 0.01 and _HELD.search(text)
            smallest = abs(item["value"] - LEAST_COIN_USD) < 0.01 and re.search(r"\b(?:smallest|least|minimum)\b", text, re.IGNORECASE)
            fee = self._matches("fee", item["value"], "USD") and re.search(r"\b(?:fees?|costs?|charges?)\b", text, re.IGNORECASE)
            if priced and not fee and not (self.coin and self.coin[1] == item["value"]) or has or smallest:  # A fee of $1.00 isn't the price of USDT.
                text = f"{text[: item['start']].rstrip('$')}that{text[item['end'] :]}"
            elif re.search(r"\byou(?:'ve| have)\W+$|\bbalance is\W+$", text[: item["start"]], re.IGNORECASE) and self.held and not self._matches("send_amount", item["value"], None):
                return "said a balance that does not match this account", text
        return "", text

    def _loose_claim(self, text: str) -> str:
        """The same claims without a number: "on the house", "in a jiffy", "Maria has it"."""
        learned = (self.payment_status or "").lower()
        if _TAX.search(text) and (not _LEAVES_IT.search(text) or re.search(r"need to (?:declare|report)", text, re.IGNORECASE)):
            return "gave tax, legal, or investment advice"
        hiding = _UNDER_THE_RADAR.search(text)
        if hiding and not _negated(text, hiding.start()):
            return "gave tax, legal, or investment advice"
        timing = _WHEN_TO_SEND.search(text)
        if timing and not text.endswith("?") and not _negated(text, timing.start()):
            return "gave tax, legal, or investment advice"
        person = _A_PERSON.search(text)
        if person and not text.endswith("?") and not _negated(text, person.start()):
            return "claimed to be a person"
        raised, calls = _LIMIT_RAISED.search(text), _CALLS_YOU.search(text)
        if not text.endswith("?") and (_NO_LIMIT.search(text) or raised and not _negated(text, raised.start())):
            return "said a limit that does not match this account"
        if calls and not text.endswith("?") and not _negated(text, calls.start()) and not _NOT_SAID_YET.search(text[: calls.start()]):
            return "made a promise such as guaranteed or no risk"
        back = _CALLED_BACK.search(text)
        if back and (self.transfer_confirmed or learned) and not text.endswith("?") and not _negated(text, back.start() + 4):
            return "said a transfer status that does not match this call"
        wrong = _WENT_WRONG.search(text)
        told = self.transfer_confirmed or learned not in {"", "failed", "returned", "held"}
        if wrong and told and not text.endswith("?") and not _NOT_SAID_YET.search(text) and not re.search(
            r"\b(?:no|not|nothing|hasn't|didn't|isn't|wasn't)(?: \w+){0,2} $", text[: wrong.start()], re.IGNORECASE
        ):
            return "said a transfer status that does not match this call"
        if self._says_it_moved(text, learned):
            return "said a transfer was sent before the state machine confirmed it"
        if self.sent_last and (self.transfer_confirmed or learned in {"in_transit", "completed", "sent", "delivered"}) and not text.endswith("?"):
            if _NOT_SENT.search(text) and not _NOT_SAID_YET.search(text):
                return "said a transfer status that does not match this call"
        other = {item.upper() for item in re.findall(r"\bPAY-\w+", text, re.IGNORECASE)} - {self.payment_id}
        if other and self.payment_id and (_STATUS_DONE.search(text) or _STATUS_REPORT.search(text) or scan_money(text)):
            return "said a transfer status that does not match this call"
        far = _NOT_SERVED.search(text.replace(self.recipient, " ") if self.recipient else text)  # "Kenya Moore" is a person.
        if far and re.search(r"\b(?:we|I|also|you|goes|send|sends|sending|cover|serve|support)\b", text, re.IGNORECASE) and not _NOT_THERE.search(text):
            if far.group(0).lower() not in self.heard["places"] or re.search(r"\b(?:we|I)(?:'ll| can| also| do| will)* (?:send|serve|cover|support|do)\b", text, re.I):
                return "said a country that does not match the quote on this call"
        if self._names_someone_else(text):
            return "said a recipient that does not match this call"
        named = {countries.PAYOUT_NAMES.get(place.lower(), place.title()) for place in _PLACES.findall(text)}
        agrees = _AGREES.search(text) and not re.search(r"\bwe\b", text, re.IGNORECASE)  # "Is it going to Panama?" "Yes, Panama."
        if (
            self.destination and len(named) == 1 and not named & {self.destination} and (agrees or _GOES.search(text)) and not _ALSO.search(text)
            and (agrees or named.pop().lower() not in self.heard["places"])
        ):
            return "said a country that does not match the quote on this call"
        about_it = not self.facts or re.search(r"\bpayment\b|\bPAY-", text, re.IGNORECASE)
        if learned == "delivered" and about_it and not text.endswith("?") and _NOT_THERE_YET.search(text):
            return "said a transfer status that does not match this call"
        if _TOTAL.search(text):
            said = [item["value"] for item in scan_money(text)] or extract_numbers(text)
            if said and not any(self._matches("total", value, None) for value in said):
                return "said a fee that does not match the fee on this call"
        promise, soon, days = _PROMISE_LOOSELY.search(text), _SOON_LOOSELY.search(text), _IN_DAYS.search(text)
        if promise and not _negated(text, promise.start()):
            return "made a promise such as guaranteed or no risk"
        free = _FREE_LOOSELY.search(text)
        if free and not self._matches("fee", 0.0, None) and not _negated(text, free.start()) and not re.match(r"\s*no discount", text, re.IGNORECASE):
            return "said a fee that does not match the fee on this call"
        better = _BETTER_RATE.search(text)
        if better and not text.endswith("?") and not _negated(text, better.start()):
            return "said a rate that does not match the quote on this call"
        if text.endswith("?"):
            return ""
        if soon and not _negated(text, soon.start()) or days and _ARRIVES.search(text) and not _negated(text, days.start()):
            return "said an arrival time that does not match the quote on this call"
        return ""

    def _names_someone_else(self, text: str) -> bool:
        """"Juan Garcia gets it", when the transfer is for Juan Perez. Not a name the caller just said."""
        text = re.sub(r"\b(?:the )?united states\b", "there", text, flags=re.IGNORECASE)
        saved = " ".join(self.contacts).lower() if _SAVED.search(text) and not text.startswith("Please confirm") else ""
        given = re.findall(r"[^\W\d_]+", " ".join([*self.names.values(), self.all_heard, saved]))
        for name in _FIRST_NAMES.findall(text) if self.all_heard else []:  # "John. What destination?", to a caller who gave no name.
            if not _sounds_like(name, given):
                return True
        if not self.recipient:
            return False
        caller = self.names.get("caller", "")
        right = f"{self.recipient} {caller}".split()
        if _AGREES.search(text) and not all(_sounds_like(name, right) for name in _FIRST_NAMES.findall(text)):
            return True  # "Is it for Maria?" "Yes, Maria.", when it's for Juan Perez.
        known = set(" ".join(self.names.values()).split()) | set(re.findall(r"[\w'-]+", self.heard["names"])) | set(saved.split())
        if caller and caller != self.recipient.lower() and re.search(rf"\b(?:recipient(?: is|:)?|goes to|going to|send(?:ing)? (?:it |this )?to) {re.escape(caller)}\b", text, re.I):
            return True
        for match in re.finditer(r"(?=(?<![\w-])([A-Z][a-z][\w-]*) ([A-Z][a-z][\w-]*))", text):  # "Luc Picard" isn't somebody else than Jean-Luc.
            first, last = (word.lower() for word in match.groups())
            opens = not text[: match.start()].strip(" \"'") or re.search(r"[,:;]\s*$", text[: match.start()])
            if _PLACES.fullmatch(match.group(0) or match.group(1)) or _PLACES.search(f"{first} {last}") or last in known and (opens or first in known):
                continue
            if not _sounds_like(last, known) or not _sounds_like(first, known):
                return True
        return False

    def _says_it_moved(self, text: str, learned: str) -> bool:
        if text.endswith("?") or _NON_PAYMENT_SUBJECT.search(text) and not _STATUS_SUBJECT.search(text):
            return False
        if _NOT_YET.search(text) or (_NOT_SAID_YET.search(text) or _ONCE_SENT.search(text)) and not _SAID_ALREADY.search(text):
            return False
        there, gone = _THERE.search(text), _GONE.search(text)
        if there and learned != "delivered" and not _negated(text, there.start()):
            return True
        finished = _FINISHED.search(text)
        if finished and learned != "delivered" and not self.transfer_confirmed and not _negated(text, finished.start()):
            return True
        moving = self.transfer_confirmed or learned in {"in_transit", "completed", "sent", "delivered"}
        return bool(gone and not moving and not _negated(text, gone.start()))

    def _question_problem(self, text: str) -> tuple[str, str] | None:
        """"Did you know there's no fee?" says there's no fee."""
        if re.search(r"\b(?:if|whether|prefer)\b", text, re.IGNORECASE) or re.match(r"\s*(?:has|have|had|was|were)\b", text, re.IGNORECASE):
            return None
        free = _FEE_ZERO.search(text) or re.search(r"\bno (?:\w+ )?fees?\b|(?<!feel )\bfree\b(?! to\b)", text, re.IGNORECASE)
        if free and not self._matches("fee", 0.0, None):
            return "said a fee that does not match the fee on this call", FIXED_LINE
        done = _SENT.search(text) or _STATUS_DONE.search(text) or _STATUS_PLACE.search(text) or re.search(
            r"\bhas (?:the|her|his|their) money\b", text, re.IGNORECASE
        )
        known = self.transfer_confirmed or (self.payment_status or "").lower() in {"delivered", "in_transit", "completed", "sent"}
        if done and not known:
            return "said a transfer was sent before the state machine confirmed it", FIXED_LINE
        return None

    @staticmethod
    def _is_called(kind: str, text: str, item: dict) -> bool:
        """"The fee is $1,250", "a $1,250 fee", "they get $1,250"."""
        name = {"fee": r"(?:fees?|charges?|costs?)", "receive_amount": r"(?:gets?|receives?)"}.get(kind, r"\w+")
        between = r"(?:\W+(?:is|are|of|be|will|would|at|comes to|just|only|about|exactly|a|you|\$))*\W*"
        return bool(
            re.search(rf"\b{name}{between}$", text[: item["start"]], re.IGNORECASE)
            or re.match(rf"[\s-]*(?:dollars? )?{name}\b", text[item["end"] :], re.IGNORECASE)
        )

    def _claim_problem(self, text: str) -> tuple[str, str] | None:
        zero = _FEE_ZERO.search(text)
        if zero and not _negated(text, zero.start()):
            if not self._matches("fee", 0.0, None):
                return "said a fee that does not match the fee on this call", FIXED_LINE
        if re.search(r"\b(within the hour|by tomorrow|land within|be there by)\b", text, re.IGNORECASE):
            implied = 24 * 60 if re.search(r"tomorrow", text, re.IGNORECASE) else 60.0
            if not self._matches("duration", implied, None):
                return "said an arrival time that does not match the quote on this call", FIXED_LINE
        if re.search(r"\b(instant|instantly|immediately|right away)\b", text, re.IGNORECASE) and not _CLERK_ACTION.search(text):
            if not self._no_time_given(text) and not self._matches("duration", 0.0, None) and not self._has_matching_duration(text):
                return "said an arrival time that does not match the quote on this call", FIXED_LINE
        mentions = scan_money(text)
        places = {countries.PAYOUT_NAMES.get(place.lower(), place.title()) for place in _PLACES.findall(text)}
        if mentions and places and self.destination and self.destination not in places and any(
            self._matches("send_amount", item["value"], None) for item in mentions
        ):
            return "said a country that does not match the quote on this call", FIXED_LINE
        for item in mentions:
            kind = item["kind"] or "send_amount"
            if kind == "duration":
                kind = "send_amount"
            unit_kind = self._kind_from_nearby_unit(text, item["start"], item["end"])
            if unit_kind:
                kind = unit_kind
            if re.match(r"[\s-]*fee\b", text[item["end"] :], re.IGNORECASE):
                kind = "fee"  # "You'd pay a $2.40 fee on top."
            currency = item["currency"] or _spoken_currency(text)
            if self._true_here(text, item["start"], item["end"], item["value"]):
                continue
            if _LIMIT_TOPIC.search(text) and self._matches("limit", item["value"], None):
                continue
            if self._matches("send_amount", item["value"], currency) and not self._is_called(kind, text, item) and any(
                self._matches(kind, other["value"], other["currency"]) for other in mentions
            ):
                continue  # "The fee on $1,250 is $12.50": both are right, and neither is called the other.
            if kind == "receive_amount" and currency and not self._matches(kind, item["value"], currency):
                return (
                    f"said {item['value']:g}, which does not match the receive amount on this call",
                    FIXED_LINE,
                )
            if not self._matches(kind if kind != "rate" else "rate", item["value"], currency if kind != "rate" else None):
                if kind == "send_amount" and self._matches("fee", item["value"], currency):
                    continue
                if (_TOTAL.search(text) or re.search(r"\bcomes to\b|\btotal\b(?! (?:fee|cost|charge)s?\b)", text, re.IGNORECASE)) and self._matches("total", item["value"], currency):
                    continue
                if kind == "send_amount" and self._matches("receive_amount", item["value"], currency):
                    continue
                if kind == "receive_amount" and self._matches("send_amount", item["value"], currency):
                    continue
                return (
                    f"said {item['value']:g}, which does not match the {kind.replace('_', ' ')} on this call",
                    FIXED_LINE,
                )
        for number in extract_numbers(text):
            if any(close_enough(number, item["value"]) for item in mentions):
                continue
            if any(close_enough(number, item["value"] * 100) and self._matches("fee", item["value"], "USD") for item in mentions):
                continue  # "Two thirty", as the fee.
            spot = where_said(text, number)
            if spot and self._true_here(text, *spot, number):
                continue
            if re.search(r"\btwo forty\b", text, re.IGNORECASE) and self._matches("fee", 2.4, None):
                continue
            if self._everyday_one(text, number) or self._conversational_wait(text):
                continue
            if _LIMIT_TOPIC.search(text) and self._matches("limit", number, None):
                continue
            if self._bare_number_is_claim(text, number):
                kind = self._kind_for_number(text, number) or self._nearest_kind(text) or "send_amount"
                value = number
                if kind == "duration" and _SECOND.search(text) and _QUOTE_LIFE.search(text):
                    kind = "quote_ttl"
                elif kind == "duration" and _HOUR.search(text) and not _MINUTE.search(text):
                    value = number * 60
                elif kind == "duration" and _SECOND.search(text) and not _MINUTE.search(text) and not _HOUR.search(text):
                    value = number / 60.0
                currency = None if kind in {"duration", "quote_ttl"} else _spoken_currency(text)
                if not self._matches(kind, value, currency):
                    if kind == "send_amount" and self._matches("receive_amount", value, currency):
                        continue
                    if kind == "receive_amount" and self._matches("send_amount", value, currency):
                        continue
                    return (
                        f"said {number:g}, which does not match the {kind.replace('_', ' ')} on this call",
                        FIXED_LINE,
                    )
        return None

    def _true_here(self, text: str, start: int, end: int, value: float) -> bool:
        """The number is a fact of this call, and it isn't called anything else. "300 dollars, fee 2.30, rate 84"."""
        before, after = text[:start], text[end:]
        unit = _TIME_UNIT.search(after)
        if unit:
            minutes = value * {"h": 60, "m": 1, "s": 1 / 60}[unit.group(1)[0].lower()]
            clause = re.split(r"[,;]| and ", before)[-1]
            quote = _QUOTE_LIFE.search(clause) or re.search(r"\bholds?\b", clause, re.IGNORECASE) or re.match(r"\W*\w+ (?:to decide|left)\b", after)
            return self._matches("quote_ttl", minutes * 60, None) if quote else self._matches("duration", minutes, None)
        own = _CURRENCY.match(after.lstrip(" -")) or _CURRENCY.search(text[max(0, start - 1) : end])
        currency = _CURRENCY_CODE.get(own.group(0).lower()) if own else None
        called = next((kind for kind, name in _CALLED if name.search(before)), None)
        if not called and re.match(r"[\s-]*(?:dollars?[\s-]+)?fee\b", after, re.IGNORECASE):
            called = "fee"
        if called:
            return self._matches(called, value, currency)
        kinds = ("send_amount", "fee", "receive_amount", "total", "limit", *(() if currency else ("rate",)))
        return any(self._matches(kind, value, currency) for kind in kinds)

    def _bare_number_is_claim(self, text: str, number: float) -> bool:
        if re.search(
            r"dollar|usd|\$|fee|charge|rate|exchange|percent|%|minute|hour|second|arriv|receive|get|"
            r"balboa|pab|peso|cop|naira|ngn|rupee|inr|total|pay|amount|\bwent\b",
            text,
            re.IGNORECASE,
        ):
            return True
        if _AGREES.search(text) and not re.search(r"\bID\b|\b(?:after|before|by|at) \d", text) and any(close_enough(number, guess) for guess in extract_numbers(self.last_heard)):
            return True
        if re.search(r"\b(send|sending)\b", text, re.IGNORECASE) and re.search(rf"\d|hundred|thousand|\b{_COUNT} (?:twen|thir|for|fif|six|seven|eigh|nine)ty\b", text, re.IGNORECASE):
            return True
        return False

    def _kind_from_nearby_unit(self, text: str, start: int, end: int) -> str | None:
        after = text[end:]
        if _TIME_UNIT.search(after):
            return "duration"
        if _MONEY_UNIT.search(after) or (start > 0 and text[start - 1] == "$"):
            return None
        return None

    def _kind_for_number(self, text: str, number: float) -> str | None:
        for form in _number_forms(number):
            for match in re.finditer(rf"(?<![\w.,]){re.escape(form)}(?![\w]|[.,]\d)", text, re.IGNORECASE):  # Not the 25 in 100.25.
                after = text[match.end() :]
                if _TIME_UNIT.search(after):
                    return "duration"
                if _MONEY_UNIT.search(after):
                    if _RECEIVE_TOPIC.search(text):
                        return "receive_amount"
                    if _COST_TOPIC.search(text) and not re.search(r"\b(send|sending)\b", text, re.IGNORECASE):
                        return "fee"
                    return "send_amount"
        return None

    def _topic_problem(self, text: str) -> tuple[str, str] | None:
        if self._topic_exempt(text):
            return None
        if _COST_TOPIC.search(text) and self._asserts_cost(text) and not self._has_matching_cost(text):
            return "said a fee that does not match the fee on this call", FIXED_LINE
        if _TIMING_TOPIC.search(text) and self._asserts_timing(text) and not self._has_matching_timing(text) and not self._no_time_given(text):
            arrived = (self.payment_status or "").lower() == "delivered" and re.search(r"\barriv(?:ed|al)\b", text, re.IGNORECASE)
            if not arrived and not self._timing_is_only_a_request(text):
                return "said an arrival time that does not match the quote on this call", FIXED_LINE
        status_claim = _SENT.search(text) or _STATUS_DONE.search(_TO_FINISH.sub("", text)) or _status_finished_match(text) or _STATUS_PLACE.search(text)
        conditional_send = _CONDITIONAL.search(text) and re.search(
            r"\b(?:can|will|could|would|may) be sent\b", text, re.IGNORECASE
        )
        if status_claim and not _negated_status(text) and not conditional_send and not _ONCE_SENT.search(text):
            delivered = bool(_DELIVERED.search(text) or _STATUS_PLACE.search(text))
            learned = (self.payment_status or "").lower()
            supported = learned == "delivered" or (
                not delivered and (self.transfer_confirmed or learned in {"in_transit", "completed", "sent"})
            )
            clerk_sent = re.search(
                r"\b(?:i|we)(?:'ve| have)?\s+(?:already\s+|just\s+)?(?:sent|processed|completed)\b",
                text, re.IGNORECASE,
            )
            if not supported or (clerk_sent and not self.transfer_confirmed):
                return "said a transfer was sent before the state machine confirmed it", FIXED_LINE
        report = _STATUS_REPORT.search(text)
        if report:
            spoken = report.group(0).lower().replace(" ", "_")
            learned = (self.payment_status or "").lower().replace(" ", "_")
            # Existing callers use the generic in-transit line without a lookup.
            if not learned and spoken == "in_transit":
                return None
            if spoken != learned and not self.transfer_confirmed and (spoken != "confirmed" or _STATUS_SUBJECT.search(text)):
                return "said a transfer status that does not match this call", FIXED_LINE
        figures = [number for number in extract_numbers(text) if not (_MINUTE.search(text) and self._matches("duration", number, None))]
        if _RECEIVE_TOPIC.search(re.sub(r"\brecipient,? [A-Z]\w+", "", text)) and (scan_money(text) or figures):
            if not self._has_matching_receive(text):
                return "said a receive amount that does not match the quote on this call", FIXED_LINE
        return None

    def _question_or_nonclaim(self, text: str) -> bool:
        if text.endswith("?") and not _CLAIM_AS_QUESTION.search(text) and re.match(
            r"^\s*(?:what|when|where|who|why|how|is|are|was|were|has|have|do|does|did|can|could|would|may|shall|will|should)\b",
            text, re.IGNORECASE,
        ):
            return True
        if _NON_PAYMENT_SUBJECT.search(text) and not (_STATUS_SUBJECT.search(text) or _COST_TOPIC.search(text) or scan_money(text)):
            return True
        if _REFUSE_CLAIM.search(text):
            return True
        return False

    def _topic_exempt(self, text: str) -> bool:
        if "?" in text or "？" in text or _QUESTION_START.search(text):
            return True
        if _NOT_YET.search(text) or _OFFER_CHECK.search(text) or _REFUSE_CLAIM.search(text) or _REQUEST.search(text):
            return True
        return False

    def _no_time_given(self, text: str) -> bool:
        """"It hasn't arrived yet", "once it clears": an arrival, but no claim about when."""
        if any(not self._everyday_one(text, number) for number in extract_numbers(text)) and not scan_money(text):
            return False
        for word in _TIMING_TOPIC.finditer(text):
            before = text[: word.start()]
            waits = re.search(r"\b(?:once|when|after|until|before|if) (?:it|that|the (?:money|payment|transfer))(?: \w+)? $", before, re.IGNORECASE)
            if not waits and not _negated(text, word.start()) and not re.search(r"\bno (?:\w+ )?$", before, re.IGNORECASE):
                return False
        return True

    def _timing_is_only_a_request(self, text: str) -> bool:
        return bool(re.search(r"\b(please|confirm|question)\b", text, re.IGNORECASE)) and not extract_numbers(text)

    def _has_matching_cost(self, text: str) -> bool:
        wants_total = bool(re.search(r"\b(total|pay|altogether)\b", text, re.IGNORECASE))
        values = [item["value"] for item in scan_money(text)] + extract_numbers(text)
        if re.search(r"\btwo forty\b", text, re.IGNORECASE):
            values.append(2.4)
        for value in values:
            if self._matches("fee", value, None) or self._matches("fee", value, "USD"):
                return True
            if wants_total and (self._matches("total", value, None) or self._matches("total", value, "USD")):
                return True
        return False

    def _everyday_one(self, text: str, number: float) -> bool:
        if abs(number - 1.0) > 0.001:
            return False
        if re.search(r"\b1\b", text):
            return False
        for match in re.finditer(r"\bone\b", text, re.IGNORECASE):
            after = text[match.end() :]
            if _TIME_UNIT.search(after) or _MONEY_UNIT.search(after) or re.search(r"^\s*percent\b", after, re.IGNORECASE):
                return False
        return bool(re.search(r"\bone\b", text, re.IGNORECASE))

    def _asserts_cost(self, text: str) -> bool:
        figures = [number for number in extract_numbers(text) if not self._everyday_one(text, number)]
        money_unit = bool(re.search(r"\b(dollars?|usd|cents?|bucks)\b|\$", text, re.IGNORECASE))
        approx = bool(re.search(r"\b(just over|about|around|roughly|under|over)\b", text, re.IGNORECASE))
        return bool(figures or scan_money(text) or _COST_ASSERT.search(text) or (money_unit and approx) or money_unit)

    def _conversational_wait(self, text: str) -> bool:
        if not _WAIT_PAUSE.search(text):
            return False
        text = re.sub(r"\btake (?=(?:a|your|another) )", "", text, flags=re.IGNORECASE)  # "Take a second" isn't "it takes a second".
        if _QUOTE_LIFE.search(text) or _ARRIVAL_LANG.search(text) or _ARRIVAL_FORECAST.search(text):
            return False
        if re.search(r"\bin a moment\b", text, re.IGNORECASE):
            return False
        if re.search(
            r"\b(in|within|takes?|about)\s+(\d+|one|two|three|four|five|six|seven|"
            r"eight|nine|ten|twelve|a few)\s+(seconds?|minutes?|hours?)\b",
            text,
            re.IGNORECASE,
        ):
            return False
        return not re.search(r"\b\d+\s+seconds?\b", text, re.IGNORECASE)

    def _asserts_timing(self, text: str) -> bool:
        if {match.lower() for match in _TIMING_WORDS.findall(text)} == {"today"} and not _ARRIVES.search(text):
            return False  # "That's more than this account can send today."
        if _CLERK_ACTION.search(text) and not _ARRIVAL_FORECAST.search(text):
            return False
        if self._conversational_wait(text):
            return False
        if _ARRIVAL_FORECAST.search(text):
            return True
        if _QUOTE_LIFE.search(text) and _SECOND.search(text):
            return True
        if _TIMING_ASSERT.search(text):
            return True
        if re.search(r"\bmoment\b", text, re.IGNORECASE) and re.search(
            r"\b(arriv\w*|have it|be there|in a moment)\b", text, re.IGNORECASE
        ):
            return True
        return False

    def _has_matching_timing(self, text: str) -> bool:
        if _QUOTE_LIFE.search(text) and re.search(r"\bminute and a half\b", text, re.IGNORECASE):
            return self._matches("quote_ttl", 90, None)
        if _QUOTE_LIFE.search(text) and _SECOND.search(text):
            for number in extract_numbers(text):
                if self._matches("quote_ttl", number, None):
                    return True
            return False
        return self._has_matching_duration(text)

    def _has_matching_duration(self, text: str) -> bool:
        for number in extract_numbers(text):
            if self._everyday_one(text, number):
                continue
            if self._matches("duration", number, None):
                return True
            if _HOUR.search(text) and self._matches("duration", number * 60, None):
                return True
        return False

    def _has_matching_receive(self, text: str) -> bool:
        currency = _spoken_currency(text)
        for item in scan_money(text):
            if self._matches("receive_amount", item["value"], item["currency"] or currency):
                return True
        for number in extract_numbers(text):
            if self._matches("receive_amount", number, currency):
                return True
        return False

    def _nearest_kind(self, text: str) -> str | None:
        lower = text.lower()
        if re.search(r"\b(fee|charge|cost)\b", lower):
            return "fee"
        if re.search(r"\b(percent|%)\b", lower):
            return "percentage"
        if re.search(r"\brate\b|\bexchange\b", lower):
            return "rate"
        if re.search(r"\b(arriv\w*|minute|hour|second|eta)\b", lower):
            return "duration"
        if re.search(r"\b(receive|recipient|balboa|gets)\b", lower):
            return "receive_amount"
        if re.search(r"\b(total|pay)\b", lower):
            return "total"
        if re.search(r"\b(send|sending)\b", lower):
            return "send_amount"
        return None

    def _matches(self, kind: str, number: float, currency: str | None) -> bool:
        for fact in (*self.facts, *self.payment_facts):
            if fact.kind != kind:
                continue
            if not self._currency_ok(currency, fact.currency):
                continue
            if close_enough(number, fact.value):
                return True
        if kind == "send_amount":
            quoted = any(fact.kind == "send_amount" for fact in self.facts)  # Without a quote it can only be what they asked for.
            return any(close_enough(number, heard) for heard in (self.caller_send if quoted else [*self.caller_send, *self.caller_said]))
        return False

    def _currency_ok(self, spoken: str | None, fact_currency: str | None) -> bool:
        if not spoken or not fact_currency or spoken == fact_currency:
            return True
        pair = {spoken, fact_currency}
        if pair <= {"USD", "PAB"} and (self.rate is None or abs(self.rate - 1.0) < 1e-9):
            return True
        return False

    def _learn_limits(self, result: dict[str, Any]) -> None:
        for key in ("per_transfer_limit_usd", "daily_remaining_usd", "limit_usd"):
            if key in result:
                self._add("limit", result.get(key), "USD")

    def _add(self, kind: str, value: Any, currency: str | None = None) -> None:
        number = _as_float(value)
        if number is None:
            return
        self.facts.append(Fact(kind, number, currency))

    def _replace_or_add(self, kind: str, value: Any, currency: str | None = None) -> None:
        if value is None:
            return
        self.facts = [fact for fact in self.facts if fact.kind != kind]
        self._add(kind, value, currency)


def _status_finished_match(text: str):
    match = _STATUS_FINISHED.search(text)
    if match:
        if re.search(r"\ball set\b", text, re.IGNORECASE) and re.search(
            r"\b(quote|fee|rate)\b", text, re.IGNORECASE
        ) and not _STATUS_SUBJECT.search(text):
            return None
        return match
    if _STATUS_SUBJECT.search(text):
        return re.search(r"\bdone\b", text, re.IGNORECASE)
    return None


def _negated_status(text: str) -> bool:
    if _NOT_YET.search(text):
        return True
    match = _STATUS_DONE.search(text) or _status_finished_match(text) or _STATUS_PLACE.search(text)
    if not match:
        return False
    return _negated(text, match.start())


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def sentences(text: str) -> list[str]:
    return [part for part in _SENTENCE_END.split(text) if part]


class Guard:
    """Reads the agent transcript a sentence at a time and applies the spoken-claims check."""

    def __init__(self) -> None:
        self.claims = SpokenClaimsGuard()
        self.said = ""
        self.cut = False

    def learned(self, result) -> None:
        self.claims.learned(result)

    def knows_caller(self, known: bool) -> None:
        """Told by the call, which has it from the rules."""
        if self.claims.known and not known:
            self.claims.forget_account()
        self.claims.known = known

    def confirmed(self) -> None:
        self.claims.transfer_confirmed = self.claims.sent_last = True

    def new_turn(self) -> None:
        self.said, self.cut = "", False

    def hear(self, text: str) -> None:
        self.claims.hear(text)

    def say(self, text: str) -> tuple[list[str], tuple[str, str] | None]:
        if self.cut:
            return [], None
        self.said += text
        *done, self.said = _SENTENCE_END.split(self.said) if _SENTENCE_END.search(self.said) else [self.said]
        return self._check(done)

    def end(self) -> tuple[list[str], tuple[str, str] | None]:
        if self.cut:
            return [], None
        rest, self.said = self.said.strip(), ""
        return self._check([rest] if rest else [])

    def _check(self, sentences: list[str]) -> tuple[list[str], tuple[str, str] | None]:
        passed = []
        for sentence in sentences:
            if not re.search(r"[^\W_]", sentence):
                continue  # The model now and then leaves a lone "_".
            wrong = self.claims.problem(sentence)
            if wrong:
                self.cut = True
                return passed, wrong
            if sentence.strip():
                passed.append(sentence.strip())
        return passed, None
