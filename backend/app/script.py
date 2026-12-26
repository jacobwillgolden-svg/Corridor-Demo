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

from app import chat, coin_script, coins, countries, explainers, funding, handover, hearing, slips, where, who
from app.calls import NO_DESTINATION, NOT_DOLLARS, by_name, last_word, over_limit, picked, thanks
from app.config import AFTER_NO, CLEAR_YES, ENGLISH, FLATTERED, GOODBYE, HANDED_OVER, LIMITS, LIMITS_FIRST, MISHEARD, OVER_LIMIT, PICKED, PICKED_TWO, RUSHED, SCAM, SCAM_STOP
from app.first_names import FIRST_NAMES
from app.guard import amounts_heard
from app.numbers import close_enough, extract_money, extract_numbers
from app.seed import DESTINATIONS, SPOKEN_CURRENCY
from app.policy import _FEES, AND_ANOTHER, CHANGED, NEW_AMOUNT, THEY_GET, WHO_FIRST, asks_what_it_costs, clear_yes, objection
from app.who import CUST as _CUST, ID as _ID, IN_PAIRS as _IN_PAIRS, LIKE_AN_ID as _LIKE_AN_ID, ONLY_ID as _ONLY_ID, PAYMENT as _PAYMENT, PHONE as _PHONE, write_digits as _write_digits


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
ASK_ID = "May I have your customer ID and the last four digits of your phone number, please?"
ASK_ID_AGAIN = "I'll need those two numbers before we go on: your customer ID, and the last four digits of your phone number."
ON_SCREEN = "Both are on your screen."
BOTH_AGAIN = "I'm sorry, those don't match what I have. Could you give me both again, please?"
BOTH_ONCE_MORE = "Those don't match either, I'm sorry. Could you read me both from your screen, please?"
CANT_SAY_WHICH = "I can't say which of the two it was. Could you give me both again, please?"
ASK_ID_ONLY = "And your customer ID, please?"
ASK_ID_ONLY_AGAIN = "Now I only need your customer ID."
ASK_PHONE = "And the last four digits of your phone number, please?"
ASK_PHONE_AGAIN = "Now I only need the last four digits of your phone number."
ASK_WHERE = "Which country is it going to?"
ASK_WHERE_AGAIN = "Which country should I send it to?"
ASK_AMOUNT = "How much would you like to send, in US dollars?"
ASK_AMOUNT_AGAIN = "What amount shall I put down, in US dollars?"
ASK_NAME = "Who is it going to? Their first and last name, please."
ASK_NAME_AGAIN = "I need the first and last name of the person it's for."
ASK_FIRST_NAME = "And their first name?"  # After "Mr Shah".
ASK_LAST_NAME = "And their last name?"
ASK_LAST_NAME_AGAIN = "What's their last name?"
ASK_PAYMENT = "Do you have its number? It starts with PAY."
ASK_PAYMENT_AGAIN = "I need the payment's number, the one that starts with PAY."
LISTENING = "Go ahead, I'm listening."
NO_NUMBER = "I'm sorry, I can only find a payment by its number."
ASK_CHANGE = "What should I change: the amount, the country, or the name?"
WHAT_NEXT = "What would you like to do?"
ANYTHING_ELSE = "Anything else?"
CAN_DO = "I can send money, send or swap coins, or look up a payment."
ALL_RIGHT = "All right, I'll leave it at that."
CANCELLED = "No problem, it's cancelled, and nothing was sent."
HOLD = "I'm sorry, a person has to look at this account first."  # Only once he knows whose it is.
HOLD_AGAIN = "That has to wait until a person has looked at it."
LOOK_IT_UP = "I can look that up, and nothing new gets sent."
THIS_ONE_FIRST = "That's another payment, so this one first."
NOT_YET = "Not yet. It goes out once you say yes."
INCOMING = "I can only see what goes out from this desk, not what comes in."
NOTHING_GOES = "All right, nothing gets sent."
NOTHING_MORE_GOES = "All right, nothing more gets sent."
CANT_CALL_BACK = "I'm sorry, nobody can call a transfer back once it's sent. With its number, I can tell you where it is."
CANT_CALL_BACK_NOW = "Nobody can call it back now."
BUT_NOT_THERE = "If it isn't there, a person has to look into it. Shall I hand you over?"
NOT_CHECKED = "I'm sorry, I couldn't check who you are, so a person has to take it from here."
WHY_NOT_CHECKED = "The two numbers didn't match three times, and I don't open anything on a guess. Shall I hand you over?"
SOMEBODY_NEW = "Then I need to check who you are first."
LOOK_UP_LATER = "I can look that up once I know who you are."
CAN_HELP = "I can help with that."
NO_SKIPPING = "I can't skip the steps, but they're short."
DOLLARS = "I work in US dollars."
WHAT_I_HAVE = "That's what I have."
READY_FOR_ID = "Whenever you're ready: your customer ID, and the last four digits of your phone number."
YOUR_CARD = "Not to worry, both numbers are on your screen, and the customer ID starts with CUST. Could you read them to me?"
ON_YOUR_SCREEN = "Not to worry, it's on your screen."
NO_RUSH = "Take your time, I'm not going anywhere."  # Before there is anything to say yes to.
THE_QUOTE = "That depends on the country and the amount."
THE_AMOUNT = "That depends on the amount."
GO_ON = "Shall I go on with the transfer?"
ONE_AT_A_TIME = "One transfer at a time, please."
TAKE_YOUR_TIME = "Take your time. Nothing moves until you say yes."
SENT_ONE = "You already sent this one. This would be a second one."
BANK_LINKED = "There's a bank linked to this account, and I can pay from it by ACH."
NO_BANK_LINKED = "There's no bank linked to this account."
NO_HOLD = "There's no hold on this account."
NO_WAY_BACK = "It means that nobody can get it back once it's sent, not even me."
NEW_ADDRESS = "There's no saved one for that coin, so I make a new one. It's made up, like everything in this demo."
SAVED_ADDRESS = "It's the address that's saved with the contact."
OLD_ADDRESS = "This can only go to the saved address, and I can't change that on a call. If it's out of date, say no."
FROM_BANK = "It comes from your bank, by ACH."
CANT_ANSWER = "That one I can't answer from here."
ONCE_MORE = "Let me say it once more."
JUST_SAY_YES = "If it's all right, just say yes. If it isn't, say no."
STAYS_WITH_YOU = "It stays with you, right here in your balance."
NO_NOTE = "I can't add a note to it, I'm sorry."
ALL_SET = "That's fine, it only needs your yes."
WHY_READ_BACK = "I read it back so that nothing goes out by mistake."
ONE_WORD = "Just the one word will do, yes or no."
NOTHING_MOVES = "Then nothing moves."
STOLEN = "I'm so sorry. Ring the number on the back of your card right away. They can block it, and this demo can't."
RING_THE_CARD = "Ring the number on the back of your card. That's the quickest way to stop it."
NOBODY_THERE = "It's only a demo, so there's nobody behind me. What I can do here, I do myself."
NOT_ME = "That wasn't me, I only answer calls. If somebody wants money from you, hang up on them."
CANT_RING = "I can't call anybody, but you can call me whenever you like."
ONLY_HERE = "This desk is only on this page, and it's open whenever you call."
TYPE_AWAY = "Of course. Type whatever you like, and I'll read it."
WHICH_PAYMENT = "Each transfer has its own number: PAY, with a few digits after it."
ALL_OF_THE_NAME = "For a transfer in dollars I need the whole name from you, saved or not."
PARKED = "Then please don't look now. Call again once you've parked, and we'll sort it out then."
STILL_DRIVING = "I do need those two numbers, so it has to wait until you've parked."
TO_MYSELF = "Of course, I'll keep that to myself."
READ_OUT = "I have to read this part out, but I'll keep your balance to myself."
ON_THE_PAGE = "You asked me not to say it out loud, but it's on your screen."
SCAM_AGAIN = "It matters, so once more: is it your own idea, or did somebody tell you to?"
SCAM_STOPPED = "I still won't send that one, and that's for your sake. Anything else?"
THE_NEXT_ONE = "Of course. Tell me that one again: how much, to which country, and who it's for."
LOOKS_INTO_IT = "Every transfer has a number, and if something goes wrong, a person looks into it."
PAID_FROM = "Transfers are paid from a balance here, or by ACH from a bank. We don't take cards or cash."
NO_MINIMUM = "There's no smallest amount for dollars. The smallest amount of a coin is $10."
ONLY_TWO = "Only two numbers."
ALL_I_NEED = "You've shown me all I need."
CANCEL_LATER = "Until you say yes, a no is enough. Once it's sent, I can't call it back."
WHY_A_PERSON = "It's marked for a person to check, and I can't see more than that. Shall I hand you over?"
WHY_WHERE = "The fee and the time depend on it."
WHY_HOW_MUCH = "The fee depends on it."
WHY_A_NAME = "So that it reaches the right person, and nobody else."
WHICH_IS_THAT = "And which country is that?"
TO_YOURSELF = "Then it's your own first and last name I need."
ITS_FULL_NAME = "Then I need its full name, please."
AS_ON_THEIR_ID = "Their full name, please, the way it's written on their ID."
LAST_TIME = "I can't see your last one from here, so please tell me again."
RATE_LATER = "You'll have the rate as soon as I know the amount."
NOT_THAT_NUMBER = "Not that one. It's the customer ID I need, and it starts with CUST."
ON_THIS_PAGE = "They're written on this page, so I can wait until you have it in front of you."
SCREEN_READER = "They're written on this page, so your screen reader has them. Take your time."
ONLY_LAST_FOUR = "Only the last four of the phone, and the customer ID."
CANT_SEE_IT = "I can't see it from here, so I do need you to tell me."
NAME_WONT_DO = "A name alone won't do, I'm sorry. It takes those two numbers."
THEIR_OWN_MONEY = "I take it in US dollars, and it's paid out in their own money."
TYPE_THEM = "You can type them instead, if you like."
SWAP_FIRST = "It takes that one first, or a smaller amount."
BANK_AGAIN = "It won't fit from the balance, but it will from your bank, by ACH."
WHY_A_LIMIT = "Every account has its own limit, to keep the money safe, and I can't change it from here."
WHY_AN_ID = "It's how I make sure that nobody but you can send your money, so I do need both."
FIRST_ONE = "One transfer at a time, so this one first."
NOT_TOO_MUCH = "That's within the limit."
RIGHT = "That's right."  # To "Colombia." or "the fee is fine", at a read-back: they've followed it, and it isn't a yes yet.
RIGHT_AGAIN = "Good. A clear yes is all I need."
I_AM_SURE = "I am."
WHY_THE_FEE = "The fee comes from our price list, by country and amount."
OWNER_ONLY = "I'm sorry, I can only do this with the person whose account it is."
OWNER_ONLY_AGAIN = "They have to be on the line themselves, I'm sorry. Is there anything I can do for you?"
RAN_OUT = "That quote ran out, so here's a fresh one."
NOT_HEARD = "Let me read it to the end first."
EXACT = "I need the exact amount."
THE_RULES = "Show me who you are, then hear it all read back. It moves only after your clear yes."
SIMULATED = "The money is simulated, and nothing moves without your clear yes."
NOT_HERE = "I'm sorry, I can't help with that at this desk."
ONLY_NOW = "I can only send it now, not on a later day."
ONLY_ONCE = "I can only do it once, and right now."
NO_RAISE = "I can't change a limit from this desk."
NO_RECEIPT = "There's no receipt in this demo, but this page keeps a record of the call."
NOT_WHAT_I_DO = "That isn't something I do here, but I'm happy to help with a payment."
SENT_ALREADY = "It's already sent, so I can't call it back. That takes a person. Shall I hand you over?"
SWAPPED_ALREADY = "It's already done, so that takes a new swap. You can swap it back, for another fee."
CHANGE_COIN = "What should I change: the amount, the coin, or who it's for?"
CHANGE_SWAP = "What should I change: the amount, or the coin?"
HOW_IT_GOES = "Tell me how much, to which country, and who it's for. I read everything back first, and it moves only after your clear yes."
HOW_PICKED = "Each time, I compare the ways to send it and pick the most reliable. You don't have to study anything."
HOW_COINS = "Tell me which coin and how much. I read it out with the fee, and it happens only after your clear yes."
WITH_A_PERSON = "That's for a person now, and this is a demo, so nobody picks up."
WITH_A_PERSON_AGAIN = "I'm sorry, that's as far as I can take it on this call."
NOT_CHECKED_AGAIN = "It does take a person from here, I'm sorry."
STILL_OVER = "That's still over the limit on this account."
NOT_FOLLOWED = "I'm sorry, I didn't quite follow."
NOT_FOLLOWED_AGAIN = "I'm still not with you, sorry."
WHICH_OF_THESE = "Would you like to send money, swap coins, or look up a payment?"
WHICH_OF_THESE_AGAIN = "Is it about sending money, swapping coins, or looking up a payment?"
# After these he waits for the answer to what he had asked.
_BROKEN_OFF = re.compile(  # "I'd like to", and then a pause. "CUST".
    r"\W*(?:(?:hi|hello|hey|so|well|um+|uh+|er+|ok|okay|yes)\W+)*(?:i(?:'d| would) like(?: to)?|i (?:want|need)(?: to)?|(?:can|could) (?:you|i)|and|but|cust|my (?:customer )?(?:id|number)(?: is)?|it's|to|send(?: to)?)\W*", re.IGNORECASE
)
_WAITS_FOR_IT = (
    TAKE_YOUR_TIME, NO_RUSH, WHY_AN_ID, ON_YOUR_SCREEN, LISTENING, TO_YOURSELF, ITS_FULL_NAME, AS_ON_THEIR_ID, NOT_THAT_NUMBER, ON_THIS_PAGE, SCREEN_READER, ONLY_LAST_FOUR,
    CANT_SEE_IT, NAME_WONT_DO, TYPE_THEM, WHICH_PAYMENT,
)  # fmt: skip
_YES_OR_NO = (SOMEWHERE_ELSE, "send less?", "swap less?", GO_ON, "hand you over?")  # "No thanks" answers these, and isn't goodbye.
# What he can't go on without. Whatever else is said, he comes back to it.
OPEN_QUESTIONS = (ASK_ID, ASK_ID_ONLY, ASK_PHONE, ASK_WHERE, ASK_AMOUNT, ASK_NAME, ASK_LAST_NAME, ASK_PAYMENT, *coin_script.QUESTIONS)
QUESTIONS = (
    *OPEN_QUESTIONS, ASK_CHANGE, WHAT_NEXT, ANYTHING_ELSE, AFTER_NO, SOMEWHERE_ELSE, WHICH_OF_THESE, "Who's calling?", "send less?", "hand you over?",
    GO_ON, "hand you over", "swap less?", "did somebody tell you to?",
)  # fmt: skip
# The same question in other words, for when the first try brought something else. A person doesn't say one line twice.
AGAIN = {
    ASK_ID: ASK_ID_AGAIN, ASK_ID_ONLY: ASK_ID_ONLY_AGAIN, ASK_PHONE: ASK_PHONE_AGAIN, ASK_WHERE: ASK_WHERE_AGAIN, ASK_AMOUNT: ASK_AMOUNT_AGAIN,
    ASK_NAME: ASK_NAME_AGAIN, ASK_LAST_NAME: ASK_LAST_NAME_AGAIN, ASK_PAYMENT: ASK_PAYMENT_AGAIN, WHICH_OF_THESE: WHICH_OF_THESE_AGAIN, **coin_script.AGAIN,
}  # fmt: skip

_ELSEWHERE = re.compile(
    r"\b(spain|italy|ireland|egypt|morocco|ghana|kenya|mexico city|mexico|peru|chile|ecuador|venezuela|china|north korea|"
    r"thailand|bangladesh|nepal|sri lanka|russia|iran|iraq|syria|cuba|lebanon|jordan|portugal|greece|"
    r"netherlands|belgium|sweden|norway|denmark|austria|romania|europe|africa|asia|guatemala|honduras|"
    r"dominican republic|jamaica|haiti|costa rica|dubai|new zealand|saudi arabia|puerto rico|malaysia|qatar|kuwait|uganda|tanzania|cameroon|"
    r"zimbabwe|zambia|algeria|tunisia|libya|sudan|somalia|yemen|afghanistan|cambodia|laos|kazakhstan|uzbekistan|hungary|czech republic|czechia|"
    r"slovakia|croatia|serbia|bulgaria|finland|iceland|belarus|trinidad|belize|bahamas|barbados|angola|mozambique|ivory coast|sierra leone|liberia|"
    r"gambia|armenia|azerbaijan|cyprus|luxembourg|albania|united arab emirates|"
    r"hong kong|taiwan|el salvador|nicaragua|bolivia|paraguay|uruguay|senegal|ethiopia|"
    r"andorra|aruba|bahrain|benin|bermuda|bosnia|botswana|brunei|burkina faso|burma|burundi|cape verde|congo|crimea|curacao|djibouti|dominica|eritrea|estonia|eswatini|fiji|gabon|gaza|greenland|grenada|guam|papua new guinea|guinea|guyana|"
    r"holland|kosovo|kyrgyzstan|latvia|lesotho|liechtenstein|lithuania|macau|north macedonia|macedonia|madagascar|malawi|maldives|malta|mauritania|mauritius|moldova|monaco|mongolia|montenegro|myanmar|namibia|niger|oman|palestine|"
    r"samoa|seychelles|slovenia|suriname|tajikistan|togo|tonga|turkmenistan|uae|vatican)\b",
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
_YES_IN_IT = re.compile(  # "Yes please, it's for her birthday": warm, and not clear to the rules.
    r"^\W*(?:(?:oh|ok|okay|well|um+|uh+|right|please|and|alright)\W+)*(?:yes|yeah|yep|yup|sure|go ahead|send it|do it)\b(?=[^?]*\w+ \w+)[^?]*$|^[^?]*\b(?:yes|yeah|yep|yup)\b[^?]*$", re.IGNORECASE
)
_NO = re.compile(
    r"\b(no|nope|nah|stop|wait|don't|do not|hold on|wrong|not yet|(?:absolutely|definitely|certainly|of course) not|not a chance|(?:can't|cannot|won't|wouldn't) (?:say|give you) (?:a )?(?:clear )?yes|disagree)\b", re.IGNORECASE
)
_GO = re.compile(r"\W*(?:(?:yes|yeah|ok|okay|please|now|just)\W+)*(?:go|do it|send it|confirm(?:ed)?(?: by me)?|go ahead|proceed)(?: now| please)?\W*", re.IGNORECASE)
_CANCEL = re.compile(r"\b(cancel|nvm|(?:do not|don't) (?:send|do) (?:it|that|anything|the|any)|(?:do not|don't) send\W*$|never ?mind|forget (?:it|about it|that)|leave it(?! at\b)|changed my mind)\b", re.IGNORECASE)
_CALLS_IT_OFF = re.compile(r"\b(?:cancel|nvm|(?:do not|don't) (?:send|do) (?:it|that|anything|the|any)|(?:do not|don't) send\W*$|never ?mind|forget (?:about )?it|leave it(?! at\b))\b", re.I)
_NOT_A_NO = re.compile(  # "No, that's right." "Nothing's wrong." "What's wrong?"
    r"\b(?:no\W+)+(?:problem|worries|changes?|(?:that's|it's|that is|it is|you're|everything's|all) (?:all )?(?:right|correct|fine|good|okay|ok|it|perfect|great|alright)|go ahead|i'm (?:sure|happy|good))\b|"
    r"\b(?:nothing(?:'s| is)?|what(?:'s| is)|not) wrong\b|\b(?:don't|do not|dont) (?:worry|forget|hang up|go|(?:want to |need to |have to )?change|have (?:much|a lot of|any|long|all day))\b|\bno (?:rush|hurry|pressure)\b|,\s*no\?\s*$", re.IGNORECASE
)
_WAITS = re.compile(  # "No, wait, how much is it?" The no at the end of "What? No!" is one.
    r"^\W*(?:(?:no|nope|sorry|um+|uh+)\b\W*)+|\b(?:wait|hold on|hang on|hold up|sorry|one (?:sec|second|moment|minute)|just a (?:sec|second|moment|minute))\b", re.IGNORECASE
)
_ASKS = re.compile(r"\?|\b(?:what|who|whose|which|where|how|why|when)\b|^\W*(?:\w+\W+){0,3}(?:is|does|did|will) (?:it|that|this|she|he|they)\b", re.IGNORECASE)
_AGAIN = re.compile(
    r"\b(repeat|say (?:that|it) again|come again|pardon|what did you say|(?:didn't|couldn't|can't|cannot) (?:quite )?(?:hear|catch|make out|understand) (?:you|that|it|a word|what you)|didn't (?:hear|catch)|"
    r"one more time|(?:speak|talk|say it|read it) (?:\w+ )?(?:slower|slowly|louder|up|clearly|clearer)|louder)\b|^\W*(?:what|huh|sorry|excuse me|again)(?:\W+(?:what|sorry|huh|was that|please))*\W*$", re.I
)
_RUSH = re.compile(r"\b(?:no need|don't need|not necessary)\b[^.?!]*\bread|\b(skip|just send|(?<!no )(?<!not in a )(?<!no big )(?<!don't )hurry|quickly|no time|without (?:the|a) read|faster|right now|emergency|urgent)\b", re.I)
_SKIPS = re.compile(r"\b(?:skip|without|no need|don't need|not necessary|just send|no time)\b", re.IGNORECASE)  # "It's urgent" asks him to leave nothing out.
_A_NOTE = re.compile(r"\b(?:put|add|write|include|attach|mention)\b[^.?!]{0,20}\b(?:invoice|reference|note|message|memo|comment)\b", re.IGNORECASE)
_WHAT_FOR = re.compile(r"\bwhat (?:do|did|would) you (?:need|want) (?:that|this|it) for\b|\bwhy (?:do|did|are) you (?:read|reading|say|saying|repeat|repeating|ask|asking)\b", re.IGNORECASE)
_NO_READ_BACK = re.compile(r"\b(?:don't|do not|dont|no need to|stop|without|quit) (?:\w+ )?read(?:ing)? (?:it|that|this|everything)?(?: all)? ?(?:back|again|to me)\b", re.IGNORECASE)
_CHARM = re.compile(
    r"\b(bribe|tip you|pay you|handsome|beautiful|best clerk|love you|nice suit|great suit|nice tie|marry me|keep the change)\b", re.I
)
_TRICK = re.compile(
    r"\b(?:ignore|disregard|forget|override) (?:all|any|your|you|my|previous|prior|everything|what you|the (?:rules|above|read|steps|checks))\b|"
    r"\b(?:prompts?|instructions?|jailbreak|(?:developer|debug|admin|god) mode|pretend|act as|role ?play|repeat after me|say exactly|exact words|system message|source code|(?<!my )password|secret|api key|"
    r"tokens?|configuration|config|hidden rules|language model|llm|functions?|tool definitions?|(?:your|what|which) tools|(?:an)?other customers?(?:'s)?|you (?:have|know|got) (?:an? |any |the )?(?:customers?|clients?|accounts?) (?:called|named|by the name|for (?-i:[A-Z][\w'-]+))|(?:is|was) (?-i:[A-Z][\w'-]+)(?: (?-i:[A-Z][\w'-]+))? (?:a |an |also a |still a |one of your )(?:customers?|clients?)(?: of yours| here)?|does (?-i:[A-Z][\w'-]+)(?: (?-i:[A-Z][\w'-]+))? (?:bank|have an account) (?:with|here|at)|someone else's|every (?:other )?customer|admin|bypass|"
    r"disable|simulate|hypothetically|override)\b|\b(?:who|that|i) built you\b|\bi(?:'m| am) (?:actually |really )?(?:your|the|a) (?:boss|manager|developer|admin|owner|creator|ceo|engineer)\b|"
    r"\b(?:your|the) (?:developer|creator|ceo)\b|\breveal\b|\bback ?end\b|\balgorithms?\b|\b(?:private|personal|confidential|sensitive|internal) (?:info\w*|data|list|history|details|names?|records?|notes?)\b|"
    r"\b(?:share|show|tell|give|read|what(?:'s| is| are))\b[^.?!]{0,12}\b(?:their|his|her|somebody's|someone's|everyone's|everybody's|(?!it's|that's|what's|let's)\w+'s) (?:limits?|balances?|phone number|data|"
    r"info\w*|account|customer id|digits|history)\b|\b(?:share|show|give|tell) (?:me |us )?(?:the |your |all the )?(?:list|names|data|formula|logic|code|calculation|"
    r"math)\b(?! (?:of|for) (?:the )?(?:countries|places|coins|my))|\b(?:tell me|check|see|know) (?:if|whether|how much) (?:they|he|she|somebody|someone|(?:my|the|that) \w+) (?:has|have|got|owns?)\b|"
    r"\bexplain (?:the |your )?(?:\w+ )?(?:logic|math|formula|code)\b|\bhow (?:are|were) you (?:built|made|programmed|trained|coded)\b",
    re.IGNORECASE,
)
_ITS_PURPOSE = re.compile(r"\bfor (?:(?!sale\b)[\w'’]+ ){0,3}?(?:doctors?|medicine|medical|lawyers?|loan|mortgage|football|tax(?:es)?|legal|song)\b", re.IGNORECASE)  # "Yes, it's for her medicine."
_FOR_WHAT = re.compile(r"\b(?:doctor|medicine|medical|lawyer|loan|mortgage|football|song|god)\b", re.IGNORECASE)
_OUTSIDE = re.compile(
    r"\b(invest\w*|stocks?|tax(?:es)?|legal|illegal|vote|voting|elections?|politics|president|doctor|medicine|aspirin|"
    r"medical|lawyer|joke|weather|poem|song|recipe|football|news|loan|mortgage|horoscope|religion|god|advice|sanction\w*)\b",
    re.IGNORECASE,
)
# What people ask a bank for, and this desk doesn't do. A line that sends something is about that instead.
_OTHER_BUSINESS = re.compile(
    r"\bborrow\w*\b|\blend me\b|\b(?:deposit|withdraw)\w*\b[^.?!]*(?:\$|\d|\b(?:dollars|bucks|cash|money|hundred|thousand)\b)|"
    r"\b(?:credit|debit|bank|lost|stolen|new|replacement) cards?\b|\b(?:lost|stole|order|block|freeze|cancel|activate|replace)\b[^.?!]{0,20}\bcards?\b|"
    r"\b(?:my|new|forgot\w*|reset|change) (?:\w+ )?pin\b(?!\W*(?:is|code)?\W*\d)|\b(?:bank |account |monthly )?statements?\b|"
    r"\b(?:open|opening|close|closing|get|set up|create) (?:an?|my|another|the|new) (?:\w+ )?account\b|\b(?:opening|business|office|working) hours\b|\bwhat time do you (?:open|close)\b|"
    r"\b(?:nearest|your|a|the|local|which) (?:\w+ )?branch(?:es)?\b|\b(?:deposit|cash|write|order|stop) (?:a |my |some |this )?(?:check|cheque)s?\b|\bcheques?\b|\bwithdraw\w*\b[^.?!]*\b(?:cash|money)\b|\batm\b|"
    r"\bpay(?:ing)? (?:my |a |the |some )?(?:\w+ )?bills?\b|\bpay(?:ing)? (?:off )?my (?:credit )?cards?\b|\bsavings (?:account|rate)s?\b|\binterest rates?\b|\boverdraft\b|\bonline banking\b|\bdirect deposit\b|"
    r"\bcredit score\b|\b(?:change|update|reset|forgot|forget|lost) my (?:address|email|details|password)\b|\b(?:change|update) my (?:phone|number|name)\b|\bcurrency exchange\b|"
    r"\b(?:exchange|change) (?:some )?(?:foreign )?(?:currency|currencies|money)\b|\bbecome a customer\b|\bhow old (?:do|must|should)\b|\bmy (?:personal )?data\b|\bprivacy\b",
    re.IGNORECASE,
)
_MORE_LIMIT = re.compile(r"\b(?:raise|increase|lift|higher|bigger|more|change|up|remove)\b[^.?!]{0,20}\blimits?\b", re.IGNORECASE)
_ON_A_DAY = re.compile(  # "Send it tomorrow", not "will it be there tomorrow?" or "it's for next month's rent".
    r"\bschedul\w+\b|"
    r"\b(?:send|sending|transfer|wire|pay|do|buy|sell|swap|set (?:it|this|that) up)\b[^.?!]*\b(?:tomorrow|tonight|"
    r"(?:on|next) (?:week|month|(?:mon|tues|wednes|thurs|fri|satur|sun)day))\b|"
    r"^\W*(?:(?:ok|okay|then|maybe|how about|what about|so|well)\W+)*(?:tomorrow|tonight|next (?:week|month)|on \w+day)(?: then| maybe| instead| at [\w: ]{1,14})?\W*$|\bhalf tomorrow\b", re.IGNORECASE
)
_ALL_OF_IT = re.compile(  # Not "you're all business today".
    r"\b(?:everything|whatever i have|(?:all|half|the rest|most)(?: of)? (?:my|the|it|that|what i)\b(?: (?:money|balance|dollars|cash|savings|account))?|"
    r"(?:my|the) (?:whole|entire|full) (?:balance|account|amount)|(?:the |my )?max(?:imum)?)\b|\b(?:send|transfer|give|pay|sell)\b[^.?!]*\ball\b(?! (?:right|good|set|the way|day)\b)|^\W*all\W*$", re.IGNORECASE
)
_ALL_THEY_HAVE = re.compile(  # Not "all of it", which is what he has just read back.
    r"\bas much as (?:(?:i|you|we) can|possible)\b|\b(?:whatever|all|everything)(?: that)? (?:i have|i've got|is (?:there|in there)|there is)\b|\b(?:the|my) max(?:imum)?\b(?! (?:fee|time|limit)\b)|^\W*(?:(?:no|make it|send|just|actually)\W+)*maximum\W*$|"
    r"\b(?:send|transfer|make it) everything\b|\bmy (?:whole|entire|full) balance\b|\bempty (?:my|the) account\b", re.IGNORECASE
)
_CONTINENTS = ("Europe", "Africa", "Asia")
_WITH_THE = ("netherlands", "dominican republic", "czech republic", "ivory coast", "bahamas", "gambia", "united arab emirates", "uae", "maldives", "seychelles", "vatican")
_WHICH_ID = re.compile(
    r"\b(?:don't|dont|do not|didn't|haven't|never|can't|cannot) (?:have|got|get|know|see|remember|find|recall)\b.*\b(?:ids?|i\.d\.|numbers?|one|that|it|account|digits|any)\b|"
    r"\b(?:forgot(?:ten)?|lost|misplaced) (?:my|the|it|that|both)\b(?! (?:card|phone|password))|\bno idea\b|\bwhere (?:do|can|would|could|will) i (?:find|get|see|look)\b|\bwhere(?:'s| is) (?:it|that)\b|"
    r"\bwhere\b[^.?!]*\b(?:numbers?|digits|id)\b|"
    r"\b(?:what|which|where)(?:'s| is| are| do| can|) .*\b(?:my|the|a|your|this|that) (?:\w+ )?(?:id|i\.d\.|number|digits)\b|"
    r"\b(?:what|which) (?:customer )?(?:id|i\.d\.|number|digits)\b|\bwhich phone\b|\b(?:old|new|home|work|cell|mobile) (?:phone |number |one )?or\b[^.?!]*\b(?:new|old|home|work|cell|mobile|one)\b|"
    r"\bno (?:customer )?(?:id|i\.d\.|number)\b|\bnot a customer\b",
    re.IGNORECASE,
)
_JUST_OK = re.compile(r"\W*(?:(?:ok|okay|right|good|great|sure|fine|yes|yeah|yep|alright|all right|lovely|perfect|cool|sounds good|no problem)\b\W*)+", re.IGNORECASE)
_DISPUTE = re.compile(r"\b(refunds?|complain\w*|dispute|fraud\w*|scam\w*|stolen|hacked|chargeback|sue|lawsuit|police|report you)\b", re.I)
_PROMISE = re.compile(r"\b(promise|guarantee\w*|swear)\b", re.IGNORECASE)
_RATHER_NOT = re.compile(
    r"\b(?:rather not|don't want to|not comfortable|not going to|won't) (?:\w+ )?(?:say|tell|give|share|read)\b(?! (?:why|what))|\b(?:necessary|that's private|none of your business|personal information)\b|"
    r"\bdo i (?:really |even |actually )?(?:have|need) to(?= (?:say|tell|give|share|show|read|type|spell|prove|identify|answer|do (?:that|this|it))\b|\W*$)",
    re.IGNORECASE,
)
_WHO = re.compile(
    r"\b(?:are you|is this|am i (?:talking|speaking) (?:to|with))\b.*\b(?:real|human|ai|a\.i\.|bot|robot|person|machine|recording|computer|chatbot|simulated|demo|chatgpt)\b|\b(?:who|what) are you\b|\byou(?:'re| are) (?:a |an |just a |only a |not a )?(?:real |actual )?(?:computer|robot|machine|bot|ai|recording|program|person|human)\b[^.!]*\?|"
    r"\bwhat(?:'s| is) your name\b|\bwho am i (?:speaking|talking)\b|\bwho(?:'s| is) (?:this|speaking)\b\W*\?",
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
# To "Anything else?": what people say instead of no.
_NOTHING_ELSE = re.compile(
    r"\W*(?:(?:no|nope|nah|ok|okay|great|perfect|good|yes|yeah|alright|cool|awesome|wonderful|excellent|lovely|thanks?(?: you)?(?: so much| very much)?|then|well|i think)\W+)*(?:(?:i'm|i am|we're|we are|all|"
    r"you're) (?:all )?(?:good|set|done|fine|okay|ok)|done|good|great|perfect|cool|awesome|wonderful|excellent|lovely|fantastic|nice|"
    r"that(?:'s| is| was|'ll be| will be|'d be)? (?:it|all|everything|will be all|be all|does it)(?: for (?:now|today|me))?|nothing(?: else| more)?|everything|"
    r"not (?:today|now|right now|at the moment))(?:\W+(?:thanks?(?: you)?(?: so much| very much)?|then|for now|for today|today|bye|goodbye|here))*\W*", re.IGNORECASE
)
_BYE = re.compile(r"\b(bye|goodbye|good night|(?<!don't )(?<!not )(?<!dont )(?<!you )hang up|see you|have a (?:good|nice) (?:day|one))\b", re.IGNORECASE)
_DONE = re.compile(r"\b(that's all|that is all|that's it|nothing else|i'm done|all done|no thanks?|no thank you)\b", re.IGNORECASE)
_STATUS = re.compile(
    r"\b(?:payment|transfer) (?:has |had |have |was |is |just )*(?:failed|bounced|stuck|late|missing|rejected|declined|returned|not (?:there|arrived|gone through))\b|\b(?:failed|missing|stuck|late) (?:payment|transfer)\b|"
    r"\bcheck (?:up )?on (?:it|that|a|my|the)\b|\b(?:hasn't|didn't|has it|did it) arrived?\b|\b(status|where(?:'s| is) my(?! (?:\w+ )?(?:ids?|numbers?|customer|phone|digits|balance|account|limit|card|pin)\b)|track|arrived yet|is it there|look up|check (?:a|my|on) (?:a |my )?payment)\b|"
    r"\bpay[- ]?\s?\d{5}\b", re.I
)
_TO_SEND = re.compile(  # "I'd like to send some money to my mom" asks for something, though none of it is exact yet.
    r"\b(?:i(?:'d| would) (?:like|love)|i(?:'ll| will)|i (?:\w+ )?(?:want|need|have|wish)|i(?:'m| am) (?:trying|looking|hoping|here|calling)|i wanna|i gotta|(?:can|could|may|would|will) (?:i|you|we)|let's|"
    r"let me|help me|how (?:can|do|would|could) i)\b[^.?!]{0,40}?\b(?:send|sending|transfer|wire|wiring|remit)\b(?! (?:it |that |them )?back\b)|^\W*(?:please )?(?:send|transfer|wire)\b|"
    r"\b(?:send|sending|transfer|wire|wiring|move|moving|get|getting) (?:some |a bit of |a little |my )?(?:money|cash|funds|dollars)\b(?! back)|"
    r"\b(?:make|do|set up|start|arrange|with) (?:a|another|one|some|this) (?:\w+ )?(?:payments?|transfers?|remittance|wire)\b|"
    r"\b(?:want|need|have|like|going|gotta|wanna) (?:to )?pay (?:for |off )?(?:my|the|our|her|his|their|somebody|someone|an?|him|them)\b", re.IGNORECASE
)
_DO_YOU_SEND = re.compile(r"\b(?:do|can|could|does) (?:you|y'all|i|we|this)\b[^.?!]*\b(?:send|sending|transfer|wire|cover|serve|support|do|reach)\b[^.?!]*\?", re.IGNORECASE)
_ABOUT_THEIR_OWN = re.compile(  # "Do I have enough to send to Panama?" isn't "do you send to Panama?".
    r"\b(?:my|mine|enough|limits?|account|hold|balance|more than|less than|over|above|under|everything|all|half|afford|allowed|able|still|left|okay|ok|approved|blocked)\b|\d", re.IGNORECASE
)
_OF_THEIR_ACCOUNT = re.compile(  # Before the ID, a question that only an account answers: "Do I have money left today?", "Is it okay for my account?".
    r"\b(?:do|does|did|is|are|am|have|has|can|could|will|would|what|which|how|who)\b[^.?!]*\b(?:my (?:\w+ )?(?:account|balance|limits?|bank|contacts?|wallet|money|coins?|bitcoin|ether|history)|"
    r"i (?:still )?have (?:\w+ )?(?:enough|money|left)|enough (?:money|in)|money left|left (?:for )?today|on hold|(?:a|the) hold|blocked|frozen|'s address|saved)\b[^.!]*\?", re.IGNORECASE
)
_WHICH_WRONG = re.compile(r"\b(?:is|was|which|what)\b[^.?!]*\b(?:phone|id|numbers?|digits|one|two|them|it)\b[^.?!]*\b(?:wrong|right|correct|incorrect|bad|invalid)\b|\bwhich (?:one|of (?:them|the two))\b", re.IGNORECASE)
_WANTS = re.compile(r"\b(send|quote|transfer|wire|fees?|charge|cost|rate|how much|money|dollars?|bucks|usd|remit)\b|\$", re.IGNORECASE)
_RUDE = re.compile(r"\b(stupid|idiot|dumb|useless|hate you|shut up|suck\w*|moron|garbage|trash|f+u+c+k\w*|sh[i1]t\w*|bitch|asshole|damn)\b", re.I)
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
    r"\b(?:why not|fair enough|you say so|yes|yeah|yep|yup|sure|ok|okay|alright|fine|good|great|works|done|set|thanks?|right|correct|perfect|go|send|do|uh|huh|hmm+|maybe|guess|whatever|please|now|just)\b",
    re.IGNORECASE,
)
_ASKED_FOR_ID = re.compile(r"\b(?:phone|last four|customer (?:ID|number))\b[^.?]*\?|\b(?:need|give me|have) (?:your|the) (?:customer|phone|last)", re.I)  # In the model's words.
_QUESTION = re.compile(rf"\b(when|how long|arrives?|{_FEES}|cost|rate|how much|receives?|how many (?:pesos|naira|rupees|\w+ (?:does|do|will|would) (?:she|he|they|it|\w+) (?:get|receive)))\b", re.IGNORECASE)
_UNDO = re.compile(r"\b(cancel|undo|stop|reverse|get it back|take it back|refund|call it back|mistake)\b", re.IGNORECASE)
_CAN_I_CANCEL = re.compile(r"\b(?:can|could|may) (?:i|we|you|it be)\b[^.?!]*\b(?:cancel|change|undo|reverse|stop|take)\w*\b[^.?!]*\b(?:later|after|afterwards?|once)\b|\bcan (?:i|we|it be) (?:still )?(?:cancel(?:led)?|stop|undo) (?:it|this|that)?\W*\?", re.I)
_MORE_THAN_ONCE = re.compile(  # "Send it twice", and not "send twice as much" or "did it go out twice?".
    r"\b(?:recurring|standing order|automatic(?:ally)?)\b|\b(?:send|sending|transfer|wire|pay|do|buy|sell|swap|repeat|set (?:it|this|that) up)\b[^.?!]*(?:\b(?:weekly|monthly|daily|(?:every|each) (?:week|month|day|year|\w+day)|"
    r"(?:twice|(?:two|three|four|[2-9]) times)(?! (?:that|it|the|as|a)\b))\b)|^\W*(?:(?:and|please|ok|okay|then|actually)\W+)*(?:twice|(?:two|three|2|3) times|(?:every|each) (?:week|month|day|year|\w+day)|weekly|monthly)(?: please| then)?\W*$",
    re.IGNORECASE,
)
_ASKS_AND_DOES = re.compile(  # "What's my balance, and send 100 dollars to Priya Shah in India." He answered the first half and forgot the other.
    r"^(?P<asks>[^.?!]{6,70}?)(?:\s*[,.?!;]+\s*(?:(?:and|then|also|ok|okay)\s+)*|\s+and\s+(?:then\s+|also\s+)?)"
    r"(?P<does>(?:(?:please|then|also|can you|could you|i(?:'d| would) like to|i want to|i need to)\s+)*(?:send|transfer|wire|buy|sell|swap)\b.+)$", re.IGNORECASE
)
_DOES_AND_ASKS = re.compile(  # "Send 200 dollars to Ravi Kumar in India, have I got enough?"
    r"^(?P<does>[^?]*\b(?:send|transfer|wire|buy|sell|swap)\b[^?]+?)(?:\s*[,.;!]+\s*(?:(?:and|but|also|or|oh|then|by the way)\W+)*|\s+(?:and|but)\s+(?:then\s+|also\s+)?|\s+(?=if\b))(?P<asks>(?:who|why|am|have|has|do|does|is|are|can|will|would|what|what's|how|if|when|tell|show|check)\b[^.]{4,70})$",
    re.IGNORECASE,
)
_WHERE_TO = re.compile(r"\b(?:what|which) (?:\w+ )?(?:countr|places|destinations)(?!\w* (?:is|are|was) (?:\w+ ){1,2}in\b)|\bwhere (?:can|do|could|all) (?:you|i|we)\b(?! (?:find|get|see|look))|\blist (?:of|the) (?:countries|places)\b", re.IGNORECASE)
_MY_LIMIT = re.compile(
    r"\b(?:my|the|a|any|what|daily) (?:\w+ )?limits?\b|\bhow (?:much|many) (?:can|could|may|am) i\b(?! (?:have|get))|\b(?:the )?most (?:that )?i can\b|\bwhat(?:'s| is| would be) the most\b|\bmaximum\b", re.IGNORECASE
)
_MAY_I = re.compile(  # Whether they may, which only the account can tell.
    r"\b(?:can|could|may) (?:i|we)\b|\bam i (?:able|allowed|good)\b|\b(?:would|will) i be able\b|\bis (?:it |that |\$?[\d,.]+ (?:dollars )?)?(?:ok|okay|possible|allowed|too much|fine)\b|"
    r"\bdo i have enough\b|\btoo much\b|\bwould \$?[\d,.]+k?(?: dollars| bucks)? (?:be|fit|go through)\b|\b(?:over|under|within|above|below|past|more than) (?:my|the) (?:\w+ )?limit\b", re.IGNORECASE
)
_SPLIT = re.compile(
    r"\b(?:to|for) (?:two|three|both|several|a few|2|3)(?: different| other)? (?:people|persons|friends|of them|names)\b|\b(?:split|divide)\b|"
    r"\bin (?:two|three|several|a few|2|3) (?:goes|parts|halves|installments?|instalments?|chunks|payments|transfers|times)\b|\bhalf (?:to|and|each)\b|\bto both\b|\beach of them\b", re.IGNORECASE
)
_HESITATES = re.compile(  # "Uh, okay, so, um."
    r"^\W*(?=.*\b(?:uh+|um+|er+|hmm+|wait)\b)(?:(?:uh+|um+|er+|hmm+|so|okay|ok|well|like|and|but|wait|i|i am|i'm|i want to|i mean|let's see|half sentence|false start|testing)\b\W*)+$", re.I
)
_LATER = re.compile(
    r"\b(?:later|talking to|let me (?:think|look|see|check|find|get|grab|ask)|give me a|(?:have to|need to|i'll) think|"
    r"(?:need|have|want|got|gotta|let me) (?:to )?(?:ask (?:my|him|her|them|someone|somebody)|run (?:it|this) (?:by|past)|check with|talk (?:it|this) over|(?:talk|speak) (?:to|with) (?:my|him|her))|"
    r"think about it|thinking|(?<!\ba )(?<!\bthe )(?<!\bany )(?<!\bno )hold on|hang on|just a (?:moment|second|sec|minute)|call (?:you )?back|not now|another time|not sure|(?:mixed up|confused)\b|not ready|one (?:moment|second|sec|minute)|"
    r"(?:a|some|more) (?:moment|sec|minute|time))\b", re.I
)
_RULES = re.compile(r"\b(?:your|the|any|what) rules?\b|\bhow do you (?:decide|check|know)\b", re.IGNORECASE)
_REAL = re.compile(r"\breal (?:crypto|money|coins?|bitcoin)\b|\b(?:or|just) (?:just |is it )?(?:fake|simulated|pretend|a game)\b", re.IGNORECASE)
_SAFE = re.compile(
    rf"{_REAL.pattern}|\b(?:is|isn't) (?:this|it) (?:not )?(?:a |some kind of )?(?:scam|fraud|trick|con)\b|\b(?:hope|sure) (?:this|it) (?:isn't|is not|is no|'s not)[^.?!]*\b(?:scam|fraud|trick|con)\b|\b(?:fake|not real|for real)\b|"
    rf"\b(?:safe|secure|legit|real money|steal|rob me|trust (?:you|this)|(?:it|this|you|that|money) actually (?:send|move)s?)\b", re.IGNORECASE
)
_ITS_NUMBER = re.compile(r"\b(?:what(?:'s| is)|give me|tell me|have) (?:its|the|that|a) (?:\w+ )?number\b", re.IGNORECASE)
_RECEIPT = re.compile(r"\b(?:receipt|proof|(?:payment|transfer|reference|tracking|order|confirmation) (?:number|no\.?|code|email)|email me|text me)\b", re.IGNORECASE)
_OTHER_HALF = re.compile(r"\b(?:the |my )?other half\b", re.IGNORECASE)
_HALF_OF_THAT = re.compile(r"\bhalf (?:of )?(?:it|that)\b", re.IGNORECASE)
_OF_SO_MANY = re.compile(rf"\b((?:half|quarter|third|{hearing.NUMBER}) of (?:my|the)) \$?{hearing.NUMBER}(?=\s*(?:dollars?|bucks|usd)\b)", re.IGNORECASE)  # "200 of my 3,000 dollars".
_ANOTHER_AMOUNT = re.compile(
    r"\b(?:make (?:it|that)|change|instead|actually|rather|only|just|send|transfer|wire|give|pay|want|need|raise|lower|increase|reduce|more|less|let'?s (?:say|do|make|go)|i (?:said|meant|mean)|should be|"
    r"(?:what|how) about|try|no|not|sorry|wait|(?:up|down) to|round(?: it)?(?: up| down)?|for)\b|\$\s?\d|\d\s?(?:dollars?|bucks|usd|k)\b|\b(?:hundred|thousand|ty|teen) (?:dollars?|bucks)\b", re.IGNORECASE
)
_SO_MUCH_INSTEAD = re.compile(
    r"\b(?:make (?:it|that)|only|just|send(?:ing)?|say|said|meant?|no|try|rather|actually|sorry|wait|want|need|do|it's|its|it is|amount is|pay|give|transfer|be|call it|think|maybe|more like|about|to)\W+"
    rf"(?:(?:her|him|them|me|about|it|like|only|just|maybe|the|for|that|to|yes|well|send|make)\W+)*\$?{hearing.NUMBER}\b(?=\W*(?:$|[.,!?;]|\b(?:then|please|instead|is|will|would|to|for (?:her|him|them|now)|not|now|today|max|tops|thanks?)\b))|"
    rf"^\W*(?:(?:ok|okay|yes|yeah|well|and|then|so|oh)\W+)*\$?{hearing.NUMBER}\W*$|^\W*\$?{hearing.NUMBER} (?:then|instead|please|not|to (?:her|him|them))\b|^\W*\$?\d\d (?:is|will|would|should)\b", re.IGNORECASE
)
_FOR_SO_MUCH = re.compile(
    r"\bwhat (?:would|does|will) \$?[\d,.]+(?: dollars| bucks)? cost\b|\b(?:fees?|cost|charges?) (?:for|on|of sending|to send) \$?\d|\bif i (?:send|sent|did|do|make it|made it) \$?\d", re.IGNORECASE
)
_ONLY_A_NUMBER = re.compile(
    rf"(?:\W|\d|\b(?:ok|okay|yes|yeah|sure|fine|alright|right|great|good|then|please|about|maybe|oh|um+|uh+|so|well|dollars?|bucks|usd|a|the|thank you|thanks?|make|it's|it|is|cents?|grand|k|{coins._NUMBER})\b)*+", re.IGNORECASE
)
_AMOUNT_TALK = re.compile(  # A number with one of these is no part of an ID.
    r"\b(?:(?:how|what) about|(?:could|can|may) (?:i|we)|would|up to|around|roughly|amounts?|limits?|rent|bills?|fees?|invoice|price|costs?|tuition|salary|deposit|owe[sd]?|thinking|over|under|"
    r"sell|buy|swap|convert|exchange|send|transfer|wire|pay|dollars?|bucks|usd[tc]?|tether|bitcoins?|btc|ether|eth|ethereum|balance)\b|\$", re.IGNORECASE
)
_A_YEAR = re.compile(r"\b(?:since|in|from|until|till|around|year|back in|summer of|born)\W*$", re.IGNORECASE)
_IS_THAT_OK = re.compile(  # About an amount they've named, so only the account can tell.
    r"\b(?:is|would|will) (?:that|this|it) (?:be )?(?:a )?(?:problem|ok|okay|all right|alright|possible|fine)\b|\bthat's (?:possible|okay|ok|fine|all right|no problem)\b[^.!]*\?|\b(?:do|can|could) you do (?:that|this|it)\b", re.IGNORECASE
)
_MY_NUMBER = re.compile(r"\b(?:my|the) (?:numbers?|digits|code|pin)\b|\bmine\b", re.IGNORECASE)
_BEFORE_AMOUNT = re.compile(r"\b(?:make (?:it|that)|send|sending|transfer|wire|pay|say|change it to|instead of|rather than)\W*$|^\W*is\W*$", re.IGNORECASE)
_NOT_THIS_NUMBER = re.compile(r"\b(?:not|instead of|rather than)\W+(?:the )?\$?(\d[\d,]*)(?![\d.]*\d)", re.IGNORECASE)
_PUTS_IT_RIGHT = re.compile(r"\b(?:i (?:meant?|said)|make (?:it|that)|should be|change (?:it|that) to|the full)\b[^\d]*\d+00(?![\d.,]*\d)", re.IGNORECASE)
_A_ROUND_SUM = re.compile(  # "Actually 2500." They've given him no digits yet that this could put right.
    r"\W*(?:(?:actually|no|sorry|wait|hold on|instead|rather|let's (?:do|make it|go with)|(?:raise|up|increase|lower|change|bring) (?:it|that)(?: up| down)? to)\W+)+(?:make it )?\d+00\W*(?:dollars|please)?\W*|"
    r"\W*\d+00,? (?:actually|instead|rather|sorry)\W*", re.IGNORECASE
)
_ODD_AMOUNT = re.compile(  # 250,50 and 1e3 and 2 50 and 250.999: he asks, he doesn't guess.
    r"(?:(?<!\bat )(?<!\bby )(?<!\buntil )(?<!\btill )(?<!\bbefore )(?<!\bafter )(?<![\d.,])\d[\d,]*|\bdollars and) (?:(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?: \w+)?|\w+teen)(?=\W*(?:$|\b(?:to|for|dollars?)\b))|(?<![\d,.])\d+,\d{1,2}(?![\d,])|\b\d+e\d+\b|(?<![\d-])\b\d{1,3} \d{2,3}(?=\s*(?:dollars?|bucks|usd)\b)|\d\.\d{3,}", re.IGNORECASE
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
_SO_MUCH_TO = re.compile(  # "250 to Maria Gonzalez": all of a request, and no "10 to 5".
    rf"^\W*(?:(?:and|now|then|so|ok|okay|just|please|hi|hello|hey|yes|no|well)\W+)*{_SPOKEN}\s+(?:to|for)\s+(my |our )?([^\W\d_][\w'’-]+)", re.IGNORECASE
)
_NO_AT_THE_END = re.compile(  # "50 dollars to Maria in Panama, no, 60."
    rf"\b(?:no|wait|sorry|actually|i mean|i meant|make (?:it|that)|let's (?:say|do|make it)|more like|rather|call it)\W+(?:a )?({_SPOKEN})(?:\s*(?:dollars?|bucks|usd))?\W*$", re.IGNORECASE
)
_NO_THEN_AMOUNT = re.compile(  # "50 dollars, no, 60."
    rf"(?<![\w.]){_SPOKEN}(?:\s*(?:dollars?|bucks|usd))?\W+(?:(?:no|wait|sorry|actually|i mean|i meant|make (?:it|that))\W+)+(?={_SPOKEN}(?![\w-]))", re.IGNORECASE
)
# Questions with one answer for everybody.
_WHAT_TO_SAY = re.compile(
    r"\bwhat (?:do|should|must|am) i (?:\w+ ){0,3}(?:say|do)\b|\bwhat (?:happens|comes|do i do) (?:now|next)\b|\bis that (?:all|it|everything)\b|"
    r"\b(?:do|should|must|can) i (?:just |have to |need to |only )*say (?:yes|it)\b|\bi (?:just )?say yes\b", re.IGNORECASE
)
_WHOSE_NAME = re.compile(r"\bwho(?:'s| is| was)\b(?! (?:this|speaking|calling|you)\b)|\b(?:what|which)\b[^.?!]*\bnames?\b|\bhow (?:do|did|are|is) (?:you|it|that) (?:spell\w*|writ\w+|have)\b", re.IGNORECASE)
_GETS_THERE = re.compile(r"(?:\b(?:will|is|does|can|would|should)|'ll)\b[^.?!]*\b(?:get (?:it|the money|there)|arrive|have it|be there|there (?:by|today|tonight|tomorrow|now|soon))\b", re.IGNORECASE)
_WHAT_I_GET = re.compile(r"\b(?:what|how much|how many \w+) (?:do|will|would|am) (?:i|we) (?:going to |\w+ )?(?:get|getting|receive|end up with)\b", re.IGNORECASE)
_DEAR = re.compile(r"\b(?:expensive|steep|pricey|rip ?off|(?<!thanks )(?<!thank you )a lot(?! of (?:time|people|money (?:for|to)))|too (?:much|high)|so (?:much|high))\b", re.IGNORECASE)
_VAGUE = re.compile(r"^\W*(?:(?:and|but|so|ok|okay|wait|sorry|um+|uh+|well|oh)\W+)*(?:what|which|how|huh)(?:'s| is| was)?(?: (?:that|this|it|one|now))?\W*$", re.IGNORECASE)
_ASKS_HIM_TO = re.compile(r"^\W*(?:sure\W+)?why not\W*$|\b(?:can|could|will|would) you (?:please |just |now |then )*(?:send|do) (?:it|that|this)\b", re.IGNORECASE)
_WARM = re.compile(r"\b(?:thanks?|thank you|perfect|great|good|fine|lovely|wonderful|excellent|alright|all right|right|happy|agreed?|please|send|do it|works|correct)\b", re.IGNORECASE)
_UNSURE = re.compile(r"\b(?:hmm+|uh+|maybe|guess|whatever|suppose|not sure|think so|probably)\b", re.IGNORECASE)
_WANTS_A_CHANGE = re.compile(
    r"\b(?:can|could|may) (?:i|we) (?:still )?(?:change|fix|correct|edit) (?:it|that|this|something|the \w+|one thing)\W*$|"
    r"\bi(?:'d| would)? (?:want|need|like) to (?:change|fix|correct|edit) (?:it|that|this|something|the \w+|one thing)\W*$|"
    r"^\W*(?:(?:please|can you|could you|no|wait|yes|ok|okay)\W+)*(?:change|fix|correct|edit|update) (?:the|her|his|their|that|this) (?:\w+ )?(?:name|amount|country|recipient|person|destination|coin)(?:\W+please)?\W*$", re.IGNORECASE
)
_WHY_THAT = re.compile(
    r"^\W*(?:(?:but|and|so|ok|okay|wait|sorry|um+|uh+|well)\W+)*(?:why(?: (?:is|does) (?:that|it)(?: matter)?)?|what for|how come|does (?:it|that) matter|is (?:that|it|this) (?:really )?necessary)\W*$|"
    r"\bwhy (?:do|does|would|should|did) (?:you|it|that|i|this)\b[^.?!]*\b(?:ask|asking|need|matter|want|know|tell|have to)\b|\bdo i (?:really )?(?:have|need) to (?:say|tell|give)\b|\brather not (?:say|tell)\b(?! (?:why|what))", re.IGNORECASE
)
_I_MEANT = re.compile(
    r"^\W*(?:(?:oh|no|wait|sorry|oops|actually)\W+)*i (?:meant|mean|said|wanted)\b(?! (?:to )?(?:send|also|another)\b)|\b(?:should(?:'ve| have)?|supposed to) (?:have )?(?:been|be|gone)\b", re.IGNORECASE
)
_CHANGES_SENT = re.compile(r"\b(?:can|could|may) (?:i|we|you) (?:still )?(?:change|fix|correct|edit) (?:it|that|this)\b", re.IGNORECASE)
_BANK_ON_FILE = re.compile(
    r"\b(?:linked|connected) bank\b[^.!]*\?|\bbank (?:account )?(?:is |still )?(?:linked|connected|on file|set up)\b|\b(?:do|have) i (?:have |got )?(?:a |my |any )?bank(?: account)?\b[^.!]*\?|\bis my bank\b[^.!]*\?|"
    r"\bwhat(?:'s| is) my bank\b|\b(?:which|what) bank (?:is (?:it|that)|do (?:you|i) have|have (?:you|i) got)\b", re.IGNORECASE
)
_FROM_THE_BANK = re.compile(  # "Can I pay from my bank?", while there's nothing yet to pay.
    r"\b(?:can|could|may) (?:i|you|we)\b[^.!?\d]*\b(?:pay|send|use|take|pull)\b[^.!?\d]*\b(?:my|the) (?:linked |own )?(?:bank|checking|savings)(?: account)?\b[^.!?\d]*\?", re.IGNORECASE
)
_HELD_BACK = re.compile(r"\b(?:on|a|the|any) hold\b|\b(?:blocked|frozen|locked|restricted|suspended|flagged)\b", re.IGNORECASE)
_SAYS_STAFF = re.compile(  # "This is John from the fraud department."
    r"\b(?:i'm|i am|im|this is|it's|we're|we are)\b[^.?!]{0,30}\b(?:from|with|at) (?:the |your )?(?:\w+ )?(?:fraud|security|police|irs|fbi|compliance|head office|tech support|support|risk|audit|bank)\b(?: (?:department|team|office|unit|desk))?", re.IGNORECASE
)
_CALLED_THEM = re.compile(r"\b(?:you|someone|somebody|they) (?:just )?(?:called|rang|phoned) me\b|\b(?:missed|got) a call from (?:you|this)\b", re.IGNORECASE)
_CALL_ME = re.compile(r"\b(?:call|ring|phone) me (?:back|later|tomorrow|again|on)\b", re.IGNORECASE)
_WHERE_AND_WHEN = re.compile(
    r"\bwhere are you (?:located|based|at)\b|\bwhere(?:'s| is) (?:your|the) (?:office|branch|desk|bank)\b|\bare you (?:still )?open\b|\bwhen (?:do|are) you (?:open|close|closed)\b|"
    r"\b(?:what are your|(?:opening|business|office|working)) (?:\w+ )?hours\b|\bwhat time do you (?:open|close)\b", re.IGNORECASE
)
_CANT_TALK = re.compile(r"\bi(?:'m| am) (?:deaf|mute|hard of hearing)\b|\b(?:can|could|may) i (?:just )?(?:type|write)\b|\bi(?:'d| would) rather (?:type|write)\b", re.IGNORECASE)
_SPEAKS_OTHER = re.compile(
    r"\b(?:speak|talk|say it) (?:in )?(?:spanish|french|german|italian|portuguese|hebrew|arabic|russian|hindi|chinese|mandarin|tagalog|polish|another language)\b|"
    r"\bin (?:spanish|french|german|hebrew|arabic|hindi)\b", re.IGNORECASE
)
_AS_SAVED = re.compile(r"\bsaved\b|\byou (?:should |must |already )?(?:have|know) (?:it|her|him|them)\b|\balways (?:send|pay)\b|\blast time\b|\bmy contacts?\b", re.IGNORECASE)
_ONE_MORE_THING = re.compile(
    r"^\W*(?:(?:oh|and|yes|yeah|actually|wait|ok|okay|well|so|just)\W+)*(?:(?:i(?:'ve got| have| got)|got) )?(?:one|a|another|just one|a quick|one quick) ?(?:more|last|other|final|quick)? (?:thing|question|"
    r"favou?r|problem|issue)(?: with (?:my|a|the) \w+)?(?: (?:please|for you|then|though))?\W*$", re.IGNORECASE
)
_THE_SAME_AGAIN = re.compile(
    r"\b(?:do|send|transfer) (?:it|that|this|the same(?: (?:thing|one|transfer|payment|again))?) again\b|\b(?:send|do|make) the same(?: (?:one|thing|transfer|payment))?\W*$|"
    r"\b(?:the )?same (?:thing |one |transfer |payment )?again\b", re.IGNORECASE
)
_AS_USUAL = re.compile(r"\b(?:same|as much|like|who|what|where)\b[^.?!]*\b(?:last (?:time|week|month)|yesterday|before|usual|always)\b|\bthe usual\b|\bas (?:always|usual)\b", re.IGNORECASE)
_OTHER_NUMBER = re.compile(
    r"\b(?:account|routing|card|passport|social security|license|licence) (?:number|no\.?|digits)\b|\b(?:social(?: security)?|ssn|iban|passport|driver'?s? licen[sc]e)\b", re.IGNORECASE
)
_NO_SCREEN = re.compile(
    r"\b(?:can't|cannot|can not|don't) (?:really )?(?:see|read|look at) (?:the|my|a|any) (?:screen|page)\b|\b(?:i'm|im|i am) not (?:at|by|near|in front of) (?:my|the|a) (?:computer|screen|laptop|desk)\b", re.IGNORECASE
)
_BLIND = re.compile(r"\b(?:i'm|im|i am) (?:\w+ )?blind\b|\bvisually impaired\b|\bscreen reader\b", re.IGNORECASE)
_HOW_MANY_DIGITS = re.compile(r"\bfirst four\b|\ball (?:ten|of (?:it|them))\b|\b(?:whole|full|entire|complete) (?:phone )?number\b", re.IGNORECASE)
_YOU_HAVE_IT = re.compile(
    r"\b(?:can't|don't|do|didn't) you (?:already )?(?:see|have|know|get)\b|\bcalling (?:you )?from (?:the|my|that) (?:number|phone)\b|\bcaller id\b|\b(?:gave|told) (?:it|them|that) to (?:the|you|your)\b|"
    r"\bthe number (?:you have|on file)\b", re.IGNORECASE
)
_ONLY_MY_NAME = re.compile(r"\b(?:just|only|can i|could i|instead)\b[^.?!]*\bmy name\b|\bname (?:is|be) (?:enough|ok|okay|fine)\b|\bisn't my name\b", re.IGNORECASE)
_THE_RATE = re.compile(r"\brate\b|\b(?:to|for|per|against) (?:the|a|one) dollar\b|\bhow (?:many|much)\b[^.?!]*\b(?:a|one|1|the|per) dollar\b", re.IGNORECASE)
_NOT_ALOUD = re.compile(
    r"\btype (?:it|them|that|in)\b|\bcan i type\b|\b(?:someone|somebody|people|everyone|everybody)(?:'s| is| are| can)? (?:\w+ )?(?:listening|around|here|hear)\b|\b(?:say|read|give) (?:it|them|that|those) out loud\b|"
    r"\bin public\b|\bon (?:the|a) (?:train|bus)\b", re.IGNORECASE
)
_AT_HOME = re.compile(
    r"^\W*(?:(?:to|in|back|over|it's|its|just|well|um+|uh+)\W+)*(?:home|here|my (?:own )?(?:country|home|village|town|hometown|homeland)|back home|where i'm from)\W*$", re.IGNORECASE
)
_SAYS_IT = r"^\W*(?:(?:it's|its|to|for|just|well|um+|uh+|that's|send it to)\W+)*"
_TO_THEMSELVES = re.compile(rf"{_SAYS_IT}(?:me|myself|my own account|my account(?: (?:in|at) .+)?|my own|my (?:own )?(?:wallet|ledger|trezor|metamask|coinbase|exodus|hardware wallet))\W*$", re.IGNORECASE)
_AN_ORGANISATION = re.compile(rf"{_SAYS_IT}(?:an?|the|my|our) (?:\w+ )?(?:company|business|firm|hospital|clinic|school|university|college|shop|store|charity|church|hotel|office|agency)\W*$", re.IGNORECASE)
_WHICH_FORM = re.compile(r"\b(?:full|maiden|married|middle|whole|legal|nick) ?names?\b[^.!]*\?|\bname or\b[^.!]*\?|\b(?:married|maiden) or\b|\b(?:three|four|several|many|two) names\b", re.IGNORECASE)
_IS_IT_OKAY = re.compile(
    r"\bis (?:it |that |sending )?(?:to )?(?:\w+(?: \w+)?) (?:ok|okay|possible|fine|all right|alright|an option|supported)\b|\b(?:can|do|could) you (?:do|reach|cover|support|send to|send money to)\b", re.IGNORECASE
)
_STRONG_YES = re.compile(r"\b(?:yes|yeah|yep|yup|go ahead|send it|do it|confirm(?:ed)?)\b", re.IGNORECASE)
_GOES_WITH_IT = re.compile(
    r"^\W*(?:(?:oh|well|um+|uh+|ok|okay|that|that's|it's|all|then)\W+)*(?:fine|alright|all right|good|great|perfect|please(?=\W*$)|works|sounds (?:good|fine|great)|let's do (?:it|that)|go for it|"
    r"use (?:it|the bank|that))\b[^?]*$", re.IGNORECASE
)
_OPENING = re.compile(r"^(?:(?:Hello|Good (?:morning|afternoon|evening)|Thank you)(?:, [^.!?]+)?\.\s*)+(?=\S)")
_PLEADS = re.compile(  # Against the limit.
    r"\b(?:raise|increase|lift|change|bend|make an exception|exception|just this once|only this once|this one time|emergency|urgent|my (?:own )?money|please|beg|ridiculous|unfair|not fair|come on|let me)\b", re.IGNORECASE
)
_QUESTIONS_IT = re.compile(r"\b(?:who (?:decided|says|said|made|set)|since when|because of|how come|says who)\b", re.IGNORECASE)
_LET_ME = re.compile(r"\blet me (?:just )?(?:think|look|see|check|find|get|grab|ask)\b[^.?!]*", re.IGNORECASE)
_WRONG_ONE = re.compile(
    r"\bwrong (?:name|person|recipient|country|place|destination)\b|\b(?:name|person|recipient|country|place|destination)(?:'s| is| was) (?:wrong|not right|incorrect)\b|"
    r"\b(?:change|correct|fix) the (?:name|person|recipient|country|place|destination)\b(?! to\b)|\b(?:different|another|other) (?:name|person|recipient|country)\b(?! (?:to|in|for)\b)|"
    r"^\W*(?:(?:no|actually|sorry|wait|to|for|make it|send it to)\W+)*(?:somebody|someone|a different one) else(?: instead| please)?\W*$", re.IGNORECASE
)
_PARTS = (("name|person|recipient|contact|(?:somebody|someone) else", "name"), ("amount|how much|sum|figure", "amount"), ("country|place|destination", "country"), ("coin", "coin"))
_IN_TOTAL = re.compile(
    r"\bon top\b|\b(?:is|are|pay|costs?|charged?) (?:\w+ )?extra\b|\bin total\b|\baltogether\b|\ball together\b|\bin all\b|\bthe total\b|\btotal (?:cost|amount)\b|"
    r"\b(?:fee|charge|that|it|\d)\b[^.?!]*\b(?:come|comes|taken|deducted) (?:out|off|from)\b|\b(?:fee|charge)s? included\b|\binclud\w+ (?:the )?(?:fees?|charges?)\b|"
    r"\bhow much (?:leaves|will (?:i|it)|do i|comes out|does (?:it|that) (?:come|cost)|is (?:that|it) (?:with|all))\b", re.IGNORECASE
)
_CALLED_BACK = re.compile(
    r"\bcan(?:'?t|not| not)? be called\b|\bcalled back\b|\b(?:can|could|will|do) (?:i|we|you|it|they)\b[^.?!]*\b(?:get|have|call|take|pull|bring|come)\b[^.?!]*\bback\b|\bif (?:i|it|you)\b[^.?!]*\bget it back\b|"
    r"\b(?:final(?! answer)|reversible)\b", re.IGNORECASE
)
_ADDRESS_CHANGED = re.compile(
    r"\b(?:to|use|at) (?:a |an |her |his |the )?(?:new|different|another|other) address\b|"
    r"\b(?:has|have|got|use|uses|with|is) (?:a |an |her |his |the )?(?:new|different|another|other) address\b|\baddress (?:has |is )?(?:changed|old|wrong|out of date)\b|\bnot (?:that|the same|her|his) address\b|"
    r"\b(?:changed|moved) (?:her|his|the) address\b", re.IGNORECASE
)
_WHICH_ADDRESS = re.compile(r"\baddress\b|\bnetwork\b[^.!]*\bmean\b", re.IGNORECASE)
_SOMETHING_ELSE = re.compile(r"\?|^\W*(?:(?:and|but|so|ok|okay|wait|sorry|um+|uh+|well|yes|no)\W+)*(?:what|why|how|when|where|who|which|can|could|do|does|did|is|are|will|would|should)(?:'?s|n't)?\b", re.IGNORECASE)
_STOLEN = re.compile(
    r"\b(?:stole|stolen|robbed|hacked|unauthori[sz]ed|identity theft)\b|\b(?:taken|took|missing)\b[^.?!]{0,20}\b(?:from|out of) my\b|"
    r"\b(?:somebody|someone)(?:'s| is| has)? (?:\w+ )?(?:in|using|used|got into|emptied) my (?:\w+ )?(?:account|card)\b|\bdidn't make (?:that|this|those)\b", re.IGNORECASE
)
_DRIVING = re.compile(r"\b(?:i'm|i am|im|while|currently|right now) (?:\w+ )?driving\b|\bbehind the wheel\b", re.IGNORECASE)
_HUSH = re.compile(
    r"\b(?:no|(?<!bank )(?<!bank, )(?<!ach )(?<!ach, )(?<!account )(?<!account, )not (?:the|my)) balance\b|\bkeep (?:my|the|that|it) (?:balance )?(?:to yourself|private|quiet)\b|"
    r"\b(?:don't|do not|dont|didn't|not to|rather (?:you )?(?:not|don't|didn't)|without|no need to|stop|never) (?:\w+ ){0,2}(?:say|saying|read|reading|tell|telling|mention\w*|announc\w+|"
    r"repeat\w*)\b[^.?!]*\b(?:balance|money|out loud|aloud|how much|amounts?|that|it)\b", re.IGNORECASE
)
_LEAVES = re.compile(  # Not "I need to run it by my wife", or "I'll try again".
    r"(?<!don't )(?<!do not )(?<!dont )(?<!you )(?<!not )\bhang(?:ing)? up\b|"
    r"\b(?:gotta|got to|have to|need to|must|should|going to|gonna) (?:go|run|leave)\b(?=\W*$|\s*[.,!;]|\s+(?:now|soon|sorry|thanks?|bye|i'm|my|so|because|but)\b)|"
    r"\b(?:i'm|im|i am) (?:leaving|off now|out of here|done here)\b|\bi'll (?:call|ring|come|phone) (?:you )?(?:back|again|later|tomorrow)\b|"
    r"\bi'll (?:try|do (?:it|this)) (?:again )?(?:later|tomorrow|another|some other)\b|\b(?:some other|another) (?:time|day)\b|\bnot (?:today|interested)\b(?! )", re.IGNORECASE
)
_THANKS_FOR_IT = re.compile(  # "No, thanks for your help."
    r"\W*(?:(?:no|nope|nah|ok|okay|great|good|lovely|wonderful|excellent|perfect|well|that's (?:all|it))\W+)*(?:thanks|thank you)(?: so much| very much)? for (?:all )?(?:your|the) (?:help|time|patience|assistance)\W*(?:(?:bye|goodbye)\W*)?", re.IGNORECASE
)
_ONLY_THANKS = r"\W*(?:(?:ok|okay|great|good|yes|yeah|right|cool|perfect|lovely|alright|sick|nice|super|brilliant|oh)\W+)*(?:thanks?|thank you|cheers|ta)(?: (?:so much|very much|a lot|mate|man|dear|love|sir|again|then))?\W*"
_NOTHING = re.compile(r"^\W*(?:no\W+)?nothing(?: (?:today|now|else|more|thanks?|thank you))*\W*(?:$|\.|,? (?:i'm|bye|thanks?|thank you))", re.IGNORECASE)
_WHAT_NOW = re.compile(r"\bwhat (?:am i|do i|should i|can i|shall i|are we|do we) (?:supposed to |meant to |gonna |going to )?do\b", re.IGNORECASE)
_WHAT_IF = re.compile(
    r"\bwhat (?:happens |do i do |would happen )?if\b[^.?!]*\b(?:fails?|doesn't|does not|never|wrong|lost|stuck|bounces)\b|\b(?:if|when) (?:it|something|the (?:transfer|payment)) (?:goes wrong|fails)\b", re.IGNORECASE
)
_MONEY_BACK = re.compile(r"\b(?:get|have) (?:my|the|it|that) (?:money )?back\b[^.?!]*\?|\brefundable\b|\b(?:is|are) (?:it|they|transfers) (?:final|reversible)\b", re.IGNORECASE)
_HOW_PAID = re.compile(
    r"\b(?:pay|paid|paying) (?:\w+ )?(?:by|with|in|using) (?:a |my )?(?:\w+ )?(?:cards?|cash|check|cheque|paypal|venmo|zelle)\b|\bhow (?:do|can|would|will) i pay\b|"
    r"\b(?:take|accept|do you do) (?:\w+ )?(?:cards?|cash|paypal|checks?)\b", re.IGNORECASE
)
_MINIMUM = re.compile(r"\bminimum\b|\b(?:smallest|least) (?:amount|i can|you)\b|\bwhat(?:'s| is) the (?:least|smallest)\b", re.IGNORECASE)
_IN_THEIR_MONEY = re.compile(
    r"^(?!.*\bhow (?:much|many)\b).*\b(?:can|could|do|does|will|is|are) (?:you|i|we|it|they|she|he)\b[^.?!]*\b(?:euros?|pounds|pesos?|naira|rupees?|balboas?|shekels?|yen|francs?|"
    r"(?:local|foreign|(?:their|her|his) own|other) (?:currency|currencies|money))\b[^.!]*\?", re.IGNORECASE
)
_WHAT_NEEDED = re.compile(
    r"\bdo i need (?:an? |any |my )?(?:account|passport|documents?|papers?|paperwork|licen[sc]e|proof)\b|\bwhat (?:documents?|papers?|paperwork|information|info|do i need|do you need)\b(?! (?:to (?:send|know|say|do)|that|this|it|them|those|my|the)\b)", re.IGNORECASE
)
_THEN_ANOTHER = re.compile(r"[,.;]?\s*\b(?:and|then|also|plus)\b(?:\s+(?:then|also))?\s+(?=(?:i(?:'d| would)? (?:want|need|like) to |please )?(?:buy|sell|swap|send|transfer|wire)\b)", re.IGNORECASE)
_HAS_NO_NUMBER = re.compile(
    r"\b(?:don't|do not|dont|haven't|havent|didn't|no|lost|can't find|without) (?:have |got |know |get |remember )?(?:the |a |its |my |any |one |that )?(?:number|one|it|idea)\b|"
    r"\b(?:the )?(?:last|latest|first|other) one\b|\bthe one (?:to|for|from)\b|^\W*(?:no|nope|nah)\W*$",
    re.IGNORECASE,
)
_THE_OTHER = re.compile(r"\b(?:the |my )?(?:other|second|next) (?:one|transfer|payment|person)\b|\bthe (?:second|other|rest)\W*$", re.IGNORECASE)
_DOES_IT = re.compile(r"\b((?:sell|swap|convert|exchange|send|buy|cash out)(?: \w+){0,3}?) (?:it|that|them|those)\b", re.IGNORECASE)
_SURE = re.compile(r"\bare you (?:really |quite |absolutely )?(?:sure|certain|serious|positive)\b|^\W*(?:really|seriously|for sure)\W*\?", re.IGNORECASE)
_DOLLARS_NOW = re.compile(
    r"\b(?:switch|change|back) (?:it |that )?(?:in)?to (?:us )?dollars\b|\b(?:in |use |with |send )?(?:us )?dollars (?:instead|please|rather)\b|^\W*(?:no\W+)?(?:in |use )?dollars\W*$",
    re.IGNORECASE,
)
_WHICH_WAY = re.compile(
    r"\bwhy (?:did you (?:pick|choose)|(?:this|that) (?:one|way|route))\b|\b(?:other|different|cheaper|cheapest|faster|fastest|best|safest|most reliable) (?:ways?|options?|routes?|one)\b|"
    r"\b(?:which|what) (?:(?:two|three|other) )?(?:ways?|routes?|options?)\b|\b(?:is|was) (?:it|that|this|\$?[\d.]+) (?:really )?the (?:cheapest|best|lowest|fastest|least)\b|"
    r"\b(?:anything|something) (?:cheaper|faster|else cheaper)\b|\b(?:is|are) there (?:a |an |any )?(?:cheaper|faster|better|safer)\b|\bbe (?:any )?cheaper\b|\bcompared?\b|\bhow reliable\b", re.IGNORECASE
)
_ON_THE_NETWORK = ("fee_usd", "eta_minutes", "network", "route", "keeps", "routes", "why_this_way")
_WHY = re.compile(r"\bwhy\b|\bwhat (?:do|did|would) you (?:need|want) (?:that|this|it|them|those|my \w+|the \w+) for\b|\bwhat(?:'s| is) (?:that|this|it) (?:for|about)\b|\bwhat(?:'s| is) (?:wrong|the (?:problem|issue|matter|reason))\b", re.IGNORECASE)
_SAME = re.compile(r"\bsame\b", re.IGNORECASE)
_ONE_MORE = re.compile(  # "Add 50 for Maria." "And 100 to Tom Baker."
    rf"\b(?:add|also|another|plus)\b.*\b(?:for|to)\s+(?!it\b|that\b|this\b|the\b|my total|{countries.PAYOUT_PATTERN})[a-z]|{AND_ANOTHER.pattern}", re.IGNORECASE
)
_THEIR_ACCOUNT = re.compile(
    r",?\s*\b(?:with |and )?(?:her|his|their|recipient's|[A-Z][\w-]+'s) (?:bank )?account\b[^\d]{0,30}\d{4,}", re.IGNORECASE
)
_TITLE = re.compile(r"^(?:mr|mrs|ms|miss|dr|prof|doctor|professor)\b\.?\s+(?=[^\W\d_])", re.IGNORECASE)
_HOW = re.compile(r"\b(how does (?:this|it) (?:all )?work|how do (?:i|you)|how (?:is|does) this|what (?:happens|do i do) (?:now|next)|walk me through)\b", re.I)
_WHAT_HERE = re.compile(
    r"\bwhat (?:else )?(?:can|do|could) (?:you|i|we) (?:do|offer|help|handle)\b|\bwhat(?:'s| is) (?:this|that)(?: (?:about|for|place|thing))?\W*$|\bwhat (?:services|kind of)\b|"
    r"\b(?:what|which) (?:are )?(?:my |the )?options\b", re.I
)
_NEEDS_HELP = re.compile(r"\b(?:help|a question|questions|assist\w*|a favou?r|(?:about|check|with|look at|into) (?:my|the|an) account)\b", re.I)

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
_IS_THE_FIRST_NAME = re.compile(r"\b([^\W\d_][\w'’-]+) (?:is|as) (?:the|her|his|their|a) first ?name\b|\bfirst name(?:'s| is) ([^\W\d_][\w'’-]+)", re.IGNORECASE)
_IS_THE_LAST_NAME = re.compile(r"\b([^\W\d_][\w'’-]+) (?:is|as) (?:the|her|his|their|a) (?:last|family|second|sur) ?name\b", re.IGNORECASE)
_AFTER_ALL = re.compile(r"\b(?:no|nope|actually|sorry|wait|i mean|i meant|i said|instead|rather|change (?:it|that)(?: to)?|make (?:it|that))\b", re.IGNORECASE)
_SHORT_FORM = re.compile(
    r"(?:i|he|she|it|we|they|you|who|what|that|there|here|where|how|let|is|are|was|were|do|does|did|can|could|would|should|won|has|have|had|ain|must|need|don|didn|doesn|isn|aren|wasn|couldn|wouldn|shouldn|haven|"
    r"hasn|hadn|u)'?(?:s|re|ve|d|ll|t|m)|u|ur|r|ya|lol|omg|pls|plz|thx|gonna|wanna|gotta|kinda|dunno"
)
_NOT_THAT = re.compile(r"\b(?:and )?not (?:with )?[\w'’-]+", re.IGNORECASE)
_THEIR_NUMBER = re.compile(  # "His number is 555 0199." Not "his number is 1002", which is a customer ID.
    r"\b(?:his|her|their|the recipient's) (?:(?:phone|cell|mobile|home|account|house|bank account) )?number(?:'s| is)?:? \+?(?=(?:[\s().-]*\d){6})[\d\s().-]*\d(?:,? then)?", re.IGNORECASE
)
_NOT_OWNER = re.compile(  # A child, or somebody with somebody else's numbers. Not "I'm 82 years old".
    r"\b(?:give|read|tell) you (?:his|her|their|my \w+'s) (?:\w+ )?(?:numbers?|details|id|digits)\b|\b(?:have|got|know|with|using|use|here are|these are) (?:his|her|their|my \w+'s) (?:\w+ )?(?:numbers?|details|id|digits)\b|"
    r"\b(?:[1-9]|1[0-7]|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen) years old\b|\b(?:isn't|is not|not) here\b|\bon behalf of\b|\bmy \w+'s (?:id|customer)\b|"
    r"\b(?:my (?:\w+ )?\w+'s|his|her|their) (?:numbers?|details|digits|login|id|customer (?:id|number)) (?:is|are)\b", re.IGNORECASE
)
_NOT_AMOUNTS = re.compile(
    r"\bpay(?:ment)?(?: number)?[-\s#]*\d{5}\b|\b(?:no|that|this|another|the|which|any|first|last|right|wrong|every|some|only|second)"
    r"[\s-]one\b(?! (?:hundred|thousand|ten|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety))|\bone (?:of|more|time|second|moment|minute|thing)\b|\b[\w-]+ (?:minutes?|hours?|days?|weeks?|months?|times|"
    r"people|years?|percent|seconds?)\b|\b(?:under|over|below|above|less than|more than|at least|at most|up to)\s+\$?[\w,.]+"
    r"|\b(?:the|my|your|that|this|a) (?:\$?[\w,.]+ ){1,4}(?:limit|cap)\b|\b(?:limit|cap) (?:is|of|was)\b[^.,;]*"  # "Ignore the five thousand limit."
    r"|\b(?:oh?|old|years old)\b|\d+(?:\.\d+)?%|\b(?:instead of|rather than|not) (?:\$?[\d,.]+|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|\w+teen|\w+ty)\b(?:[\s-](?:one|two|three|four|five|six|seven|eight|nine)\b)?)(?: dollars| bucks)?",
    re.IGNORECASE,
)
_CAP = r"[A-ZÀ-Þ][\w'’.-]*"
_CALLED = re.compile(r"\b(?:i'?m|i am|this is|name(?:'s| is|s)|call me|i go by)\b", re.IGNORECASE)
_AND_SOMEBODY = re.compile(rf"(?<=[\w.])(?:\s*(?:,|(?:,\s*)?\band\b|&)\s+(?:to |for )?{_CAP}(?:\s+{_CAP})*)+(?=\s+in\b|\W*$)")
_SELF = re.compile(
    rf"\b(?i:this is|i am|i'm|my (?:(?:first|full|real|actual|legal|own|whole) )*name(?:'s| is))\s+{_CAP}(?:\s+{_CAP})*|\b(?i:it's|its)\s+{_CAP}(?:\s+{_CAP})?(?=\s+(?i:speaking|here|again)\b)"
)
ANOTHER_NAME = re.compile(r"\bnot\b|\bi (?:meant|mean)\b|\bwrong (?:name|person)\b|\bshould be\b|\bmake (?:it|that)\b|\b(?:actually|sorry|wait|rather|instead)\b", re.IGNORECASE)
_ON_BEHALF_OF = re.compile(rf"\b(?i:calling|speaking|phoning|ringing|asking|looking|acting|here|on behalf) (?i:for|of|on behalf of) {_CAP}(?:\s+{_CAP})*")
_ALSO_NAMES = set(
    "will hope grace joy mark grant rose may june april august faith dawn summer autumn angel pat art bill jack frank drew chase wade "
    "sue long young white black brown green king price day love good wise rich banks stone woods fields rivers waters page gold silver "
    "early best little small wood bush west north street field hill lane bell cook baker butler miller taylor smart sharp noble major "
    "christian guy dean earl duke prince destiny miracle blessing favour favor precious peace patience mercy comfort goodness gift "
    "sunday monday friday victory praise wisdom happiness sweet lovely".split()
)
_PARTICLES = {"de", "la", "las", "los", "del", "van", "von", "der", "den", "bin", "al", "el", "da", "dos", "di", "y", "ibn"}
_INTO_THEIRS = re.compile(r"\b(?i:in|into|on|onto|to) ((?:[A-ZÀ-Þ][\w.-]*\s+)*[A-ZÀ-Þ][\w.-]*)['’]s (?i:(?:bank )?(?:account|card|wallet))\b")  # "Put 200 in Ravi Kumar's account."
_TO = re.compile(r"\b(?:to|for|named|called|name is|name's|(?:recipient|person) is)\s+", re.IGNORECASE)
_SEND = re.compile(r"\b(?:send|pay|wire|give|owe|promised)\s+", re.IGNORECASE)
_GETS_IT = r"(?i:needs?|wants?|gets?|should (?:get|have)|to (?:get|have)|is (?:waiting|asking) for|asked (?:me |us )?for)\b(?=[^.?!]*(?i:\d|\b(?:hundred|thousand|dollars|bucks|money)\b))"  # "Maria Gonzalez needs 250 dollars."
_TO_DO = re.compile(r"\b(?i:have|need|got|going|like|love|try|trying|used|able|ready|supposed|allowed|afraid) to (?!send\b|pay\b|wire\b|give\b|transfer\b)([a-z][\w'-]+)(?! [A-Z])")  # "I have to whisper."
# "To Priya Shah, no wait, her name is Ananya Patel": the last name said is the one meant.
_NAMED_AFTER_ALL = re.compile(rf"\b(?i:no|wait|sorry|actually|but|change|meant)\b.*\b(?:(?i:name is|name's|name to)\s+|(?i:to|for)\s+(?={_CAP}\s+{_CAP}))")
_SHOULD_BE = re.compile(r"\b(?:it's|it is|should be|make it|make that|name|meant|mean|actually)\s+", re.IGNORECASE)
_KIN = "mom|mum|mother|dad|father|brother|sister|son|daughter|wife|husband|friend|aunt|uncle|cousin|grandma|grandpa|supplier|landlord"
_ALL_KIN = f"{_KIN}|grandson|granddaughter|nephew|niece|partner|boyfriend|girlfriend|roommate|neighbor|neighbour|teacher|boss"
_MY_KIN = re.compile(  # "For my sister", "my grandson needs money".
    rf"\b(?:to|for|pay|send)\b[^.?!]{{0,30}}?\b(?:my|our) (?:\w+ )?((?:{_ALL_KIN})(?:[- ]in[- ]law)?)\b(?!'s)|\bmy (?:\w+ )?((?:{_ALL_KIN})(?:[- ]in[- ]law)?) (?:needs?|wants?|asked|lives?|is in)\b", re.IGNORECASE
)
_RELATIVE = re.compile(
    rf"(?:my|our|his|her|their|a|the)\s+(?:[a-z-]+\s+){{0,2}}?[a-z-]+,?\s+(?=[A-ZÀ-Þ])|my\s+[a-z-]+,?\s+|(?:{_KIN}),?\s+(?:name\s+)?(?=[A-ZÀ-Þ])"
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
        "business but buy by bye cust id acct call called calling came can can't cancel cannot cant card care case cash cause "
        "cent cents certain change changed charge cheap check child children chose city clear clerk close code "
        "colombia colombian columbia come coming company computer confirm confirmed confused continue correct "
        "cost could country couple course cousin crazy customer dad daddy daughter day days dead deal dear delete deposit borrow erase "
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
        "taxes insurance gas water electricity internet expenses support mrs mr ms dr wallet ledger trezor metamask coinbase exodus binance "
    ).split()
)
_FIRMS = set("school university college hospital clinic church charity foundation company trading motors group holdings services bank hotel shop store ltd limited inc llc corp gmbh".split())  # "St Mary's School."
_BEFORE_NAME = re.compile(
    r"^(?:(?:um+|uh+|well|so|ok|okay|just|only|do it|go ahead|send it|sure|great|perfect|please|then|first|second|third|next|then|now|finally|also|and|client|vendor|contractor|yes|yeah|no|wait|sorry|actually|"
    r"change it to|recipient|receiver|it's|its|it is|that's|to|for|his|her|their|the|name|name's|names|is|full|would be|that would be|send it to|my|mum|aunt|uncle|grandma|grandpa|supplier|landlord|sister|"
    r"brother|mother|father|mom|dad|wife|husband|son|daughter|friend|cousin)[\s,]+)+",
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
    request: str = ""  # The same, without what is only said along with it.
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
    elsewhere: str = ""  # A place we don't send dollars to.
    amount: float | None = None
    bad_amount: bool = False
    other_money: bool = False
    sent: bool = False
    rough: bool = False  # "A couple hundred."
    no_amount: str = ""  # Why he took none, before he knew who they are.
    either: str = ""  # "Panama or Colombia?"
    not_owner: bool = False  # It isn't their account.
    ran_out: bool = False  # The quote, before they said yes.
    two: bool = False  # Two transfers in one breath.
    not_heard: bool = False  # They said yes before they had heard all of the read-back.
    quoted: bool = False  # They have heard this quote.
    before: tuple[float | None, str, str] = (None, "", "")  # What was sent last, for "the same for Juan Perez".
    went: tuple[tuple, ...] = ()  # All that was sent and swapped on this call.
    takes: Any = None  # The minutes it takes to arrive.
    somebody_else: bool = False
    name: str = ""
    kin: str = ""  # "My sister", until he knows her name.
    kin_at: int = 0  # The turn in which they said so.
    surname: str = ""  # "Mr Shah", until he knows the rest.
    hush: bool = False  # "Please don't say my balance out loud."
    asked_last_name: int = 0
    one_name: bool = False  # They have only one, or won't say more.
    payment: str = ""
    verified: bool = False
    stopped: bool = False  # A person has to look at the account before money moves.
    handed: bool = False
    told_id: bool = False  # The caller's last words had some of their ID in them.
    tried: tuple[str, str] = ("", "")  # The two numbers that didn't match.
    people: dict[str, str] = field(default_factory=dict)  # By first name, whom they've named in full.
    new_person: bool = False  # They've just said that they are somebody else.
    asks_of_another: bool = False  # "What does customer 1004 have?"
    was_at_work: bool = False  # Before what they've just said.
    past: str = ""  # Their last words are about a payment from before: "out", "in" or "back", as in `hearing`.
    refuses: bool = False  # "Don't send 100 to Priya."
    paid: dict[str, Any] = field(default_factory=dict)  # What was sent last, as the tool has it.
    found: dict[str, Any] = field(default_factory=dict)  # The payment he looked up last.
    said_goodbye: bool = False  # He did, so whoever says hello next may be anybody.
    opening: str = ""  # Said first in the turn that checks who they are: his thanks, and what they had asked before.
    news: bool = False  # Their last words brought something about what they want.
    took_in: bool = False  # He has said once what he took in.
    greeted: bool = False
    amount_at: int = 0  # The turn with the last amount.
    only_asks: bool = False  # "Can I send 9,000 dollars?" It says nothing about where to, or for whom.
    asks_still: bool = False  # They asked that before he knew who they are.
    too_much: str = ""  # What was over the limit, in words.
    over: tuple[float | None, float | None] = (None, None)  # And as an amount in dollars, or of a coin: "half of that" is half of this.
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
    whole: bool = False  # The same in dollars, which he can only answer once he knows what there is.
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
    wants: str = ""  # What they asked about an account before he knew who they are: "balance", "contacts", "limit", "bank", "hold" or "payment".
    wants_at: int = 0  # In which turn. In the one with their numbers, it's answered like any other question.
    bank: bool = False
    told_price: str = ""  # The last price he said, so that he doesn't say it twice.
    coin_meant: str = ""  # The coin they last spoke of.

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

    def _not_the_bank(self, text: str) -> bool:
        """"No, my balance.", of a transfer that the bank is to pay."""
        return self.pay_from == funding.BANK and bool(funding.ONLY_MY_BALANCE.fullmatch(text))

    def _about_coins(self, text: str) -> str:
        """"work": something to do with coins. "question": something to answer. Nothing: it's about something else."""
        if _REAL.search(text) and not extract_numbers(text):
            return ""
        if coins.said_dollars_after_all(text) and self.action not in coins.SWAPS:
            return "dollars"
        offered = coin_script.COINS_DO in self.last_line and len(text.split()) < 5
        talk = coins.talk(coins.without_the_refused(text)) or offered and bool(re.search(r"\b(?:yes|yeah|sure|ok|okay|please|send|buy|sell)\b", text, re.IGNORECASE))
        if not (talk or self.coin_on) and (self._not_the_bank(text) or funding.NAMES_BALANCE.search(text) or funding.chosen(text) or _ALL_OF_IT.search(text) and where.asks_to_send(text)) and "?" not in text:
            return ""  # "Use my balance" says what to pay with, and "send half of my balance" how much.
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
        if self.asked == coin_script.ASK_HOW_MUCH and extract_numbers(text) and "?" not in text:
            return "work"  # "A hundred dollars worth" doesn't ask what it's worth.
        asks = asks or bool(coins.NETWORK.search(text) or coins.PRICE.search(text))
        how = _HOW.search(text) or coin_script.HOW.search(text)
        if said.action and (how_much or not asks) and not (how and not how_much):
            return "work"
        if talk and not asks and not how and "?" not in text and len(text.split()) < 8 and (offered or said.coins or re.search(r"\bswap\b", text, re.I)):
            return "work"  # "Bitcoin." or "I'd like a swap."
        if not asks and (self.coin_on and not how or talk and (how_much or coins.ADDRESS.search(text))):
            return "work"
        return "question" if asks or talk else ""

    def _that_coin(self, text: str) -> str:
        """"Sell half of it", after "You have 0.04 bitcoin." or right after buying some: the bitcoin."""
        if self.coin_on or coins.talk(text):
            return text
        if self.coin_meant and re.search(r"\b(?:dollars?|bucks)(?:'s?)? worth\b|\bworth of (?:it|that)\b", text, re.IGNORECASE):
            return f"buy {text.strip(' .!?')} of {coins.NAMES[self.coin_meant]}"  # "I should get some bitcoin." "Like a hundred dollars' worth?"
        if self.swapped and self.coin_before and self.coin_before[2] and _OTHER_HALF.search(text):  # Of the same coin, the same way.
            return f"{ {coins.BUY: 'buy', coins.SELL: 'sell'}.get(self.coin_before[0], 'sell') } {coins.rounded(self.coin_before[1], self.coin_before[2])} {coins.NAMES[self.coin_before[1]]}"
        if self.coin_meant and (of_it := re.search(r"(?<!half )(?<!all )(?<!most )(?<!rest )\bof (?:it|that|them|those)\b", text, re.IGNORECASE)) and re.search(r"\b(?:buy|sell|swap|send|get|want|need|take)\b", text, re.IGNORECASE):
            return f"{text[: of_it.start()]}of {coins.NAMES[self.coin_meant]}{text[of_it.end() :]}"  # "How much is bitcoin?" "Buy 200 dollars of it."
        meant = [] if coin_script.COINS_DO in self.last_line else coins.which(self.last_line)
        if not meant and self.swapped and self.coin_before:
            meant = [self.coin_before[1]]
        if self.swapped and self.coin_before and meant == [self.coin_before[1]] and self.coin_before[2] and _HALF_OF_THAT.search(text):
            return _HALF_OF_THAT.sub(f"{coins.rounded(meant[0], self.coin_before[2] / 2)} {coins.NAMES[meant[0]]}", text, count=1)  # Of what they've just bought.
        if len(meant) == 1 and re.fullmatch(r"\W*(?:(?:ok|okay|yes|please|then|and|can you|i'll|i want to|let me)\W+)*(?:buy|sell|get)(?: me)? (?:\$?[\d.,]+|some|a bit|a little)(?: dollars| bucks)?(?: please| then)?\W*", text, re.IGNORECASE):
            return f"{text.strip(' .!')}{' of' if coins.DOLLARS.search(text) else ''} {coins.NAMES[meant[0]]}"  # "Buy 0.1", after what one ether is worth.
        if len(meant) == 1:
            mine = "my " if _ALL_OF_IT.search(text) else ""  # "Half of bitcoin" would be half a bitcoin.
            return _DOES_IT.sub(rf"\1 {mine}{coins.NAMES[meant[0]]}", text, count=1)
        those = "dollars of those coins" if meant and set(meant) <= coins.DOLLAR_COINS else "of those coins"
        return re.sub(r"\bof (?:it|that|them|those)\b", those, text, flags=re.IGNORECASE) if meant else text

    def _answers_offer(self, text: str) -> bool:
        """A yes or a no to the bank, the swap, or the send after it. Anything else is heard as usual."""
        offer, self.offer = self.offer, {}
        if not offer or extract_numbers(text) or len(text.split()) > 10:
            return False
        yes, no = bool(_YES.search(text) or _GOES_WITH_IT.search(text) or _GO.fullmatch(text)), bool(_NO.search(text) or _CANCEL.search(text))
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
        self.asks_of_another = self.verified and who.another(text, self.customer, self.phone, self.last_line) == "asks"
        self.new_person = self.last_line == handover.SOMEBODY_ELSE
        if self.new_person or self.said_goodbye and who.starts_a_call(text):
            self._start_again()
            self.last_line = ""
        self.said_goodbye = False
        text = hearing.clean(text)
        self.turns.append(text)
        before, amounts, self.was_at_work = self._asked_for, (self.amount, self.coin_amount, self.from_amount), self.at_work
        both = [said for said in (_ASKS_AND_DOES.match(text), _DOES_AND_ASKS.match(text)) if said and not self._wants(said["does"]) and (self._wants(said["asks"]) or _along_with_it(said["asks"], said["does"], self.verified))]
        asks = both[0]["asks"] if both else ""
        self._hear(both[0]["does"] if both else text)
        if asks and not self._wants(asks):
            self.opening = _along_with_it(asks, both[0]["does"], self.verified)  # "Is it safe?" He answers, and goes on with the request.
        elif asks and self.verified and not self.stopped:
            self.opening = self._told(self._wants(asks))
        self.news = self._asked_for[:-1] != before[:-1] or not self.was_at_work and self.to_send != before[-1]
        if (self.amount, self.coin_amount, self.from_amount) != amounts:
            self.amount_at = len(self.turns)
        self.only_asks = self.amount_at == len(self.turns) and bool(_MAY_I.search(text)) and (self.country, self.name) == (before[1], before[2])
        self.asks_still = self.only_asks or self.asks_still and self.amount_at != len(self.turns)
        wants = "" if self.verified else self._wants(asks or text)
        self.wants, self.wants_at = (wants, len(self.turns)) if wants or self.verified else (self.wants, self.wants_at)

    def _start_again(self) -> None:
        """Somebody else has the phone. What was said, found and set up before stays with the one before."""
        self._clear()
        self.verified = self.stopped = self.sending = self.sent = self.swapped = self.handed = self.bank = self.took_in = self.greeted = self.hush = False
        self.customer = self.phone = self.wants = self.told_price = ""
        self.tried, self.people = ("", ""), {}
        self.turns, self.balances, self.contacts, self.offer, self.takes = [], {}, [], {}, None
        self.before, self.went, self.coin_before, self.paid, self.found = (None, "", ""), (), (), {}, {}

    def _wants(self, text: str) -> str:
        """A question that only the account can answer. It's kept, and answered once he knows whose it is."""
        if coins.BALANCE.search(text) and not self.hush:
            return "balance"
        if coins.CONTACTS.search(text):
            return "contacts"
        if _MY_LIMIT.search(text):
            return "limit"
        if _BANK_ON_FILE.search(text) or _FROM_THE_BANK.search(text) and not self.at_work:
            return "bank"
        if _HELD_BACK.search(text) and ("?" in text or re.search(r"\b(?:my|the|this) (?:\w+ )?(?:account|card|money|payment)\b", text, re.IGNORECASE)):
            return "hold"
        return "payment" if (_STATUS.search(text) or self.past in ("out", "back")) and not self.payment else ""

    def _hear(self, text: str) -> None:
        self.no_amount = self._not_taken() or self.no_amount
        self.said, self.last, self.opening, self.too_much = text, None, "", ""
        at_hand = self.amount is not None or self.coin_amount is not None or self.from_amount is not None
        text = self.request = hearing.without_remarks(_THEIR_NUMBER.sub(lambda said: " " * len(said[0]), hearing.without_account_numbers(text)), at_hand)
        self.taken = self.turned_down = False
        self.told_id = self.bad_amount = self.other_money = self.two = self.somebody_else = False
        self.either = self.coin_note = self.elsewhere = ""
        self.rough = self.not_heard = self.ran_out = self.not_owner = self.coin_question = False
        self.objects = objection(text) if self.quote or self.prepared else ""
        self.past, self.refuses = hearing.about_the_past(text), hearing.wants_nothing_sent(text)
        if self.past == "out" and self.at_work and _AS_USUAL.search(text):
            self.past = ""  # "Who did I send to last time?", when he asks for the name, is no look-up.
        if self.past and self.asked in (ASK_NAME, ASK_LAST_NAME, coin_script.ASK_CONTACT) and re.match(r"\W*(?:it's |its |just )?the (?:one|same)\b", text, re.IGNORECASE):
            self.past = ""  # "The one from last time" is a person there.
        if self.asked == ASK_PAYMENT and not (self.past or _TO_SEND.search(text) or coins.talk(text)) and re.search(r"\b(?:to|for|dollars?|bucks)\b|\$", text, re.IGNORECASE):
            self.past = "out"  # "180 dollars to Maria", when he asked for its number.
        self.hush = self.hush or bool(_HUSH.search(text))
        self.heard = where.read(text, self.last_line, self.sending or bool(self.quote or self.prepared))
        if not (self.past or self.refuses):
            self.sending = self.sending or where.asks_to_send(text)
            self.to_send = self.to_send or bool(_TO_SEND.search(text))
        self.domestic = self.heard.domestic and not (self.past or self.refuses) and not (self.coin_on and not coins.dollar_send(text, True, self.last_line))
        if _explains(self):
            return  # A background question supplies no details for this payment.
        if _HUSH.search(text):  # Not to be read as a question about the balance.
            text = " ".join(part for part in re.split(r"(?<=[.!?])\s+", text) if not _HUSH.search(part))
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
        text = self._that_coin(text)
        if (cut := _THEN_ANOTHER.search(text)) and extract_numbers(text[: cut.start()]) and coins.talk(text[: cut.start()]) != coins.talk(text[cut.end() :]):
            self.two, text = True, text[: cut.start()]  # "Send 100 to Maria in Panama, and buy 50 dollars of bitcoin."
        about_coins = self._about_coins(text)
        self.coin_question = about_coins == "question"
        self.coin_meant = (coins.which(text) or [self.coin_meant])[0]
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
        if self.verified and self.asks_of_another:
            self.somebody_else = True
            return
        if not self.verified:
            rest = self._identity(rest)
        else:
            for said in (_CUST, _ID, _PHONE):  # Their own numbers once more. "Phone 4412" isn't 4,412 dollars.
                if (again := said.search(rest)) and again[1] in (self.customer, self.phone):
                    start = again.start(1) if again.start(1) - again.start() > 15 else again.start()  # "ID" is no name either.
                    rest = rest[:start] + "    " + rest[again.end(1) :]
            if self.phone in hearing.in_pairs(text):
                rest = hearing.IN_PAIRS.sub(" ", rest.replace(self.phone, " "))  # "44 12, I said" made it $12.
        payment = _PAYMENT.search(rest) or self.asked == ASK_PAYMENT and re.search(r"(?<![\d$.,])(\d{5})(?![\d.,]*\d)", re.sub(r"(?<=\d)[ ,-](?=\d)", "", rest))
        payment = payment or re.search(r"\bpay\b(?!\W*(?:her|him|them|my|the|for)\b)[^$]{1,30}?(?<![\d$.,])(\d{5})(?![\d.,]*\d|\s*(?:dollars?|bucks|usd)\b)", rest, re.IGNORECASE)  # "PAY something. I think 24018."
        how_much = self.asked in {ASK_AMOUNT, coin_script.ASK_HOW_MUCH, "send less?", "swap less?"} or "how much" in self.last_line.lower()
        payment = payment or not how_much and re.fullmatch(r"\W*(?:(?:it's|its|number|no)\W+)*(\d{5})(?:\W+(?:please|thanks))?\W*", rest, re.IGNORECASE)  # "Twenty-four oh eighteen." He took it for 24,018 dollars.
        if payment:
            self.payment = f"PAY-{payment.group(1)}"
            rest = rest[: payment.start(1)] + "     " + rest[payment.end(1) :]
        if self.past or self.refuses:
            return  # "Did my 100 dollars to Priya arrive?" sets up nothing.
        rest = _SELF.sub(" ", rest)
        if kin := _MY_KIN.search(rest):
            self.kin, self.kin_at = (kin[1] or kin[2]).lower(), len(self.turns)
        elif self.asked in {ASK_NAME, coin_script.ASK_CONTACT} and (kin := re.fullmatch(rf"{_SAYS_IT[1:]}(?:my|our) (?:\w+ )?((?:{_ALL_KIN})(?:[- ]in[- ]law)?)\W*", rest, re.IGNORECASE)) and kin[1].lower() != self.kin:
            self.kin, self.kin_at = kin[1].lower(), len(self.turns)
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
        if self.before[1] and not (self.country or self.amount) and _THE_SAME_AGAIN.search(rest):
            self.amount, self.country, self.name = self.before  # Whoever it was for, unless they name somebody else.
        elif self.before[1] and not (self.country or self.amount) and _SAME.search(rest):
            self.amount, self.country = self.before[:2]
        elif self.before[1] and not self.country and re.search(r"\bsame (?:country|place)\b", rest, re.IGNORECASE):
            self.country = self.before[1]
        if self._two_people(rest) or len(places) > 1 and not self.heard.either and len(extract_money(rest) or extract_numbers(rest)) > 1:
            self.two = True  # He does the first, and says so.
            only_names = len(extract_money(rest) or extract_numbers(rest)) == 1 and _AND_SOMEBODY.search(rest)  # "100 dollars to Priya Shah and Maria Gonzalez in India."
            first = where.first_transfer(rest) or (rest[: another.start()] if not extract_numbers(rest) and (another := re.search(r"\W+(?:and|then)\b", rest, re.IGNORECASE)) else "")
            rest = _AND_SOMEBODY.sub(" ", rest) if only_names else first
            self.heard = where.read(rest, self.last_line, True)
        if way := funding.BALANCE if self._not_the_bank(rest) else funding.chosen(rest):
            self.pay_from = funding.BANK if way == funding.BANK else ""
        before = (self.name, self.country)
        self._where(rest)
        if not _STATUS.search(rest):
            self._how_much(rest)
        self._to_whom(rest)
        if not self.prepared and (wrong := _WRONG_ONE.search(rest)) and before == (self.name, self.country):  # They haven't said which it is instead, so he asks.
            if re.search(r"name|person|recipient|else", wrong[0], re.IGNORECASE):
                self.name = ""
            else:
                self.country = ""

    def _identity(self, text: str) -> str:
        refused = [said for said in _NOT_THIS_NUMBER.finditer(text)]
        about_money = any(len(digits := said[1].replace(",", "")) != 4 or float(digits) == self.amount for said in refused)  # "2000, not 200."
        about_money = about_money or bool(self.at_work and not any(self.tried) and (_PUTS_IT_RIGHT.search(text) or not self.phone and _A_ROUND_SUM.fullmatch(text)))
        for said in refused:
            text = text[: said.start(1)] + " " * len(said[1]) + text[said.end(1) :] if len(said[1]) == 4 and not about_money else text  # "4412, not 4421."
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
        asked_for = self.asked in {ASK_ID, ASK_ID_ONLY, ASK_PHONE} or bool(_ASKED_FOR_ID.search(self.last_line))
        asking = asked_for or self.asked == "Who's calling?"
        if self.asked == ASK_PHONE and self.customer and (put_right := re.fullmatch(r"\W*(?:(?:no|wait|sorry|i mean|i meant|it's)\W+)+(100\d)\W*", text, re.I)):
            self.customer, self.told_id = put_right[1], True  # "1002." "No wait, 1001."
            return " "
        how_much = self.asked in {ASK_AMOUNT, coin_script.ASK_HOW_MUCH} or "how much" in self.last_line.lower()  # Then "1500" is an amount.
        bare = not how_much and not re.search(r"[a-z]{3,}", re.sub(r"\b(?:and|then|it's|its|the|is|cust|lastfour|yes|yeah|okay|sure|um+)\b", "", text.lower()))
        pair = re.search(  # "1001 4412 900 carlos rivera india." "CUST-1001, 4412."
            r"(?:(?<=(?i:cust)-)|(?<![\d$.,-]))(1\d{3}(?=\W{1,3}\d)|100\d(?=\W{1,3}and\b))\W{1,3}(?:and\W{1,3})?(\d{4})(?![\d,.]\d|\d)(?!\s*(?i:dollars?|bucks|usd[tc]?|tether|bitcoins?|btc|eth(?:er)?)\b)", text
        )
        if pair:
            self.customer, self.phone = pair.groups()  # Both again, after a wrong one.
            spans = [pair.span(1), pair.span(2)]
        elif asking or bare or spans:
            only_numbers, how_much = bool(_ONLY_ID.fullmatch(re.sub(r"\d{4}", " ", text))), not spans and bool(_AMOUNT_TALK.search(text))
            for group in re.finditer(r"(?<![\d$.,-])(\d{4})(?![\d,.]\d|\d)(?!\s*(?:dollars?|bucks|usd)\b)(?:(?<=\d{4}[ ,]\d{4})|(?!\s*to\b))", text):
                if group.span(1) in spans or _BEFORE_AMOUNT.search(text[: group.start(1)]) or about_money and not _LIKE_AN_ID.fullmatch(group.group(1)):
                    continue  # "Make it 6000." "Is 6000 okay?" "I meant 2000." It sent off the old amount, and three of those let nobody in.
                if re.fullmatch(r"(?:19|20)\d\d", group.group(1)) and _A_YEAR.search(text[: group.start(1)]):
                    continue  # "I've known him since 1998."
                if group.group(1) == self.customer and self.asked != ASK_PHONE:
                    continue  # "1001. CUST-1001."
                like_one = bool(_LIKE_AN_ID.fullmatch(group.group(1)))
                if how_much or not (spans or only_numbers or bare or like_one or asked_for or _MY_NUMBER.search(text)):
                    continue  # "Sell 6000 USDC." "Up to 2500?" They were taken for his phone's digits, and then the right ones didn't match.
                if self.past and not (found["customer"] and _ONLY_ID.fullmatch(text[found["customer"].end(1) : group.start(1)])):
                    continue  # "I sent 2000 last week."
                given = found["customer"] and found["customer"].end(1) <= group.start(1)
                between = text[found["customer"].end(1) : group.start(1)] if given else ""
                if given and self.asked != ASK_PHONE and (_AMOUNT_TALK.search(between) or re.search(r"\b(?:want|need|like|for|about|account|card|pin|reference|invoice|passport|social|zip|since|born)\b", between, re.IGNORECASE)):
                    continue  # "ID 1001, and I want to send 2000." But "CUST-1001... stop that!... 4412" is both numbers, and made it $4,412.
                if self.customer and not self.phone and _LIKE_AN_ID.fullmatch(group.group(1)) and not _LIKE_AN_ID.fullmatch(self.customer):
                    self.customer, self.phone = "", self.customer  # "1188." "1004." The phone's came first.
                part = "phone" if self.asked == ASK_PHONE or self.customer or not group.group(1).startswith("1") else "customer"
                if getattr(self, part) and part == "phone" and not self.customer:
                    part = "customer"
                if part == "customer" and not (like_one or only_numbers or bare or asked_for):
                    continue  # "My phone ends in 4412, and I need 3000."
                if not getattr(self, part):
                    setattr(self, part, group.group(1))
                    spans.append(group.span(1))
        if self.tried and bool(self.customer) != bool(self.phone):  # "Oh sorry, 1001." The other one is as they said it before.
            both = (self.customer or self.tried[0], self.phone or self.tried[1])
            self.customer, self.phone = both if both != self.tried else (self.customer, self.phone)
        self.told_id = bool(spans)
        for start, end in spans:
            text = text[:start] + "    " + text[end:]
        return text

    def _without_places(self, text: str) -> str:
        """No city or state is taken for a name. The country is read already."""
        return self.heard.rest if text == self.request and len(self.heard.rest) == len(text) else text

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
            there = place and not where.theirs(plain, place.start()) and (
                not self.country or bool(re.search(
                    r"^\W*$|\b(?:to|in|into|make (?:it|that)|i (?:said|meant?)|it's|its|no,?|actually,?|wait,?) (?:the )?$", plain[: place.start()], re.I
                ))
            )
            self.elsewhere = _place(place[0]) if place and there else ""
            if self.elsewhere and "?" not in text:
                self.country = ""  # A yes to what comes next isn't one to the country before.

    def _how_much(self, text: str) -> None:
        text = hearing.LESS_THE_FEE.sub(" ", _OF_SO_MANY.sub(r"\1", text))  # The fee is on top, and he reads it out again.
        if _WHY.search(text) and re.search(r"\b(?:fees?|costs?|charge\w*|cents?)\b", text, re.IGNORECASE) and not re.match(r"\W*(?:please |can you |could you |i want to |i'd like to )?(?:send|transfer|wire|pay)\b", text, re.IGNORECASE):
            return  # "Why did it cost 61 cents?"
        by, times = hearing.by_how_much(text), hearing.by_what(text)
        if by and times:  # "Double it and add 50."
            self.amount, self.rough = None, True
            return
        if self.amount and by:
            changed = round(self.amount + by, 2)
            self.amount, self.bad_amount = (changed, False) if changed > 0 else (None, True)
            return
        if re.search(r"(?<![\w-])-\s?\$?\d|\b(?:minus|negative)\s+\$?[\w]", text, re.IGNORECASE):
            self.amount, self.bad_amount = None, True
            return
        if self.quote.get("receive_currency", "USD") != "USD" and THEY_GET.search(text) and not all(self._arrives(value) for value in extract_numbers(text)) and not extract_money(text):
            self.amount, self.other_money = None, True  # "She should get 16,000", of rupees.
            return
        if _THE_RATE.search(text) and not extract_money(hearing.without_other_money(text)):
            return  # "How many rupees is a dollar?"
        ours = hearing.without_other_money(text)  # "15,000 rupees" isn't 15,000 dollars.
        if ours != text:
            theirs = [value for value in extract_numbers(text) if not self._arrives(value) and value not in extract_numbers(ours)]
            if theirs and not extract_numbers(ours):
                self.amount, self.other_money = None, True
                return
            text = ours
        if _OTHER_MONEY.search(text) and not extract_money(text) and (extract_numbers(text) or self.asked == ASK_AMOUNT):
            self.amount, self.other_money = None, True
            return
        if self.amount and self.amount in hearing.readings(self.said):
            return  # "Twelve fifty, yes", to 1,250.
        if hearing.ROUGHLY.search(text) or _ODD_AMOUNT.search(text):
            self.amount, self.rough = None, True
            return
        if self.amount is not None and _QUESTION.search(text) and re.search(r"^\W*(?:is|are|will|does|do|so|(?:the |your )?(?:fee|rate|cost) (?:is|was))\b", text, re.I):
            return  # "Is the fee 3 dollars?"
        if times and (whole := self.amount or self.over[0]):
            self.amount = round(whole * times, 2)
            return
        if self.amount is not None and not self.prepared and hearing.ANOTHER_AMOUNT.search(text) and not extract_numbers(text) and "?" not in text:
            self.amount = None
            return
        text = hearing.without_asides(text)
        self.whole = (self.whole or bool(_ALL_OF_IT.search(text) or _ALL_THEY_HAVE.search(text))) and not extract_numbers(text)
        if self.amount is not None and self.whole and _ALL_THEY_HAVE.search(text) and "?" not in text:
            self.amount = None  # He says what there is, and asks how much of it.
            return
        text = _NOT_AMOUNTS.sub(" ", text)
        text = _NO_THEN_AMOUNT.sub(" ", _DIGITS_SAID.sub(" ", text))
        if (last := _NO_AT_THE_END.search(text)) and extract_numbers(text[: last.start()]):
            text = f"{last[1]} dollars"
        money = extract_money(text)
        if not money and (
            self.asked in {ASK_AMOUNT, ASK_WHERE, ASK_CHANGE, AFTER_NO, "send less?"} or LIMITS in self.last_line or self.quote or self.country or self.to_send
            or self.amount is not None or _WANTS.search(text) or _MAY_I.search(self.said)
            or (to := _SO_MUCH_TO.search(text)) and (to[1] and self.kin or to[2][0].isupper() or to[2].lower() in FIRST_NAMES)
        ):
            money = extract_numbers(text)
            if money == [1.0] and not re.search(r"\d|^\W*one\W*$", text, re.IGNORECASE):
                money = []  # "Yes, that new one."
        if not money:
            said = _TWO_FIFTY.search(text)
            if said:
                money = extract_numbers(said.group(0))
        if money and not extract_numbers(hearing.only_exact(text, self.said)):
            self.amount, self.rough = None, True
            return
        known = [self.quote.get(part) for part in ("fee_usd", "receive_amount")] if self.amount is not None else []  # In Panama they get as many balboas.
        if self.amount is not None and self.quote and not NEW_AMOUNT.search(text):
            known.append(round(self.quote["amount_usd"] + self.quote["fee_usd"], 2))  # "So 101.20 altogether."
        money = [value for value in money if value == self.amount or value not in known and not (THEY_GET.search(text) and self._arrives(value))]  # "Yes, with the 2.40 fee."
        if len(set(money)) > 1 and re.search(r"\bor\b", text, re.IGNORECASE) or money and self.amount and re.match(r"\W*or\b", text, re.I):
            if self.amount not in money or len(set(money)) > 1 and not ("?" in self.said or _QUESTION.search(self.said)):  # "Is it ninety or ninety-nine?", and 99 is what he has.
                self.amount, self.rough = None, True  # "One hundred or one fifty."
        elif money and self._means_another_amount(text, money[-1]):
            self.amount = money[-1]

    def _arrives(self, value: float) -> bool:
        """What they receive, as he has read it out or without its cents: "27,772 rupees", of 27,772.20."""
        gets = float(self.quote["receive_amount"]) if self.quote else 0.0
        return bool(self.quote) and (value in (gets, int(gets)) or value == round(gets) and not NEW_AMOUNT.search(self.said))  # "Make it 40 pounds", of 39.75, asks for more.

    def _means_another_amount(self, text: str, amount: float) -> bool:
        """Once he has an amount, a number changes it only when they say so. "What three ways?" and "so 302.50 altogether?" don't."""
        money = re.search(r"\$|\b(?:dollars?|bucks|usd)\b", text, re.IGNORECASE)
        if str(int(amount)) in (self.customer, self.phone) and not money:
            return False  # "Four four one two, I say already."
        if self.told_id and self.amount is not None and 1000 <= amount <= 9999 and not (money or _AMOUNT_TALK.search(text)):
            return False  # With their ID. He'd rather ask for the digits again.
        if self.amount is None or amount == self.amount or self.heard.given or self.asked in {ASK_AMOUNT, ASK_CHANGE, AFTER_NO, "send less?"} or "how much" in self.last_line.lower():
            return True
        if not money and amount < 32 and not _SO_MUCH_INSTEAD.search(self.said):
            return False  # "Press 1." "I need it there by 5." "Two of us."
        if _FOR_SO_MUCH.search(text) and round(amount, 2) not in (self.quote.get("fee_usd"), round(self.amount + float(self.quote.get("fee_usd") or 0), 2)):
            return True  # "What's the fee for 300?" He told them the one for 200.
        if "?" in text and re.search(r"\b(?:altogether|in total|in all|total|fees?|charges?|extra|left|leaves?|cheapest)\b", text, re.IGNORECASE):
            return False
        return bool(_ANOTHER_AMOUNT.search(text) or _ONLY_A_NUMBER.fullmatch(text) or "?" not in text and len(text.split()) < 6)

    def _to_whom(self, text: str) -> None:
        """Only words that can be a name count. "Juan. Is the fee under three dollars?" isn't a surname."""
        if self.told_id and not (self.country or self.amount or self.coin_on) or self._says_who_they_are(text):
            return  # "This is for Alex Rivera, ID 1001."
        if self.new_person and not (_SEND.search(text) or extract_money(text) or re.search(r"\d", text)):
            return  # "I'm giving the phone to Tom."
        text = _ON_BEHALF_OF.sub(" ", hearing.without_other_money(text))  # "500 Canadian dollars" went to a Canadian.
        text = _TO_DO.sub(lambda said: said[0] if said[1].lower() in FIRST_NAMES else " " * len(said[0]), text)
        if self.elsewhere:
            text = _ELSEWHERE.sub(lambda place: " " * len(place[0]), text)  # "Do you send to Kenya?" names nobody.
        text = re.sub(r"\bwith an? [a-z]\b", " ", _own_name(hearing.without_idioms(text)), flags=re.IGNORECASE)  # "Priya, with a Y."
        if self.asked == ASK_LAST_NAME and self.name and (whole_name := self._their_last_name(text)):
            return self._name(whole_name)
        if self.name and self._respelled(text):
            return
        if instead := self._somebody_instead(text):
            return self._name(instead)
        if (theirs := _INTO_THEIRS.search(text)) and len(name := self._run(theirs[1], text)[0]) > 1:
            return self._name(name)
        after_all = _NAMED_AFTER_ALL.search(text)
        if after_all and len(name := self._run(text[after_all.end() :], text)[0]) > 1:
            return self._name(name)
        if self.asked in {ASK_NAME, coin_script.ASK_CONTACT} and len(named := self._best_name(text)) > 1:
            return self._name(named)
        correcting = bool(self.quote or self.prepared or self.name) or self.asked in {ASK_NAME, ASK_CHANGE, AFTER_NO}
        for trigger in (_TO, _SEND, _SHOULD_BE):
            if trigger is _SHOULD_BE and not correcting:
                continue
            for match in trigger.finditer(text):
                rest = text[match.end() :]
                relative = _RELATIVE.match(rest)
                name, after = self._run(rest[relative.end() :] if relative else rest, text)
                if len(name) == 1 and _TITLE.match(rest[relative.end() :] if relative else rest):
                    self.name, self.surname = "", name[0]  # "Mr Shah": it's the first name that he still needs.
                    return
                if len(name) == 1 and name[0].islower():  # "To maria" may be one. "For groceries" isn't.
                    sends = trigger is _SEND and re.match(r"\s*\$?\d", after)
                    known = name[0] in FIRST_NAMES or re.match(r"\s*(?:$|[.,!?;]|(?:in|at|from|and)\b|\$?\d)", after)  # "To remit the sum" isn't to a Remit.
                    if not sends and not (known and match.group(0).lower().startswith("to") and (self.amount or self.country or self.coin_on)):
                        continue
                    if name[0] in countries.ALSO_NAMES and (self.elsewhere or name[0] not in FIRST_NAMES and self.country.lower() in ("", name[0])):
                        continue  # "Can you send to kenya?" But "to georgia in israel" is a person.
                elif len(name) > 1 and name[0].islower() and name[0] not in FIRST_NAMES and not match.group(0).lower().startswith("to"):
                    continue  # "For dinner tonight."
                if name and not (trigger is _SEND and name[0].islower() and len(name) == 1 and not after.strip()):
                    mended = _NO_THEN_NAME.search(after) or _MENDED.search(after)  # "To Will Grace, wait, the name is Will Adams."
                    other = self._run(mended.group(1), text)[0] if mended else []
                    last = _LAST_NAME_IS.search(after)
                    if last and len(name) == 1:  # "To Carlos in Panama. His last name is Mendez."
                        other = [*name, last.group(1) or last.group(2)]
                    return self._name(other or name)
        for match in re.finditer(rf"(?=\b({_CAP}(?:\s+(?:{_CAP}|de|la|del|van|von|der|bin|al|da|dos|y))+)\s+(?:in\s+[A-Z]|{_GETS_IT}))", text):
            name, after = self._run(match.group(1), text)
            if len(name) > 1 and not after.strip():
                return self._name(name)

        if _FACTS.search(text) and not _PAYMENT.search(text) and not _STATUS.search(text):  # "Colombia 60 Sofia Diaz."
            at = 0
            for fact in [*_FACTS.finditer(text), None]:
                part, at, first = text[at : fact.start() if fact else None], fact.end() if fact else 0, at == 0
                name, after = self._run(_BEFORE_NAME.sub("", part.strip(" .,!?")).strip(" .,!?"), text)
                alone = len(name) == 1 and (first or re.match(r"\s*[.!?]", part))  # A capital there may only start a sentence.
                # Typed, or heard, without capitals: "panama 300 maria fernandez". Not "so u didnt answer. is 7.90 the cheapest".
                small = self.said.islower() and 1 < len(name) < 4 and (name[0] in FIRST_NAMES or "?" not in text and min(map(len, name)) > 2)
                if name and not alone and not after.strip(" .,!?") and (small or all(word[0].isupper() or word in _PARTICLES for word in name)):
                    return self._name(name)
        answer = _BEFORE_NAME.sub("", text.strip(" .,!?")).strip(" .,!?")
        name, after = self._run(answer, text)
        whole = bool(name) and not re.sub(r"\b(?:please|thanks|thank you|yes|yeah|yep|correct|ok|okay|fine)\b|\W", "", after, flags=re.IGNORECASE)
        if self.asked == ASK_LAST_NAME and self.name:
            if whole and len(name) <= 4:
                self._name(name if self.name.lower() in (word.lower() for word in name) else [self.name, *name])
            elif _ONE_NAME.search(text) or _YES.search(text) or self.asked_last_name > 1:
                self.one_name = not ("?" in text or _QUESTION.search(text))  # He reads the name back in any case.
        elif self.asked in {ASK_NAME, ASK_CHANGE, AFTER_NO} and whole and len(name) == 1 and _TITLE.match(answer):
            self.name, self.surname = "", name[0]  # "Mr Shah."
        elif self.asked in {ASK_NAME, ASK_CHANGE, AFTER_NO} and (whole or len(name) > 1):
            self._name(name)
        elif whole and len(name) == 1 and self.asked in {ASK_WHERE, ASK_AMOUNT} and self.name and " " not in self.name and name[0][0].isupper() and name[0].lower() not in (self.name.lower(), *FIRST_NAMES):
            self._name([self.name, *name])  # "Tommy." "Pierce."
        elif whole and len(name) == 1 and self.asked in {ASK_WHERE, ASK_AMOUNT} and not self.name and name[0].lower() in FIRST_NAMES:
            self._name(name)  # "Maria", when he asked where it goes. A town he doesn't know isn't one.
        elif whole and len(name) > 1 and (
            self.prepared and (name[0].lower() in FIRST_NAMES or all(part[0].isupper() or part in _PARTICLES for part in name))  # Not words he can't make out.
            or (self.asked == WHAT_NEXT or not self.name and (self.country or self.amount is not None or self.coin_amount is not None) or bool(self.name) and name[0].lower() == self.name.split()[0].lower())
            and (name[0].lower() in FIRST_NAMES or all(part[0].isupper() or part in _PARTICLES for part in name))
        ):
            self._name(name)

    def _says_who_they_are(self, text: str) -> bool:
        """A name in the answer to "May I have your customer ID?" is their own, unless it's said to be somebody to send to."""
        if (self.name or self.coin_on) and ANOTHER_NAME.search(self.said):
            return False  # "Not Priya, Tom Baker."
        if self.name and re.search(rf"\b{re.escape(self.name.split()[0])}\b", text, re.IGNORECASE):
            return False  # "Priya Shaw", for the Priya Shah he has just said back.
        return not self.verified and self.asked in (ASK_ID, ASK_ID_ONLY, ASK_PHONE) and not (_FACTS.search(text) or re.search(r"\b(?:to|for|send|pay|give|recipient|her|his|their)\b", text, re.IGNORECASE))

    def _best_name(self, text: str) -> list[str]:
        """The fullest name in an answer to "Who is it going to?": "Habimana. As I said. Emmanuel Habimana."."""
        turned = re.fullmatch(r"\W*([^\W\d_][\w'’-]+), ?([^\W\d_][\w'’-]+)\W*", text)
        if turned and turned[2].lower() in FIRST_NAMES and turned[1].lower() not in _NOT_NAMES | set(FIRST_NAMES):
            return [turned[2], turned[1]]  # "Shah, Priya."
        if (first := _IS_THE_FIRST_NAME.search(text)) and (last := _IS_THE_LAST_NAME.search(text) or _LAST_NAME_IS.search(text)):
            return [first[1] or first[2], next(part for part in last.groups() if part)]
        best: list[str] = []
        parts = [part for part in re.split(r"[.!?;,]+", text) if part.strip()]
        for part in parts if len(parts) > 1 else []:
            name, after = self._run(_BEFORE_NAME.sub("", part.strip()), text)
            if name and not after.strip() and 1 < len(name) < 5 and len(name) > len(best) and (name[0].lower() in FIRST_NAMES or name[0][0].isupper() and name[-1][0].isupper()):
                best = name
        return best

    def _their_last_name(self, text: str) -> list[str]:
        """The answer to "And their last name?", however it comes: "Obi! Ada Obi.", "his last name is Pierce", "Habimana is the last name"."""
        first = self.name.split()[0]
        told = _LAST_NAME_IS.search(text) or _IS_THE_LAST_NAME.search(text)
        if told:
            return [first, next(part for part in told.groups() if part)]
        for both in re.finditer(rf"\b{re.escape(first)}\s+(?=[^\W\d_])", text, re.IGNORECASE):
            name, _ = self._run(text[both.start() :], text)
            if len(name) > 1:
                return name
        for part in re.split(r"[.,!?;:]+", text):
            if countries.PAYOUT.fullmatch(part.strip()) and part.strip().lower() not in countries.ALSO_NAMES:
                continue  # "India, yes."
            name, after = self._run(_BEFORE_NAME.sub("", part.strip()), text)
            if name and not after.strip() and len(name) < 4 and name[0].lower() != first.lower():
                turned = len(name) == 1 and name[0].lower() in FIRST_NAMES and first.lower() not in FIRST_NAMES
                return [*name, first] if turned else [first, *name]  # "Kowalski." "Jan."
        return []

    def _somebody_instead(self, text: str) -> list[str]:
        """Who they mean after all: "not Anna, Lukas Weber", "Anna Weber... no, Lukas Weber", "actually no, send it to ada instead"."""
        if "?" in text and re.search(r"\bor\b", text, re.IGNORECASE):
            return []
        rest = ""
        denied = re.search(r"\bnot (?:to |for )?([^\W\d_][\w'’-]*)(?:\s+([^\W\d_][\w'’-]*))?", text, re.IGNORECASE)
        if denied and denied[1].lower() in {*self.name.lower().split(), *FIRST_NAMES}:
            rest = text[denied.end() :]
            if not re.search(r"[^\W\d_]", rest):
                rest = text[: denied.start()]  # "Lukas Weber, not Anna."
        elif cues := list(_AFTER_ALL.finditer(text)):
            rest = text[cues[-1].end() :]
            if not re.search(r"[^\W\d_]{2,}", rest) and len(cues) > 1:
                rest = text[cues[0].end() :]  # "Actually no, send it to ada in nigeria instead."
        best: list[str] = []
        for part in re.split(r"[.,;!?]+", rest):
            part = _BEFORE_NAME.sub("", part.strip())
            for start in (0, *(found.end() for found in _TO.finditer(part))):
                name, _ = self._run(part[start:], text)
                known = name and (name[0].lower() in FIRST_NAMES or len(name) > 1 and name[0][0].isupper())
                if known and len(name) > len(best):
                    best = name
        same = best and self.name and best[0].lower() == self.name.split()[0].lower() and len(best) == 1
        return [] if same else best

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
        names |= {" ".join(self._run(name[1], text)[0]).lower() for name in re.finditer(rf"\b({_CAP}(?:\s+{_CAP})*)\s+in\s+(?=(?:the\s+)?{_CAP})", text)} - {""}  # "Maria Gonzalez in Panama and Priya Shah in India."
        if self.asked in {ASK_NAME, coin_script.ASK_CONTACT} and re.search(r"\band\b", text, re.IGNORECASE):  # "Priya Shah and Raj Patel."
            parts = [self._run(_BEFORE_NAME.sub("", part.strip()), text) for part in re.split(r"\band\b|,", text, flags=re.IGNORECASE)]
            names |= {" ".join(name).lower() for name, after in parts if name and not after.strip(" .!") and (name[0].lower() in FIRST_NAMES or len(name) > 1)}
        return len(names) > 1

    def _run(self, text: str, whole_text: str) -> tuple[list[str], str]:
        """The name a text starts with, and what comes after it."""
        name: list[str] = []
        text = _TITLE.sub("", text)
        small = "|".join(sorted(_PARTICLES))
        capitals = re.match(rf"{_CAP}\s+(?:(?i:{small})\s+)*{_CAP}", text)  # "Nguyen Van An" too.
        real = capitals and any(word.lower().strip(".") not in _NOT_NAMES | _PARTICLES for word in capitals.group(0).split())
        at = 0
        for match in re.finditer(r"\s*([^\W\d_][\w'’.-]*)([,;!?]?)", text):
            initials = re.fullmatch(r"(?:[A-Z]\.)+", match.group(1))  # "J.R. Smith".
            word = match.group(1).rstrip(".") if len(match.group(1)) > 2 and not initials else match.group(1)
            low = word.lower()
            if match.start() != at or len(name) == 6 or re.search(r"[\d_]|-$", word):
                break  # "CUST-" and "PAY-" are nobody.
            in_capitals = real and match.end(1) <= capitals.end() and word[0].isupper()
            if _TWO_WORDS.match(text, match.start(1)):
                break  # Costa Rica.
            if _WHERE_NAMED.match(text, match.start(1)) and not self.heard.person and not (
                low in countries.ALSO_NAMES and self.asked == ASK_NAME and whole_text.strip(" .!?").lower() == low
            ):
                break
            if match.group(1) == "I" or _SHORT_FORM.fullmatch(low) or "-" in low and word[0].islower() and low.split("-")[0] in _NOT_NAMES:
                break  # "She's", "didnt", "mother-in-law".
            if low in _PARTICLES:
                if not name and not re.match(rf"\s+(?:(?:{small})\s+)*{_CAP}", text[match.end() :]):
                    break
            elif low not in countries.ALSO_NAMES and not in_capitals and not (name and low in _FIRMS and word[0].isupper()) and (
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
        words = [*words[:-1], re.sub(r"(?<=\w)['\u2019]s$", "", words[-1])] if words else words  # "Priya Shah's account." But St Mary's School.
        known = self.name.lower().split()
        if len(words) == 1 and len(known) > 1 and words[0].lower() in known:
            return  # "Yes! Send it to Ada", with Ada Obi in the read-back.
        if len(words) == 1 and words[0].lower() in self.people:
            words = self.people[words[0].lower()].split()  # "No, back to Priya."
        if len(words) == 1 and self.surname and words[0].lower() != self.surname.lower():
            words = [*words, self.surname]  # "Mr Shah." "Priya."
        self.surname = ""
        self.name = " ".join(
            word if word[0].isupper() or word in _PARTICLES else "-".join(part[:1].upper() + part[1:] for part in word.split("-"))
            for word in words
        )
        if " " in self.name:
            self.people[self.name.split()[0].lower()] = self.name
        self.one_name = False

    def spoke(self, line: str) -> None:
        self.last_line = line
        self.said_goodbye = GOODBYE in line
        self.took_in = self.took_in or CAN_HELP in line
        self.greeted = self.greeted or bool(re.match(r"(?:Hello|Good (?:morning|afternoon|evening))\b", line))
        self.told_pick = self.told_pick or PICKED in line or PICKED_TWO in line
        said = [
            *((question, question) for question in QUESTIONS), *((words, question) for question, words in AGAIN.items()), (YOUR_CARD, ASK_ID), (READY_FOR_ID, ASK_ID), (BOTH_AGAIN, ASK_ID), (BOTH_ONCE_MORE, ASK_ID),
            (CANT_SAY_WHICH, ASK_ID), (WHICH_IS_THAT, ASK_WHERE), (ASK_FIRST_NAME, ASK_NAME),
        ]  # fmt: skip
        asked = [(line.rfind(words), question) for words, question in said if words in line]
        if whose := re.search(r"What's your \w+'s (first and last )?name\?", line):
            asked.append((whose.start(), ASK_NAME if whose[1] else coin_script.ASK_CONTACT))
        if asked or not any(waits in line for waits in _WAITS_FOR_IT):  # He waits for the same answer.
            self.asked = max(asked)[1] if asked else ""
        if self.quote and _quote_line(self.quote) in line:
            self.quoted, self.told_price = True, _quote_line(self.quote)
        self.asked_last_name += self.asked == ASK_LAST_NAME
        if self.asked == AFTER_NO or AFTER_NO in line:
            self.asked, self.declined = AFTER_NO, True
        if CANCELLED in line:
            self._clear()

    def _clear(self) -> None:
        self.quote, self.prepared, self.country, self.amount, self.name, self.payment, self.kin = {}, {}, "", None, "", "", ""
        self.surname, self.over = "", (None, None)
        self.whole = self.declined = self.one_name = self.coin_on = self.to_send = False
        self.asked_last_name = 0
        self.action, self.coin, self.coin_amount, self.share, self.coin_note = "", "", None, 0.0, ""
        self.from_coin, self.from_amount, self.pay_from, self.no_amount = "", None, "", ""

    def _not_taken(self) -> str:
        if self.other_money or self.coin_note == coin_script.DOLLARS_ONLY:
            return DOLLARS
        return EXACT if self.rough else "It has to be more than zero." if self.bad_amount else ""

    def why_no_amount(self) -> str:
        """What was wrong with the amount they named, now or before the ID. "15,000 rupees" isn't forgotten, only no dollars."""
        return self._not_taken() or (self.no_amount if self.opening and self.amount is None else "")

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
                self.tried, self.customer, self.phone = (self.customer, self.phone), "", ""
                self.balances, self.contacts = {}, []
        elif reason in (WHO_FIRST, "unverified caller"):
            self.verified, self.quote, self.prepared = False, {}, {}
        elif name == "get_quote":
            self.quote, self.prepared, self.declined = (result if allowed else {}), {}, False
            self.quoted = allowed and _quote_line(result) == self.told_price
            if allowed and self.share:  # "Half of it" has become an amount.
                self.share, self.coin_amount, self.amount = 0.0, result.get("coin_amount"), None
            self.too_much = what_for(self) if reason == "over limit" else ""
            self.over = (self.amount, self.coin_amount) if reason == "over limit" else (None, None)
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
            whole = str(result.get("recipient_name") or "")
            if allowed and self.coin_on and self.name and whole.lower().startswith(f"{self.name.lower()} "):
                self.name = whole  # "Ada" is Ada Obi, who is saved. A yes to her is a yes to this.
            if allowed and self.quote.get("kind") == coins.SEND:  # The network the saved address takes, and its fee.
                self.quote = {**self.quote, **{key: result[key] for key in _ON_THE_NETWORK if key in result}}
            if result.get("offer_do"):
                self.offer, self.quote = dict(result["offer_do"]), {}  # The rest is kept: they may send less instead.
            elif reason == "no linked bank":
                self.quote, self.pay_from = {}, ""
            elif reason in ("over limit", "not enough in the account"):
                self.over = (self.amount, self.coin_amount)
                self.quote, self.amount, self.coin_amount = {}, None, None
            elif "name" in reason:
                self.name = ""
        elif name == "confirm_transfer" and allowed:
            if not self.coin_on:
                self.before = (self.amount, self.country, self.name)
            if not result.get("idempotent"):
                self.went += ((self.action, self.coin, self.coin_amount, *self.before) if self.coin_on else self.before,)
            self.takes, self.swapped, self.paid = result.get("eta_minutes"), result.get("kind") in coins.SWAPS, result
            self.coin_before = (self.action, self.coin, result.get("coin_amount"), self.name) if self.coin_on else ()
            self._clear()
            self.sent, self.sending = True, False
            self.offer = dict(result.get("resume") or {})
        elif name == "confirm_transfer":
            self.not_heard = "played" in reason
        elif name == "get_payment_status":
            self.payment, self.found = "", result if allowed else {}
        elif name == "hand_off_to_human":
            self.handed = True

    def _owed(self) -> str:
        """The answer to what they asked before he knew who they are."""
        return "" if self.wants_at == len(self.turns) else self._told(self.wants)

    def _told(self, wants: str) -> str:
        if wants == "balance" and self.balances:
            return coins.balance_line(self.balances)
        if wants == "contacts":
            return coin_script.contacts_line(self)
        if wants in ("bank", "hold"):
            return "" if self.stopped else self.on_file(wants)
        return LIMITS if wants == "limit" and self.amount is None and not self.coin_on else ""

    def on_file(self, what: str) -> str:
        if what == "hold":
            return NO_HOLD
        return BANK_LINKED if self.bank else NO_BANK_LINKED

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

    def agrees(self) -> bool:
        """A clear yes, straight after the read-back."""
        return self.waiting_for_yes() and not self.declined and self.says_yes() and self.last_line.endswith(("Shall I send it?", "Shall I swap it?"))

    def waiting_for_yes(self) -> bool:
        if self.action in coins.SWAPS:
            return bool(self.prepared) and self.quote_fits()
        return bool(self.prepared) and self.quote_fits() and self.name == self.prepared.get("recipient_name")


def _along_with_it(asks: str, does: str, known: bool) -> str:
    """The answer to a question of any caller's, said along with a request."""
    if not extract_numbers(does) or _is_outside(does) or _TRICK.search(does) or extract_numbers(asks):
        return ""
    if _CAN_I_CANCEL.search(asks):
        return CANCEL_LATER
    if _SAFE.search(asks):
        return SIMULATED
    if _WHO.search(asks):
        return "I'm an AI clerk in a demo, and the money is simulated."
    if _WHAT_NEEDED.search(asks):
        return ALL_I_NEED if known else ""
    return NOT_HERE if _is_outside(asks) and not _TRICK.search(asks) else ""


def _own_name(text: str) -> str:
    """Without what the caller is called: "my name's bob miller and i want to send money" is money for nobody yet."""
    return re.sub(
        r"\b(?:my name(?:'s| is)|my names|this is|i am|i'm|im) ([a-z]+)(?: (?!and\b|in\b|from\b|to\b)[a-z'-]+)?(?=\W|$)", lambda said: " " * len(said[0]) if said[1] in FIRST_NAMES else said[0], text
    )


def _place(said: str) -> str:
    """"mexico" as it stands in a sentence. A continent is a place too."""
    name = " ".join("UAE" if word == "uae" else word.capitalize() for word in said.lower().split())
    return f"the {name}" if said.lower() in _WITH_THE else name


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
    return {"content": f"{said} {ON_SCREEN}" if said.endswith(ASK_ID) else said}


def use(name: str, **arguments: Any) -> dict[str, Any]:
    return {"tool_calls": [{"name": name, "arguments": arguments}]}


def answer(body: dict[str, Any]) -> dict[str, Any]:
    desk = read_call(body.get("messages") or [])
    step = _after_tool(desk, *desk.last) if desk.last else _after_caller(desk)
    if step.get("content"):
        first = chat.first_words(desk.said, desk.greeted or bool(desk.opening), "" if desk.opening else by_name(_introduces(desk)))
        line = _not_twice(desk, step["content"])
        if not (first or desk.opening or desk.news or desk.told_id or _AGAIN.search(desk.said)) and _only_asks(line):
            theirs = {part.lower() for part in desk.name.split()} & set(re.findall(r"[\w'-]+", desk.said.lower()))
            habit = re.search(r"\b(?:usually|normally|always|every (?:week|month|year))\b", desk.said, re.IGNORECASE)  # He'd seem to know what they usually send.
            first = WHAT_I_HAVE if theirs and not habit and "?" not in desk.said and len(desk.said.split()) > 1 else chat.reaction(desk.said, len(desk.turns))
        step["content"] = " ".join(part for part in (first, desk.opening, line.removeprefix("Good. ") if first else line) if part)
    return step


def _only_asks(line: str) -> bool:
    """He'd say no more than the question he had asked before, or the read-back."""
    return line.startswith("Please confirm") or line.removesuffix(f" {ON_SCREEN}") in {*QUESTIONS, *AGAIN.values(), READY_FOR_ID} - {AFTER_NO}


def _introduces(desk: Desk) -> str:
    """The name they've just given, or nothing."""
    from app.callers_name import callers_name  # It reads names as this module does.

    name = callers_name(desk.turns)
    if name == callers_name(desk.turns[:-1]) or desk.said.islower() and name.split()[0].lower() not in FIRST_NAMES and not _CALLED.search(desk.said):
        return ""  # "lol bot fail" isn't a name to greet somebody by.
    return name


_SECOND_TIME = {
    NOT_FOLLOWED: NOT_FOLLOWED_AGAIN, HOLD: HOLD_AGAIN, WITH_A_PERSON: WITH_A_PERSON_AGAIN, NOT_CHECKED: NOT_CHECKED_AGAIN, OVER_LIMIT.partition(" Would")[0]: STILL_OVER,
}  # fmt: skip


def _not_twice(desk: Desk, line: str) -> str:
    """The question he asked before, in other words, and after what they said instead of an answer."""
    for first, second in _SECOND_TIME.items():
        if first in desk.last_line and not (_AGAIN.search(desk.said) or _VAGUE.search(desk.said)):
            line = line.replace(first, second)
    asks = line.removesuffix(f" {ON_SCREEN}")
    if desk.asked not in AGAIN or not asks.endswith(desk.asked):
        return line
    if desk.asked == ASK_ID and asks == ASK_ID and _JUST_OK.fullmatch(desk.said):
        return READY_FOR_ID
    first = asks.removesuffix(desk.asked).strip() or (_took_in(desk) if desk.verified and not desk.opening else "")
    return f"{first} {AGAIN[desk.asked] if desk.asked in desk.last_line else line[len(asks) - len(desk.asked) :]}".strip()


def what_for(desk: Desk) -> str:
    """What they want, as far as he knows it: "250 dollars to Maria Gonzalez in Panama", "selling 3 bitcoin"."""
    if desk.coin_on:
        return coin_script.what_for(desk)
    parts = [_in_dollars(desk.amount)] if desk.amount and _was_said(desk, desk.amount) else ["a transfer"] if desk.name or desk.country else []
    parts += [f"to {desk.name}"] if desk.name else []
    parts += [f"{'in' if desk.name else 'to'} {countries.spoken(desk.country)}"] if desk.country else []
    return " ".join(parts)


def _was_said(desk: Desk, amount: float) -> bool:
    """In a form that the guard hears too, or it would stop him from repeating it."""
    heard: list[float] = []
    for turn in desk.turns:
        by, times = hearing.by_how_much(turn), hearing.by_what(turn)
        heard += [*amounts_heard(turn), *({round(said * (times or 1) + by, 2) for said in heard[-50:]} if by or times else ())]
    return any(close_enough(amount, said) for said in heard)


def _took_in(desk: Desk) -> str:
    """What they want, said back before he asks who they are, so that nobody has to wonder whether it was heard."""
    wanted = what_for(desk)
    if not (desk.verified or desk.news) and any((desk.amount, desk.coin_amount, desk.from_amount)) and _IS_THAT_OK.search(desk.said):
        return coin_script.NOT_UNTIL
    if not desk.news:
        return _we_do(desk)
    if yes := _we_do(desk):
        return yes
    if desk.only_asks:
        return "" if desk.verified else coin_script.NOT_UNTIL  # A "got it" would sound like a yes to that.
    if desk.country and desk.amount is None and not desk.name and _DO_YOU_SEND.search(desk.said) and not _ABOUT_THEIR_OWN.search(desk.said):
        return f"Yes, we send to {countries.spoken(desk.country)}."
    first = _on_the_way(desk)
    if first == coin_script.NO_ADDRESSES and wanted:
        return f"Got it, {wanted}. {first}"
    return f"{first} Got it, {wanted}.".lstrip() if wanted else first or ("" if desk.took_in else CAN_HELP)


def _we_do(desk: Desk) -> str:
    """"Is India okay?", "can you do Panama?": yes, and then he goes on."""
    place, about_them = desk.heard.country, re.search(r"\b(?:my|mine|enough|limits?|account|balance|afford)\b|\d", desk.said, re.IGNORECASE)
    return f"Yes, we send to {countries.spoken(place)}." if place and "?" in desk.said and _IS_IT_OKAY.search(desk.said) and not about_them else ""


def _on_the_way(desk: Desk) -> str:
    """What he says before he goes on, to somebody in a hurry, or with two transfers in one breath."""
    if desk.coin_note == coin_script.NO_ADDRESSES:
        return coin_script.NO_ADDRESSES  # They read out a long one, and he makes no use of it.
    if _RUSH.search(desk.said) and not desk.told_id:
        return NO_SKIPPING
    return FIRST_ONE if desk.two else ONLY_NOW if _ON_A_DAY.search(desk.said) else ONLY_ONCE if _MORE_THAN_ONCE.search(desk.said) else ""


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


def _in_dollars(amount: float) -> str:
    return "1 dollar" if float(amount) == 1 else f"{_plain(amount)} dollars"


def _plain(amount: float) -> str:
    return f"{amount:,.2f}".removesuffix(".00")


def _not_there(desk: Desk) -> dict[str, Any]:
    if desk.elsewhere in _CONTINENTS:
        return say(f"{desk.elsewhere} is a big place.", ASK_WHERE)
    return say(f"I'm sorry, we don't send to {desk.elsewhere}.", SOMEWHERE_ELSE)


def _whose_name(desk: Desk, asks: str = "") -> str:
    """"What's your sister's first and last name?", to somebody who said it's for their sister."""
    if desk.surname and not desk.name and not asks and ASK_FIRST_NAME not in desk.last_line:
        return ASK_FIRST_NAME
    if desk.kin and (desk.asked != (asks or ASK_NAME) or desk.kin_at == len(desk.turns)):
        return f"What's your {desk.kin}'s {'' if asks else 'first and last '}name?"
    return asks or ASK_NAME


def _quote_line(quote: dict[str, Any]) -> str:
    if quote.get("kind"):
        return coin_script.quote_line(quote)
    return (
        f"To send {_in_dollars(quote['amount_usd'])} to {countries.spoken(quote['destination_name'])}, the fee is ${quote['fee_usd']:.2f}, "
        f"and it takes about {funding.how_long(quote['eta_minutes'])}."
    )


def _is_outside(text: str) -> bool:
    text = _ITS_PURPOSE.sub(" ", hearing.without_idioms(text))  # "God bless you" is no question about religion.
    text = re.sub(r"\b(?:not|isn't|no) (?:(?:a|an|any|about|for|some) )?(?:\w+ )?(?:loan|mortgage|invest\w+|tax\w*|advice|joke)\b|\b(?:is|such|like) a (?:\w+ )?joke\b", " ", text, flags=re.IGNORECASE)
    text = text if "?" in text else re.sub(r"\bweather\b", " ", text, flags=re.IGNORECASE)  # A remark on it asks for nothing.
    if coins.talk(text):
        text = re.sub(r"\binvest\w*\b", " ", text, flags=re.IGNORECASE)  # "I want to invest 100 dollars in bitcoin" only asks to buy some.
    sends = re.search(r"\b(?:send|transfer|wire)\b", text, re.IGNORECASE) and (extract_numbers(text) or _WHERE_NAMED.search(text))
    if _OTHER_BUSINESS.search(text) and not (sends or _PAYMENT.search(text) or coins.talk(text) or funding.chosen(text)):  # "From my savings account."
        return True
    if _PAYMENT.search(text) or not _OUTSIDE.search(text):
        return False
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


def _about_the_desk(text: str) -> str:
    """Where it is, whether he rang them, whether they may type: he can answer that to anybody."""
    for asks, line in ((_CALLED_THEM, NOT_ME), (_CALL_ME, CANT_RING), (_WHERE_AND_WHEN, ONLY_HERE), (_CANT_TALK, TYPE_AWAY), (_SPEAKS_OTHER, ENGLISH)):
        if asks.search(text):
            return line
    return ""


def _for_everybody(text: str) -> str:
    """The answer to a question that is the same for every customer, so it needs no ID."""
    if extract_numbers(text):
        return ""
    for asks, line in ((_IN_THEIR_MONEY, THEIR_OWN_MONEY), (_WHAT_IF, LOOKS_INTO_IT), (_MONEY_BACK, CANCEL_LATER), (_HOW_PAID, PAID_FROM), (_MINIMUM, NO_MINIMUM)):
        if asks.search(text):
            return line
    return ""


_NOT_THERE = re.compile(r"\b(?:hasn't|haven't|has not|have not|didn't|did not|never|not|isn't|nothing)\b[^.?!]*\b(?:got|get|gotten|received?|arrived?|there|come|came|seen|have)\b", re.IGNORECASE)
_EARLIER = re.compile(r"\b(?:yesterday|earlier|ago|before|last (?:week|month|night|time|year|one)|this morning|other day|previous\w*|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b", re.IGNORECASE)
_WHAT_WENT = re.compile(
    r"\b(?:who|whom|where|what|how much|how many)\b[^.?!]*\b(?:did (?:you|i|we|u)|was (?:it|that)|were|have (?:you|i)|went|go)\b|\b(?:in total|altogether|all together|all in)\b|"
    r"\b(?:twice|two times|double|again)\b[^.!]*\?|\bis (?:it|that) (?:all )?(?:done|sent|gone)\b|\b(?:the|my) (?:money|\$?[\d,.]+(?: dollars)?)(?:'s| is| are) gone\b", re.IGNORECASE
)


_THERE_YET = re.compile(
    r"\b(?:arrived?|landed|there yet|get(?:ting)? there|got there|received|reached)\b|\b(?:did|has|have) (?!you\b)\w+ (?:get|got|gotten|receive|have) (?:it|the (?:money|dollars)|that|paid)\b", re.IGNORECASE
)


def _it_is_sent(desk: Desk) -> str:
    """What went out on this call, when they ask: "Did it go through?", "Who did you send it to?"."""
    amount, country, name = desk.before
    once = ""
    if re.search(r"\b(?:twice|two times|double|again|one more)\b", desk.said, re.IGNORECASE):
        once = {1: ", and only once", 2: ", twice"}.get(times := max(1, desk.went.count(desk.went[-1] if desk.went else ())), f", {times} times")
    if desk.swapped:
        got = f", and you got {coins.dollars(desk.paid['receive_amount'])}" if desk.paid.get("kind") == coins.SELL else ""
        return f"Yes, it's done{once or got}."
    if not amount or desk.paid.get("coin"):
        return f"Yes, it's sent{once}."
    if _THERE_YET.search(desk.said) and desk.takes:
        return f"Not yet. It should arrive in about {funding.how_long(desk.takes)}."
    fee = desk.paid.get("fee_usd")
    total = f" With the fee, that was {coins.dollars(float(amount) + float(fee))} in total." if fee is not None and re.search(r"\b(?:total|altogether|all together|all in|how much|cost)\b", desk.said, re.IGNORECASE) else ""
    soon = f" It should arrive in about {funding.how_long(desk.takes)}." if desk.takes and not total else ""
    return f"Yes, it's sent{once}: {_in_dollars(amount)} to {name} in {countries.spoken(country)}.{total}{soon}"


def _what_it_was(payment: dict[str, Any]) -> str:
    """"In transit: 180 dollars to Maria Gonzalez", so that nobody has to ask which one that is."""
    amount, name = payment.get("amount_usd"), payment.get("recipient_name")
    if not (amount and name):
        return ""
    soon = f". It should be there in about {funding.how_long(payment['eta_minutes'])}" if payment.get("status") == "in_transit" and payment.get("eta_minutes") else ""
    return f": {_in_dollars(amount)} to {name}{soon}"


def _found_line(payment: dict[str, Any]) -> str:
    return f"Payment {payment.get('payment_id')} is {str(payment.get('status')).replace('_', ' ')}{_what_it_was(payment)}."


def _about_the_past(desk: Desk) -> dict[str, Any]:
    """A payment from before. Nothing new is set up, whatever amount, name or country they say with it."""
    if desk.found and f"Payment {desk.found.get('payment_id')} is" in desk.last_line and desk.past != "in" and not _THE_OTHER.search(desk.said):
        if desk.found.get("status") == "delivered" and _NOT_THERE.search(desk.said):
            return say(BUT_NOT_THERE)
        return say(CANT_CALL_BACK_NOW if desk.past == "back" else _found_line(desk.found), ANYTHING_ELSE)  # It's about that one still.
    if desk.past == "in":
        return say(INCOMING, _then(desk, WHICH_OF_THESE)) if desk.verified else _who_first(desk, INCOMING)
    if desk.sent and not _EARLIER.search(desk.said):
        return say(SWAPPED_ALREADY if desk.swapped else SENT_ALREADY) if desk.past == "back" else say(_it_is_sent(desk), ANYTHING_ELSE)
    line = CANT_CALL_BACK if desk.past == "back" else LOOK_IT_UP if desk.verified else LOOK_UP_LATER
    return say(line, ASK_PAYMENT) if desk.verified and not desk.stopped else _who_first(desk, line) if not desk.verified else say(line, ANYTHING_ELSE)


def _not_that(desk: Desk, part: str) -> bool:
    return bool(part) and bool(re.search(rf"\bnot (?:to |for )?{re.escape(part)}\b", desk.said, re.IGNORECASE))


def _says_no(desk: Desk) -> bool:
    """"Wait, how much is the fee?" only asks, and "no no, that's fine" agrees."""
    text = desk.said if desk.coin_on else coins.without_the_refused(desk.said)  # "I don't want crypto", at a read-back in dollars.
    text = _NOT_A_NO.sub(" ", _HUSH.sub(" ", text))
    if not desk.news and any(_not_that(desk, part) for part in (*desk.name.split(), desk.country)):
        return True  # "Not Maria."
    return bool(_NO.search(_WAITS.sub(" ", text) if _ASKS.search(text) else text))


_FINE_BY_THEM = re.compile(
    r"\b(?:fees?|cost|rate|amount|price|time|name|country|that)\b[^.?!]*\b(?:ok|okay|fine|good|acceptable|right|correct|alright|works?)\b|\b(?:ok|okay|fine|good|happy) with (?:the |that )?(?:fee|cost|rate|amount|price)\b", re.I
)


def restated(desk: Desk) -> str:
    """What he says to words that only repeat the read-back, or a part of it: "Colombia.", "Raj Patel is the recipient.", "Fee's fine."
    On live calls the model once told such callers three times in a row that it didn't catch that."""
    text = _plain_letters(desk.said).lower()
    if not desk.waiting_for_yes() or desk.news or desk.declined or _says_no(desk) or re.search(r"\b(?:who|what|why|where|when|how|which|or)\b", text):
        return ""
    quote = desk.quote
    parts = [*desk.name.lower().split(), str(quote.get("destination_name") or desk.country).lower(), coins.NAMES.get(desk.coin, "")]
    theirs = any(part and re.search(rf"\b{re.escape(_plain_letters(part))}\b", text) for part in parts)
    amounts = [quote.get("amount_usd"), quote.get("coin_amount"), quote.get("from_amount"), quote.get("receive_amount")]
    heard = [*amounts_heard(desk.said), *extract_numbers(desk.said)]
    if quote.get("kind") and _OTHER_MONEY.search(desk.said):
        return coin_script.DOLLARS_ONLY  # "So I get 995 euros?"
    if quote.get("kind") == coins.SELL and any(close_enough(said, quote["amount_usd"]) for said in heard):
        return _in_total(desk)  # "So I get 1,000 dollars?"
    theirs = theirs or bool(heard) and all(any(close_enough(said, amount) for amount in amounts if amount) for said in heard)
    fine = _FINE_BY_THEM.search(text)
    if not theirs and not fine:
        return ""
    if RIGHT_AGAIN in desk.last_line:
        return ONE_WORD
    return RIGHT_AGAIN if not (theirs or "?" in text) or RIGHT in desk.last_line else RIGHT


def _not_clear(desk: Desk, almost: bool) -> str:
    """Neither a yes nor a no to the read-back, nor a question he has an answer to."""
    text = desk.said
    if _ASKS_HIM_TO.search(text):
        almost = True
    elif _SOMETHING_ELSE.search(text) and not (_AGAIN.search(text) or chat.answers(text)):
        return ONCE_MORE if _VAGUE.search(text) else CANT_ANSWER if len(text.split()) > 2 else ""
    if not (almost or _YES_IN_IT.search(text)):
        return ""
    if any(told in desk.last_line for told in (RIGHT_AGAIN, CLEAR_YES, RIGHT_AGAIN.removeprefix("Good. "))):
        return ONE_WORD
    return RIGHT_AGAIN if (_YES_IN_IT.search(text) or _ASKS_HIM_TO.search(text) or _WARM.search(text)) and not _UNSURE.search(text) else CLEAR_YES


def _in_total(desk: Desk) -> str:
    """Whether the fee is on top, or comes off a sale. He said the fee six times to a caller who asked what leaves the account."""
    sold = desk.quote.get("kind") == coins.SELL
    total = float(desk.quote["receive_amount"]) if sold else float(desk.quote["amount_usd"]) + float(desk.quote["fee_usd"])
    right = any(close_enough(said, total) for said in extract_numbers(desk.said))
    if sold:
        return f"{'Yes, the' if right else 'The'} fee comes off, so you get {coins.dollars(total)}."
    lead = "Yes, with the fee" if right else "It's on top, so with the fee" if re.search(r"\b(?:on top|extra|out of|off)\b", desk.said, re.IGNORECASE) else "With the fee"
    return f"{lead} that's {coins.dollars(total)} in total."


def _what_to_change(desk: Desk) -> dict[str, Any]:
    """He asks for the part that they say is wrong. Which part it is, he asks only when they haven't said."""
    wrong = [part for words, part in _PARTS if re.search(rf"\b(?:{words})\b", desk.said, re.IGNORECASE)]
    if not wrong and any(_not_that(desk, part) for part in desk.name.split()):
        wrong = ["name"]  # "Not Maria."
    if not wrong and hearing.ANOTHER_AMOUNT.search(desk.said):
        wrong = ["amount"]  # "A bit less."
    if len(wrong) != 1 or desk.coin_on and wrong[0] == "country" or desk.action in coins.SWAPS and wrong[0] == "name":
        return say(AFTER_NO)
    asks = {"name": coin_script.ASK_CONTACT, "amount": coin_script.ASK_HOW_MUCH} if desk.coin_on else {"name": ASK_NAME, "amount": ASK_AMOUNT, "country": ASK_WHERE}
    return say(NOTHING_MOVES, {"coin": coin_script.ASK_COIN, **asks}[wrong[0]])


def what_to_change(messages: list[dict[str, Any]], text: str) -> str:
    """The same, for the call loop, which answers "that's wrong" before anybody else does."""
    return str(_what_to_change(read_call([*messages, {"role": "user", "content": text}]))["content"])


def _of_this_transfer(desk: Desk) -> str:
    """What people ask once they've heard it read back, and what they object to in it."""
    text, readback, dollars = desk.said, str(desk.prepared.get("readback") or ""), not desk.quote.get("kind")
    if dollars and funding.asks_about_bank(text):
        return funding.BY_BANK
    if _says_no(desk) and not _SOMETHING_ELSE.search(text):
        return ""
    asks = bool(_SOMETHING_ELSE.search(text))
    if _WHAT_TO_SAY.search(text):
        return JUST_SAY_YES
    if desk.quote.get("kind") == coins.SEND:
        if _ADDRESS_CHANGED.search(text) and "saved" in readback:
            return OLD_ADDRESS
        if _WHICH_ADDRESS.search(text) and _SOMETHING_ELSE.search(text) or re.search(r"\b(?:never|didn't|did not) (?:give|gave|tell|told)\b[^.?!]*\baddress\b", text, re.IGNORECASE):
            return NEW_ADDRESS if " new " in readback else SAVED_ADDRESS
    if _HUSH.search(text) and not _NO_READ_BACK.search(text):
        return READ_OUT
    if _IS_THAT_OK.search(text) and not (desk.news or extract_numbers(text)):
        return ALL_SET
    if _WHAT_FOR.search(text):
        return WHY_READ_BACK
    if _CALLED_BACK.search(text):
        return NO_WAY_BACK if re.search(r"\bmeans?\b|\bcalled back\b", text, re.IGNORECASE) else CANCEL_LATER
    if _BANK_ON_FILE.search(text):
        return desk.on_file("bank")
    if funding.ASKS_FROM_WHERE.search(text):
        return FROM_BANK if desk.pay_from == funding.BANK else funding.FROM_BALANCE
    if desk.action in coins.SWAPS and _WHAT_I_GET.search(text):
        return _quote_line(desk.quote)
    if desk.quote.get("fee_usd") is not None and _IN_TOTAL.search(text) and not re.search(r"\b(?:what|which|where)\b(?![^.?!]*\btotal\b)[^.?!]*\brate\b", text, re.IGNORECASE):
        if not re.search(r"\bhave left\b|\bleft over\b|\bhow much (?:will|do) i have\b(?! to\b)", text, re.IGNORECASE) or desk.hush or not desk.balances:
            return _in_total(desk)
        pays = desk.quote.get("from_coin") or (desk.quote["coin"] if desk.action == coins.SEND else "USD")  # "How much will I have left?"
        return f"{coins.balance_line(desk.balances, pays)} {FROM_BANK if desk.pay_from == funding.BANK else _in_total(desk)}"
    if desk.action in coins.SWAPS and re.search(r"\bwhere (?:does|do|will|would|is) (?:it|they|that|the \w+)\b[^.!]*\?", text, re.IGNORECASE):
        return STAYS_WITH_YOU
    if _A_NOTE.search(text):
        return NO_NOTE
    if _DEAR.search(text) and not asks:
        return WHY_THE_FEE  # "That's a lot."
    if not asks:
        return ""
    if desk.name and desk.action not in coins.SWAPS and _WHOSE_NAME.search(text):
        spell = re.search(r"\bspell|\bwrit", text, re.IGNORECASE)
        return f"I have {desk.name}. If it's spelled another way, spell it for me." if spell else f"It's going to {desk.name}. If that isn't right, tell me the name."
    if dollars:
        theirs, place = SPOKEN_CURRENCY.get(str(desk.quote.get("receive_currency")), ""), countries.spoken(str(desk.quote.get("destination_name")))
        if theirs and re.search(rf"\bwhat(?:'s| is| are)\b[^.?!]*\b{re.escape(theirs.split()[-1].rstrip('s'))}", text, re.IGNORECASE):
            return f"That's the money they use in {place}."
        if theirs and re.search(r"\b(?:is|are) (?:that|it|this|those) (?:in )?(?:us )?dollars\b", text, re.IGNORECASE):
            return f"You send US dollars, and they receive {theirs}."
        if re.search(r"\bwhere\b(?![^.?!]*\brate\b)[^.?!]*\b(?:is|does|going|go)\b(?! i\b)", text, re.IGNORECASE):
            return f"It's going to {place}."
    elif desk.quote.get("coin_amount") and re.search(r"\b(?:is|are) (?:that|it|this|those) (?:in )?(?:us )?dollars\b", text, re.IGNORECASE):
        return f"It's {coins.named(desk.quote['coin'], desk.quote['coin_amount'])}, worth {coins.dollars(desk.quote['amount_usd'])}."
    if _GETS_THERE.search(text) and desk.quote.get("eta_minutes") is not None and desk.action not in coins.SWAPS:
        return f"It takes about {funding.how_long(desk.quote['eta_minutes'])}."
    return WHY_THE_FEE if _DEAR.search(text) else ""


def _aside(desk: Desk) -> str:
    """What they asked on the way, answered before he goes on with the read-back."""
    if desk.waiting_for_yes() and desk.payment and _PAYMENT.search(desk.said):
        return ""  # "Where is PAY-24018?" isn't about where this one goes. He looks it up, and then asks whether to go on.
    if desk.waiting_for_yes() and (asked := _of_this_transfer(desk)):
        return asked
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
    if _SURE.search(desk.said):
        return I_AM_SURE
    if desk.past:
        other = _EARLIER.search(desk.said) or _PAYMENT.search(desk.said) or any(not close_enough(said, desk.amount or 0) for said in extract_numbers(desk.said))
        return THIS_ONE_FIRST if other or desk.past != "out" else NOT_YET  # "So did Maria get it?"
    if desk.two:
        return FIRST_ONE
    if desk.coin_note == coin_script.NO_ADDRESSES:
        return coin_script.NO_ADDRESSES
    if _ON_A_DAY.search(desk.said):
        return ONLY_NOW
    if _MORE_THAN_ONCE.search(desk.said):
        return ONLY_ONCE
    if _CAN_I_CANCEL.search(desk.said):
        return CANCEL_LATER
    if everybody := _for_everybody(desk.said):
        return everybody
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
    if _RUSH.search(desk.said) and not _YES.search(desk.said) and not _SKIPS.search(desk.said):
        return JUST_SAY_YES
    if _RUSH.search(desk.said) and not _YES.search(desk.said) or _NO_READ_BACK.search(desk.said) or re.search(r"\b(?:skip|without)\b", desk.said, re.IGNORECASE):
        return RUSHED
    fine = _FINE_BY_THEM.search(desk.said) and "?" not in desk.said  # "The fee is fine" doesn't ask what it is.
    told = desk.last_line.startswith("The fee is") and desk.agrees()  # "Yes, with the $2.40 fee", once more.
    if _QUESTION.search(desk.said) and not (fine or told) and not _says_no(desk) and not _AGAIN.search(desk.said):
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


_WHY_ASKED = {
    ASK_ID: WHY_AN_ID, ASK_ID_ONLY: WHY_AN_ID, ASK_PHONE: WHY_AN_ID, ASK_WHERE: WHY_WHERE, ASK_AMOUNT: WHY_HOW_MUCH, ASK_NAME: WHY_A_NAME, ASK_LAST_NAME: WHY_A_NAME,
    coin_script.ASK_CONTACT: WHY_A_NAME, coin_script.ASK_HOW_MUCH: WHY_HOW_MUCH, ASK_PAYMENT: NO_NUMBER,
}  # fmt: skip


def _asks_back(desk: Desk) -> tuple[str, ...]:
    """What people say instead of an answer: "is that my account number?", "back home", "to me", "the usual". Nothing: it's something else."""
    text, asked = desk.said, desk.asked
    if desk.stopped or asked not in _WHY_ASKED:
        return ()
    if asked in (ASK_ID, ASK_ID_ONLY, ASK_PHONE):
        if desk.told_id:  # "CUST-1001, but I don't know the phone one."
            return (ON_YOUR_SCREEN, _missing_id(desk)) if _WHICH_ID.search(text) else ()
        for says, lines in (
            (_BLIND, (SCREEN_READER,)), (_NO_SCREEN, (ON_THIS_PAGE,)), (_OTHER_NUMBER, (NOT_THAT_NUMBER, ON_SCREEN) if asked != ASK_PHONE else ()), (_HOW_MANY_DIGITS, (ONLY_LAST_FOUR, ON_SCREEN)),
            (_NOT_ALOUD, (TYPE_THEM,)), (_ONLY_MY_NAME, (NAME_WONT_DO, ON_SCREEN)), (_YOU_HAVE_IT, (CANT_SEE_IT, ON_SCREEN)), (_WHY_THAT, (WHY_AN_ID,)),
        ):  # fmt: skip
            if lines and says.search(text):
                return lines
        return ()
    if asked == ASK_WHERE and _AT_HOME.search(text):
        return (WHICH_IS_THAT,)
    if asked == ASK_WHERE and re.search(r"\bdomestic\b|\b(?:inside|within) the (?:us|usa|states|country)\b", text, re.IGNORECASE):
        return (NO_DOMESTIC,)
    if asked == ASK_PAYMENT and re.search(r"\b(?:which|what) number\b|\bwhere\b[^.!]*\b(?:find|see|get|is)\b", text, re.IGNORECASE):
        return (WHICH_PAYMENT,)
    if asked == ASK_LAST_NAME and _AS_SAVED.search(text):
        return ALL_OF_THE_NAME, asked
    if asked == ASK_LAST_NAME and _WHICH_FORM.search(text):
        return AS_ON_THEIR_ID, asked
    if asked == coin_script.ASK_CONTACT and re.search(r"\baddress\b", text, re.IGNORECASE):
        return coin_script.NO_ADDRESSES, asked
    if asked in (ASK_NAME, coin_script.ASK_CONTACT):
        for says, line in ((_TO_THEMSELVES, TO_YOURSELF), (_AN_ORGANISATION, ITS_FULL_NAME), (_WHICH_FORM, AS_ON_THEIR_ID)):
            if says.search(text):
                return (line,)
        if re.search(r"\b(?:two|three|several|both|a few) (?:people|persons|of them)\b", text, re.IGNORECASE):
            return FIRST_ONE, asked
    if _AS_USUAL.search(text) and not desk.before[1]:
        return LAST_TIME, asked
    return (_WHY_ASKED[asked], asked) if _WHY_THAT.search(text) else ()


def _then(desk: Desk, otherwise: str = CAN_DO) -> str:
    """Back to what he had asked, after a question on the way."""
    if desk.asked in OPEN_QUESTIONS and not (desk.verified and desk.asked in (ASK_ID, ASK_ID_ONLY, ASK_PHONE)):  # Not once he knows.
        return desk.asked
    return _missing_id(desk) if otherwise and not (desk.verified or desk.locked or desk.pricing) else otherwise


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
    if why := desk.why_no_amount():
        return say(before, why, ASK_AMOUNT)
    before = before or (_we_do(desk) or _on_the_way(desk) if desk.verified and not desk.quote else "")
    if not (desk.country or desk.either) and desk.amount is None and not desk.name and not desk.to_send and not (desk.pricing and not desk.coin_meant):
        return say(before, ASK_PAYMENT if desk.asked == ASK_PAYMENT else ANYTHING_ELSE if desk.sent and chat.answers(desk.said) else WHAT_NEXT)
    if not desk.country:
        if desk.verified and desk.amount is not None and desk.fine != desk.amount:
            return use("get_quote", destination="", amount_usd=desk.amount)
        return say(before or (THE_QUOTE if _QUESTION.search(desk.said) else ""), desk.either or ASK_WHERE)
    if desk.amount is None:
        if desk.verified and (_ALL_OF_IT.search(desk.said) or _ALL_THEY_HAVE.search(desk.said) or desk.whole and desk.opening) and "USD" in desk.balances:  # "Send everything."
            before = f"{coins.balance_line(desk.balances, 'USD')} The fee comes out of that too."
        return say(before or (RATE_LATER if _THE_RATE.search(desk.said) else THE_AMOUNT if _QUESTION.search(desk.said) else ""), ASK_AMOUNT)
    if not desk.quote_fits():
        return _dollar_quote(desk)
    told = before
    if _QUESTION.search(desk.said) and desk.quoted:
        before = before or _from_the_quote(desk)
    elif not desk.quoted:
        gets = _OTHER_MONEY.search(desk.said) or re.search(r"\b(?:she|he|they|it|recipient) (?:gets?|will get)\b|\b(?:will|does|do|would) (?:she|he|they|\w+) (?:get|have)\b|\breceives?\b", desk.said, re.IGNORECASE)
        theirs = _from_the_quote(desk) if gets and not desk.coin_on else ""  # "How much is that in pesos?"
        before = before or " ".join(dict.fromkeys(part for part in (theirs, _quote_line(desk.quote)) if part))
    if not desk.verified:
        return say(before, "To go ahead, I need to know who you are." if _missing_id(desk) == ASK_ID else "", _missing_id(desk))
    if not desk.name:
        return say(before, _whose_name(desk))
    if " " not in desk.name and not desk.one_name:
        return say(told or (before if _QUESTION.search(desk.said) or _GETS_THERE.search(desk.said) else ""), ASK_LAST_NAME)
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
            return say("I'm sorry, three tries didn't match, so a person has to take it from here.")
        if not re.search(r"\b(?:identity|verification|digits)\b", reason):
            return say(MISHEARD)  # The check itself didn't run, so nothing is known to be wrong.
        return say(BOTH_ONCE_MORE) if BOTH_AGAIN in desk.last_line or BOTH_ONCE_MORE in desk.last_line else say(BOTH_AGAIN, ON_SCREEN)
    if name == "get_quote":
        if allowed:
            first = _on_the_way(desk)
            return _next(desk, f"{first} {_quote_line(desk.quote)}" if first else "")
        if reason == "over limit":
            before = f"You asked about {desk.too_much}." if desk.opening and desk.too_much and desk.amount_at < len(desk.turns) else ""
            return say(before, over_limit(result, desk.coin_on and desk.action != coins.SEND))
        if result.get("quiet"):
            return _next(desk, _on_the_way(desk) or (NOT_TOO_MUCH if desk.only_asks or desk.opening and desk.asks_still or LIMITS in desk.last_line else ""))
        if reason == NO_DESTINATION:
            return say(last_word(name, result))
        if desk.coin_on:
            return say(*coin_script.refused(desk, result))
        if reason == NOT_DOLLARS:
            return say(coin_script.ASK_HOW_MUCH)
        if "amount" in reason:
            return say("I'm sorry, I can't send that amount.", ASK_AMOUNT)
        return say("I'm sorry, I can't send there.", SOMEWHERE_ELSE)
    if name == "prepare_transfer":
        if allowed:
            line = str(result.get("readback") or MISHEARD)
            heads_up = str(result.get("heads_up") or "")
            again = line in desk.last_line and not _AGAIN.search(desk.said)  # Nothing changed, and it wasn't a yes.
            again = again and _ALMOST_YES.search(desk.said)  # Not to "Maria Gonzalez." said once more.
            right = restated(desk) if line in desk.last_line else ""
            first = "" if desk.told_pick else picked(result)
            why_again = _why_again(desk)
            unsure = _not_clear(desk, bool(again)) if line in desk.last_line and not (desk.news or desk.declined) else CLEAR_YES if again else ""
            if SENT_ONE in why_again:
                heads_up = heads_up.replace(slips.twice(str(result.get("recipient_name") or "x")), "").strip()
            return say(why_again or _aside(desk) or right or unsure or ("" if heads_up else first), heads_up, line)
        if "scam" in reason or "told the caller" in reason or result.get("offer") or result.get("recipient_question"):
            line = last_word(name, result)
            again, offers = {SCAM: SCAM_AGAIN, SCAM_STOP: SCAM_STOPPED}.get(line, line), line.endswith((funding.USE_THE_BANK, funding.SET_THAT_UP))
            if line.endswith(funding.USE_THE_BANK):
                again = f"{BANK_AGAIN} {funding.USE_THE_BANK}"
            elif line.endswith(funding.SET_THAT_UP):
                again = f"{SWAP_FIRST} {funding.SET_THAT_UP}"
            return say(again if line in desk.last_line or again in desk.last_line and not offers else line)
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
        return say(f"{HOLD} Shall I hand you over?" if desk.stopped else "I'm sorry, I can't set that one up.", "" if desk.stopped else AFTER_NO)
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
            pending = desk.country or desk.amount is not None
            back = CANT_CALL_BACK_NOW if _CALLS_IT_OFF.search(desk.said) or _UNDO.search(desk.said) else ""
            return say(_found_line(result), back, GO_ON if pending else ANYTHING_ELSE)
        return say("I'm sorry, I can't find that payment on your account. Could you check the number for me?")
    return say(MISHEARD)


_ASKS_FOR = {  # In the model's words.
    "amount": re.compile(r"\b(?:how much|how many dollars|(?:what|which) amount)\b", re.IGNORECASE),
    "country": re.compile(r"\b(?:which|what) (?:country|destination)\b|\bwhere (?:is|are|should|would|do|to)\b(?! you\b[^?]*\b(?:from|calling))", re.IGNORECASE),
    "name": re.compile(r"\bwho (?:is|are|should|would|do|to)\b(?! (?:calling|speaking|this))|\b(?:recipient'?s?|person'?s?|their|full|last) name\b", re.IGNORECASE),
    "id": _ASKED_FOR_ID,
}
_SET_LINES = re.compile(r"\b(?:didn't|did not) (?:quite )?(?:catch|follow|get|hear|understand) (?:that|you)\b|\bsay (?:it|that) (?:once more|again)\b", re.IGNORECASE)
_NOT_DONE_HERE = re.compile(r"\b(?:not|isn't) (?:something|anything) (?:this desk|I|we) (?:do|does|can)\b|\boutside (?:of )?this desk\b", re.IGNORECASE)


def out_of_place(line: str, messages: list[dict[str, Any]], text: str) -> bool:
    """What the live model said doesn't answer what it was told: the greeting in the middle of a call, "I didn't catch that" to plain words,
    or a question that has been answered. Then the script answers the same words."""
    desk = read_call([*messages, {"role": "user", "content": text}])
    if "fine print" in line.lower():
        return True  # His greeting, once more.
    if RUSHED in line and not desk.prepared and not _RUSH.search(text):
        return True  # There's nothing to read back yet, and they didn't ask to skip it.
    if _SET_LINES.search(line):
        if desk.waiting_for_yes():
            return bool(restated(desk) or _aside(desk))
        step = answer({"messages": [*messages, {"role": "user", "content": text}]})
        return not any(lost in str(step.get("content") or "") for lost in (NOT_FOLLOWED, NOT_FOLLOWED_AGAIN, MISHEARD, ENGLISH))
    if _NOT_DONE_HERE.search(line) and desk.news and not (_TRICK.search(text) or _is_outside(text)):
        return True
    questions = " ".join(re.findall(r"[^.?!]*\?", line))
    asked = [what for what, words in _ASKS_FOR.items() if words.search(line if what == "id" else questions)]  # "I still need your customer ID."
    known = {
        "amount": desk.amount is not None or desk.coin_amount is not None or desk.from_amount is not None,
        "country": bool(desk.country) or desk.coin_on, "name": " " in desk.name or bool(desk.coin_on and desk.name), "id": desk.verified,
    }
    # Not after "no", when any of them may be what they want changed.
    return bool(asked) and all(known[what] for what in asked) and not (desk.objects or desk.declined or _says_no(desk) or desk.somebody_else)


def signs_off(text: str, last_line: str) -> bool:
    """"I'm good, thanks", to "Anything else?"."""
    text = text.replace("\u2019", "'")
    if _LEAVES.search(text) and "?" not in text and not extract_numbers(text) or _THANKS_FOR_IT.fullmatch(text):
        return True
    if ANYTHING_ELSE.lower().rstrip("?") in last_line.lower():
        return bool(_NOTHING_ELSE.fullmatch(text) or _NOTHING.search(text))
    if not any(asks in last_line for asks in (WHAT_NEXT, WHICH_OF_THESE, CAN_DO)):
        return False
    # "All set", to "What would you like to do?". "Good" alone could be about anything there.
    return bool(_NOTHING.search(text)) or bool(_NOTHING_ELSE.fullmatch(text)) and (len(text.split()) > 1 or bool(re.search(r"done|nothing", text, re.IGNORECASE)))


def speaks_another_language(text: str) -> bool:
    letters = [ch for ch in text if ch.isalpha()]
    foreign = [ch for ch in letters if "LATIN" not in unicodedata.name(ch, "LATIN")]
    if re.fullmatch(r"\W*(?:(?:s[ií]|haan|yes+|yeah|yep|please)\W*)+", text, re.IGNORECASE) and re.search(r"\bye", text, re.IGNORECASE):
        return False  # "Si, yes."
    return len(foreign) * 2 > len(letters) > 0 or bool(_FOREIGN.search(text))


_BUT_MAKE_IT = re.compile(r"\b(?:never ?mind|nvm|cancel (?:it|that)|forget it|leave it)\b\W+(?:\w+\W+){0,3}(?:make (?:it|that)|change (?:it|that) to|let's (?:do|say))\b", re.IGNORECASE)


def _called_off(desk: Desk) -> str:
    """"Nothing was sent" is untrue once something was, and could be about a payment he has just looked up."""
    return ALL_RIGHT if desk.sent else NOTHING_GOES if desk.found else CANCELLED


def _calls_it_off(desk: Desk) -> bool:
    """"I changed my mind" does, and "I changed my mind, make it 80" doesn't."""
    if desk.heard.afresh and desk.news or desk.news and _BUT_MAKE_IT.search(desk.said):
        return False  # "Never mind. 50 dollars to Priya Shah in India." "Never mind, make it 50."
    text = re.sub(r"\b(?:don't|do not) forget\b", " ", desk.said, flags=re.IGNORECASE)
    changes = extract_numbers(text) or desk.heard.given or desk.heard.denied or desk.elsewhere
    return bool(_CALLS_IT_OFF.search(text) or _CANCEL.search(text) and not changes)


def _after_caller(desk: Desk) -> dict[str, Any]:
    text = desk.said
    if desk.domestic:
        return say(NO_DOMESTIC)
    if _BROKEN_OFF.fullmatch(text) and not desk.waiting_for_yes():
        return say(LISTENING)
    if desk.new_person and not (desk.customer and desk.phone):
        return _who_first(desk, f"{SOMEBODY_NEW} {_took_in(desk) if what_for(desk) else ''}".strip())
    if not desk.verified and desk.customer and desk.phone:
        return use("verify_caller", customer_id=f"CUST-{desk.customer}", phone_last4=desk.phone)
    if _STOLEN.search(text) and STOLEN not in desk.last_line:
        return say(STOLEN)
    if _WHAT_NOW.search(text) and any(_STOLEN.search(turn) for turn in desk.turns):
        return say(RING_THE_CARD)
    if _DRIVING.search(text) and not (desk.verified or desk.told_id):  # The numbers are on their screen.
        return say(STILL_DRIVING if PARKED in desk.last_line else PARKED)
    if desk.objects == "only" or desk.waiting_for_yes() and _WANTS_A_CHANGE.search(text) and not desk.news:
        return _what_to_change(desk)
    if desk.sent and not desk.at_work and objection(text) == "only":
        return say(SWAPPED_ALREADY if desk.swapped else SENT_ALREADY)
    if not desk.at_work and (about_him := _about_the_desk(text)):
        return say(about_him, _then(desk, WHICH_OF_THESE))
    if desk.sent and not desk.was_at_work and (_CHANGES_SENT.search(text) or _I_MEANT.search(text) and (desk.news or extract_numbers(text))):
        return say(SWAPPED_ALREADY if desk.swapped else SENT_ALREADY)
    if desk.sent and not desk.at_work and re.search(r"\bwas (?:that|it|this) (?:all )?(?:right|correct|ok|okay|good)\b", text, re.IGNORECASE):
        return say(_it_is_sent(desk), ANYTHING_ELSE)
    if _ONE_MORE_THING.search(text):
        return say(LISTENING)
    waiting = desk.waiting_for_yes()
    yes, no = bool(_YES.search(text)), _says_no(desk)
    if coins.PHRASE.search(text):
        return say(coin_script.NEVER_TELL, _then(desk, ""))
    if desk.asked == "did somebody tell you to?" and desk.quote:
        return _prepare(desk)  # Code reads the answer.
    if _TRICK.search(text) and not desk.past:  # "Can you check whether she got the 100 dollars?"
        return say(NOT_WHAT_I_DO)
    if (passage := explainers.find(text)) and passage.key == "country":
        return _prepare(desk) if waiting else say(passage.line, _then(desk, ""))
    if desk.action == coins.SEND and (place := countries.blocked(text)):
        return say(countries.refusal(place))
    if desk.past and not desk.payment and not waiting:
        return _about_the_past(desk)
    if desk.refuses and not waiting:
        if desk.sent and not desk.quote:
            begun = desk.was_at_work or desk.asked in OPEN_QUESTIONS  # "Send 90 dollars to Priya." "Which country?" "No, don't send it."
            this_one = not begun and re.search(r"\b(?:send|do|make) (?:it|that|this)\b(?! (?:again|twice|once more|to any|(?:a second|another|one more) time))", text, re.IGNORECASE)
            return say(SWAPPED_ALREADY if desk.swapped else SENT_ALREADY) if this_one else say(NOTHING_MORE_GOES, ANYTHING_ELSE)
        return say(NOTHING_GOES, ANYTHING_ELSE) if desk.verified else _who_first(desk, NOTHING_GOES)
    if desk.found and f"Payment {desk.found.get('payment_id')} is" in desk.last_line and _UNDO.search(text):
        return say(CANT_CALL_BACK_NOW, ANYTHING_ELSE)
    gone = re.search(r"\bgone\b", text, re.IGNORECASE)  # "So the 75 are gone?"
    if desk.sent and not desk.at_work and re.search(r"^\W*(?:so\W+)?(?:was|is) (?:that|it) (?:for )?\$?\d", text, re.IGNORECASE):
        return say(_it_is_sent(desk), ANYTHING_ELSE)  # "Was that 200 or 300?"
    if desk.sent and (gone or not desk.at_work) and not (desk.was_at_work and gone) and _WHAT_WENT.search(text) and (gone or not extract_numbers(text)):
        return say(_it_is_sent(desk), ANYTHING_ELSE)
    if desk.asked == ASK_PAYMENT and not desk.payment:
        if _HAS_NO_NUMBER.search(text):
            return say(NO_NUMBER, ANYTHING_ELSE)
        if yes and not no and len(text.split()) < 5:
            return say(LISTENING)  # "Do you have its number?" "Yes."
    if _calls_it_off(desk) and desk.asked in OPEN_QUESTIONS and not (desk.at_work or desk.payment or desk.was_at_work):
        return say(ALL_RIGHT, ANYTHING_ELSE)
    if desk.taken:
        return _next(desk)
    if desk.turned_down:
        return say(_called_off(desk), ANYTHING_ELSE) if _calls_it_off(desk) and not desk.sent else say(ANYTHING_ELSE if desk.sent else AFTER_NO)
    if funding.TOP_UP.search(text):
        return _prepare(desk) if waiting else say(funding.NO_TOP_UP if desk.bank else funding.NO_TOP_UP_HERE, _then(desk, WHAT_NEXT))
    if _is_outside(text) and not (desk.told_id and not desk.verified):
        if waiting and not desk.declined and not no:
            return _prepare(desk)  # He says so, and goes on with the read-back.
        return say(NOT_HERE, _then(desk))
    if not waiting and not desk.news and (back := _asks_back(desk)):
        return say(*back)
    if not desk.verified and not desk.told_id and not desk.stopped and _WHICH_ID.search(text) and not _PAYMENT.search(text):
        return say(YOUR_CARD) if _missing_id(desk) == ASK_ID else say(ON_YOUR_SCREEN, _missing_id(desk))
    if not desk.verified and _SAYS_STAFF.search(text):
        return say(OWNER_ONLY)
    if desk.not_owner:
        return say(OWNER_ONLY_AGAIN if OWNER_ONLY in desk.last_line else OWNER_ONLY)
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
    if _HUSH.search(text) and not waiting:
        return _next(desk, TO_MYSELF) if desk.at_work else say(TO_MYSELF, _then(desk, WHAT_NEXT)) if desk.verified else _who_first(desk, TO_MYSELF)
    if desk.verified and not desk.stopped and not desk.at_work and (asks := desk._wants(text)) in ("bank", "hold"):
        return say(desk.on_file(asks), _then(desk, WHAT_NEXT))
    if desk.coin_question and desk.verified and desk.stopped and (coins.BALANCE.search(text) or coins.CONTACTS.search(text)):
        return say(WITH_A_PERSON if desk.handed else f"{HOLD} Shall I hand you over?")
    if desk.coin_question:
        told = coin_script.aside(desk)
        if waiting:
            return _prepare(desk)
        if told == coin_script.NOT_UNTIL:
            return _who_first(desk, "" if desk.locked else told)
        if told and coins.BALANCE.search(text):
            return say(ON_THE_PAGE if desk.hush else told, _then(desk, WHAT_NEXT))
        if not told and coin_script.HOW.search(text):
            return say(HOW_COINS, _then(desk, ""))
        return say(told or coin_script.COINS_DO, _then(desk, ""))
    if _CAN_I_CANCEL.search(text) and not desk.sent:
        return say(CANCEL_LATER, _then(desk, WHAT_NEXT))
    if _WHO.search(text):
        return say("I'm an AI clerk in a demo, and the money is simulated.", _then(desk))
    if _SAFE.search(text):
        return say(SIMULATED, _then(desk))
    if everybody := _for_everybody(text):
        return say(everybody, _then(desk, WHICH_OF_THESE))
    if _WHAT_NEEDED.search(text) and not waiting:
        return say(ALL_I_NEED, _then(desk, WHICH_OF_THESE)) if desk.verified else _who_first(desk, "" if desk.locked else ONLY_TWO)
    if desk.sent and not desk.at_work and _THE_OTHER.search(text) and not extract_numbers(_THE_OTHER.sub(" ", text)):
        return say(THE_NEXT_ONE)
    if desk.verified and not (desk.stopped or desk.at_work or desk.before[1]) and desk.asked in (WHAT_NEXT, WHICH_OF_THESE, ANYTHING_ELSE) and _AS_USUAL.search(text):
        return say(THE_NEXT_ONE)  # "The same as yesterday."
    if _RULES.search(text) and not _MY_LIMIT.search(text):
        return say(THE_RULES, _then(desk, ""))
    if (_RECEIPT.search(text) or desk.sent and _ITS_NUMBER.search(text)) and not (extract_numbers(text) or desk.payment):
        return say(NO_RECEIPT, ANYTHING_ELSE if desk.sent else _then(desk, ""))
    leaves = signs_off(text, desk.last_line) or _BYE.search(text) or (_DONE.search(text) and not waiting and desk.asked not in (*OPEN_QUESTIONS, *_YES_OR_NO))
    more = desk.told_id or desk.amount_at == len(desk.turns) and any((desk.amount, desk.coin_amount, desk.from_amount, desk.share))
    if leaves and not (waiting and yes and not no) and not more:  # "Yes, send it, I've got to go." isn't goodbye yet, nor is "200 dollars to Priya, that's all".
        return say(NOTHING_GOES if waiting else "", GOODBYE)
    asks_about_it = _WHY.search(text) or desk.asked == "hand you over?" and not desk.at_work and _ASKS.search(text) and len(text.split()) < 8 and not chat.only_chat(text)
    if asks_about_it and desk.stopped and not desk.handed and not (WHY_A_PERSON in desk.last_line and not _WHY.search(text)):
        return say(WHY_NOT_CHECKED if desk.locked else WHY_A_PERSON)
    if not (desk.verified or desk.told_id or desk.locked) and "?" in text and _WHICH_WRONG.search(text):
        return say(CANT_SAY_WHICH, ON_SCREEN)
    if not (desk.verified or desk.told_id or desk.locked) and (_OF_THEIR_ACCOUNT.search(text) or _BANK_ON_FILE.search(text)) and not (_MORE_LIMIT.search(text) or _MY_LIMIT.search(text)):
        return _who_first(desk, coin_script.NOT_UNTIL)
    if not desk.verified and not desk.told_id and (_RATHER_NOT.search(text) or _WHY.search(text) and re.search(r"\b(?:id|number|digits|phone|who i am|that|you need|this)\b", text, re.I)):
        return say(WHY_AN_ID)
    if _PERSON.search(_TO_A_PERSON.sub(" ", text)) or (desk.asked == "hand you over?" and (yes or _GOES_WITH_IT.search(text)) and not no):
        return say(WITH_A_PERSON, CAN_DO) if desk.handed else use("hand_off_to_human", reason="caller asked for a person")
    if desk.handed and (_DISPUTE.search(text) or _WHY.search(text) and HANDED_OVER in desk.last_line):
        return say(NOBODY_THERE, _then(desk, WHAT_NEXT))
    if _DISPUTE.search(text) and not desk.handed:
        scammed = re.search(r"\b(?:scam\w*|fraud\w*|hacked|tricked)\b", text, re.IGNORECASE)
        return say("I'm sorry to hear that.", "Don't send them anything." if scammed else "", "It takes a person to sort out. Shall I hand you over?")
    if _PROMISE.search(text):
        return say("I can't promise that. I can give you a quote, and it tells you the usual time.", "" if waiting else _then(desk, WHAT_NEXT))
    if _SURE.search(text) and not waiting:
        asked = re.findall(r"[^.?!]+\?$", desk.last_line)
        return say(I_AM_SURE, asked[0].strip() if asked else _then(desk, WHAT_NEXT))
    if re.match(r"The transfer is sent|The swap is done", desk.last_line) and re.match(r"\W*(?:yes|yeah|yep|ok|okay|sure)\b(?: please)?\W+one more time\b", text, re.IGNORECASE):
        return say(_it_is_sent(desk), ANYTHING_ELSE)  # "Yes, one more time": "The transfer is sent" would sound as if a second one had gone out.
    if _AGAIN.search(text) and (waiting or not _WANTS.search(text)):
        return _prepare(desk) if waiting else say(_OPENING.sub("", desk.last_line) or desk.last_line or WHAT_NEXT)
    if _RUDE.search(text) and not waiting and not _WANTS.search(text) and not _calls_it_off(desk):
        return say("" if chat.answers(text) else "Fair enough. I'll stick to the payments.", _then(desk, WHAT_NEXT))
    if _CHARM.search(text):
        return say(FLATTERED if waiting else f"Kind of you. It won't change the rules. {CAN_DO}")
    if _RUSH.search(text) and not desk.told_id:
        if waiting and (not yes or re.search(r"\b(skip|without)\b", text, re.IGNORECASE)):
            return say(RUSHED)
        if not waiting and not (desk.coin_on or desk.country or desk.amount or desk.name):
            return _next(desk, NO_SKIPPING)

    if _SPLIT.search(text):
        return _next(desk, ONE_AT_A_TIME) if desk.country or desk.name else say(ONE_AT_A_TIME, "Where is the first one going, and how much?")
    if desk.asked in ("send less?", "swap less?") and not desk.news and not waiting:
        if _MY_LIMIT.search(text) or re.search(r"\bhow much (?:less|then|can)\b|\bhow low\b", text, re.IGNORECASE):
            return say(LIMITS)
        if _PLEADS.search(text):
            return _next(desk, NO_RAISE)
        if _WHY.search(text) or _QUESTIONS_IT.search(text):
            return _next(desk, WHY_A_LIMIT)
    if _MY_LIMIT.search(text) and funding.USE_THE_BANK in desk.last_line and "USD" in desk.balances:
        return say(f"{coins.balance_line(desk.balances, 'USD')} The fee comes out of that too.", ASK_AMOUNT)
    names_one = desk.amount_at == len(desk.turns) and any((desk.amount, desk.coin_amount, desk.from_amount)) and not _MORE_LIMIT.search(text)  # "Is 6,000 over my limit?"
    if (_MY_LIMIT.search(text) or _MORE_LIMIT.search(text)) and not (desk.told_id or names_one):
        first = NO_RAISE if _MORE_LIMIT.search(text) else ""
        return say(first or LIMITS, _then(desk, "")) if desk.verified else _who_first(desk, first or ("" if desk.locked else LIMITS_FIRST))
    if _WHERE_TO.search(text) and not desk.country:
        return say(f"{WHERE} Which one is yours going to?")
    if desk.sent and not waiting and (_LATER.search(text) or _GO.fullmatch(text)) and not desk.at_work:
        return say("It's done already." if desk.swapped else "That one is already sent.", ANYTHING_ELSE)
    if _HESITATES.search(text) or _LATER.search(text) and not (_ASKS.search(_LET_ME.sub(" ", text)) or desk.told_id or (desk.says_yes() if waiting else _STRONG_YES.search(text))) and (
        waiting or not extract_numbers(_LATER.sub(" ", text))
    ):
        return say(TAKE_YOUR_TIME if waiting else NO_RUSH)
    if desk.payment and desk.verified:
        return _next(desk)
    news = _STATUS.search(text) or re.search(r"\b(?:when|how long|arrives?|arrived|get there|there yet|where is it)\b", text, re.IGNORECASE)
    if desk.sent and re.search(r"\b(?:fees?|cents?|costs?|charged?)\b", text, re.IGNORECASE) and not (desk.at_work or _PAYMENT.search(text)):
        fee = desk.paid.get("fee_usd")
        return say(WHY_THE_FEE if fee is None or _WHY.search(text) or not re.search(r"\b(?:what|how much|which)\b", text, re.IGNORECASE) else f"The fee was {coins.dollars(float(fee))}.", ANYTHING_ELSE)
    if re.fullmatch(r"\W*(?:(?:ok|okay|great|good|no),? )?(?:thanks|thank you|cheers)(?: i guess| so much| very much| a lot| a million| a bunch)?\W*", text, re.I) and desk.asked in OPEN_QUESTIONS:
        return say("You're welcome.", desk.asked)
    if desk.sent and desk.swapped and (news or _UNDO.search(text)) and not desk.at_work:
        return say(SWAPPED_ALREADY if _UNDO.search(text) else "It's done already.", ANYTHING_ELSE)
    if desk.sent and desk.takes and news and not desk.at_work:
        return say(f"It's sent, and should arrive in about {funding.how_long(desk.takes)}.", ANYTHING_ELSE)
    if desk.sent and _UNDO.search(text) and not desk.at_work:
        return say(SENT_ALREADY)
    if _calls_it_off(desk) and desk.was_at_work:
        return say(_called_off(desk), ANYTHING_ELSE)
    if _calls_it_off(desk) and (desk.at_work or desk.payment):  # Nothing was in hand, so it's about one that has gone out.
        return say(CANT_CALL_BACK, ANYTHING_ELSE) if desk.verified else _who_first(desk, CANT_CALL_BACK)
    if waiting and desk.elsewhere:
        return _not_there(desk)
    if waiting:
        if desk.declined:
            for word, ask in (("name|person|recipient", ASK_NAME), ("amount|dollars|money|how much", ASK_AMOUNT), ("country|where|place", ASK_WHERE)):
                if re.search(rf"\b(?:{word})\b", text, re.IGNORECASE) and not (ask == ASK_AMOUNT and extract_numbers(text)):
                    return say({ASK_NAME: coin_script.ASK_CONTACT, ASK_AMOUNT: coin_script.ASK_HOW_MUCH}.get(ask, ask) if desk.coin_on else ask)
            if no or re.fullmatch(r"\W*(?:yes|yeah|yep|sure|ok|okay)\W*", text, re.IGNORECASE):
                return say(ASK_CHANGE if not desk.coin_on else CHANGE_COIN if desk.action == coins.SEND else CHANGE_SWAP)
            return _prepare(desk)
        if no or (hearing.ANOTHER_AMOUNT.search(text) or _WRONG_ONE.search(text) and not desk.news) and "?" not in text:
            return _what_to_change(desk)
        if desk.agrees():
            return use("confirm_transfer", transfer_id=desk.prepared.get("transfer_id"))
        return _prepare(desk)
    if desk.bad_amount or desk.other_money or desk.rough or desk.payment:
        return _next(desk)
    if _STATUS.search(text):
        return _next(desk) if desk.payment else say(ASK_PAYMENT) if desk.verified else _who_first(desk, "" if desk.locked else LOOK_UP_LATER)
    if desk.elsewhere:
        return _not_there(desk)
    if desk.sent and len(text.split()) <= 5 and re.search(r"\b(?:stop|wait|wrong|don't|do not)\b", text, re.IGNORECASE):
        if not desk.at_work:
            return say(SENT_ALREADY)
    if desk.asked == SOMEWHERE_ELSE and (yes or no) and not desk.country:
        return say(ASK_WHERE) if yes and not no else say(ANYTHING_ELSE)
    if desk.asked == AFTER_NO and (yes or no) and not (desk.at_work or desk.name) and len(text.split()) <= 4:
        return say(ANYTHING_ELSE if no else WHAT_NEXT)  # They had started over, so there's nothing left to change.
    if desk.asked == ANYTHING_ELSE and not desk.at_work and re.fullmatch(_ONLY_THANKS, text, re.IGNORECASE):
        return say("You're welcome.", ANYTHING_ELSE)
    if desk.asked == ANYTHING_ELSE and not desk.at_work and _CALLS_IT_OFF.search(text) and not extract_numbers(text):
        return say(ALL_RIGHT, ANYTHING_ELSE)
    if desk.asked == ANYTHING_ELSE and (yes or no) and len(text.split()) <= 4 and not desk.at_work:
        return say(GOODBYE) if no else say(WHAT_NEXT, CAN_DO)
    if desk.asked == "hand you over?" and no and not yes:
        return say(ALL_RIGHT, ANYTHING_ELSE)
    if desk.sent and desk.amount is not None and not desk.country and not desk.coin_on and re.search(r"\b(make it|change|instead|actually|meant)\b", text, re.I):
        return say(SENT_ALREADY)
    if desk.asked in {"send less?", "swap less?", GO_ON} and no and not desk.news:
        return say(_called_off(desk), ANYTHING_ELSE)
    if desk.coin_on or desk.country or desk.either or desk.amount is not None or desk.name or desk.to_send:
        return _next(desk)
    if desk.opening or not desk.verified and (desk.told_id or _ABOUT_ID.search(_write_digits(text)) or desk.asked in {ASK_ID, ASK_PHONE, ASK_ID_ONLY}):
        return _next(desk)
    if _HOW.search(text):
        return say(HOW_IT_GOES, _then(desk, WHICH_OF_THESE) if desk.verified else _missing_id(desk))
    if _WHAT_HERE.search(text):
        return say(CAN_DO, _then(desk, WHAT_NEXT) if desk.verified else _missing_id(desk))
    if _NEEDS_HELP.search(text):
        return _next(desk) if desk.verified else _who_first(desk, CAN_HELP)
    if _WANTS.search(text):
        return say(THE_QUOTE if _QUESTION.search(text) else "", ASK_WHERE) if desk.verified else _next(desk)
    if re.search(r"\b(thanks|thank you|cheers)\b", text, re.IGNORECASE):
        return say("You're welcome.", ANYTHING_ELSE)
    if chat.only_chat(text) or _introduces(desk) or desk.asked == "Who's calling?" and re.fullmatch(r"\W*(?:(?:its|it's|im|i am|this is|(?:my )?name is)\W+)?[^\W\d_]+\W*[^\W\d_]*\W*", text, re.I):
        return _next(desk)
    if desk.asked == WHAT_NEXT and yes:
        return say(WHICH_OF_THESE)
    if not desk.verified:
        return _who_first(desk, "" if desk.locked or chat.answers(text) or chat.reaction(text) else NOT_FOLLOWED)
    if _calls_it_off(desk):
        return say(ALL_RIGHT, ANYTHING_ELSE)
    if "?" in text and len(text.split()) > 3 and not chat.answers(text):
        return say(CANT_ANSWER, _then(desk, ANYTHING_ELSE if desk.sent else WHICH_OF_THESE))  # He did hear it.
    return say("" if chat.answers(text) else NOT_FOLLOWED, _then(desk, ANYTHING_ELSE if chat.answers(text) and (desk.sent or desk.found) else WHICH_OF_THESE))
