"""What people say around their business: hello, how are you, can you hear me. He answers in a few words, as somebody behind
a counter would, and then goes on with what he was doing. None of it is a request, a name or a yes.
"""

from __future__ import annotations

import re

_DAYTIME = re.compile(r"\bgood (morning|afternoon|evening)\b", re.IGNORECASE)
_HELLO = re.compile(r"^\W*(?:(?:yes|yeah|oh|um+|uh+|ok|okay|well|so)\W+)*(?:hi|hello|hey|hiya|howdy|greetings|good day)\b", re.IGNORECASE)
_HELLO_AGAIN = re.compile(r"^\W*(?:hello|hey|hi)\W*\?+\W*$|\bhello\W*\?", re.IGNORECASE)
_HOW_ARE_YOU = re.compile(
    r"\bhow(?:'s| is| are|'re) (?:you|ya|it going|things|everything|your (?:day|morning|afternoon|evening|night|week))\b(?! (?:going to|gonna|sending|able|so|programmed|built|made))|"
    r"\bhow (?:you|ya) doin\w*\b|\bhow (?:do you do|have you been)\b|\bhow are we (?:doing )?today\b|\b(?:and|what about) (?:you|yourself)\W*\?",
    re.IGNORECASE,
)
_HEARS = re.compile(r"\b(?:can|do|could) you hear me\b|\bam i (?:coming through|audible)\b|\bis (?:this|my) (?:thing|mic\w*|line|phone) (?:on|working)\b|^\W*(?:just )?testing\b", re.IGNORECASE)
_THERE = re.compile(r"\bis (?:any|some)(?:body|one) there\b|\bare you (?:still )?(?:there|with me)\b|\bany(?:body|one) (?:home|here)\b|\b(?:don't|do not|dont) (?:hang up|go away)\b", re.IGNORECASE)
_WHERE_AM_I = re.compile(
    r"\bis this (?:the |a |still )?(?:corridor|bank|payments? desk|right (?:number|place|desk|line)|place|company|desk|payments?)\b|"
    r"\b(?:have i|did i) (?:got|get|reached?|called?) (?:the |to )?(?:corridor|bank|payments? desk|right)\b|\bwhat (?:company|bank|place|number) is this\b|\bwho(?:'s| is) this\b|"
    r"\byou(?:'re| are) not (?:the|a|my) (?:\w+ )?(?:shop|store|bank|office|company|hospital|doctor|restaurant)\b|\b(?:bought|ordered) [^.?!]{2,40} from you\b|"
    r"\bam i (?:in|at|calling|through to) the (?:right|bank|payments? desk)\b|^\W*(?:taxi|pizza|hotel|hospital|pharmacy|restaurant|reception|help ?desk)\b[^.!]{0,12}\?",
    re.IGNORECASE,
)
_WISHES = re.compile(r"\b(?:merry christmas|happy (?:holidays?|new year|hanukk?ah|easter|thanksgiving|diwali|eid)|(?:nice|good|pleased|great) to (?:meet|talk to|hear from) you)\b", re.IGNORECASE)
_SORRY = re.compile(r"\bsorry (?:about that|for (?:the|that|being|taking|my)|i'm (?:slow|late|new|confused|a bit)|to (?:bother|keep) you)\b|\bmy (?:bad|apologies)\b", re.IGNORECASE)
_NEW_TO_THIS = re.compile(
    r"\b(?:first time|never done this|new (?:to|at) this|not (?:very |so |really |too )?(?:good|great) (?:with|at) (?:this|these|computers|technology|phones)|"
    r"i(?:'m| am) (?:lost|stuck|[6-9]\d|eighty|seventy|ninety|old|elderly|confused|a bit (?:lost|confused))|don't really (?:understand|know how)|bear with me|be patient)\b(?! ?\d)",
    re.IGNORECASE,
)
_FED_UP = re.compile(
    r"\b(?:tak(?:es|ing) (?:forever|so long|too long|ages)|so (?:complicated|difficult|slow|hard|annoying)|too (?:complicated|slow)|ridiculous|frustrat\w+|annoy(?:ed|ing)|fed up|"
    r"i(?:'ve| have)? (?:already|just) (?:told|said|gave|given)|how many times|keep asking|(?:so many|too many|a lot of) questions|waste (?:of )?time|(?:not|isn't|isnt|doesn't|doesnt) work(?:ing)?|"
    r"(?:this|it)(?:'s| is)? (?:\w+ )?(?:outrageous|unacceptable|insane|hopeless|stupid|nonsense|bullshit|crap|shit|robbery|theft|(?:a|such a|some kind of a?) ?(?:joke|disgrace|scandal))|i(?:'m| am) (?:\w+ )?(?:angry|furious|mad|upset|annoyed)|"
    r"(?:you|this|bot|thing|demo)(?:'re| are|'s| is) (?:so |too |really |very )?slow|for (?:god|heaven|pete)'?s sake|come on)\b",
    re.IGNORECASE,
)

_LOSS = re.compile(
    r"\b(?:passed away|died|(?<!i'm )(?<!i am )(?<!im )dying|funeral|burial|(?:my|his|her|our) \w+(?:'s| is| just)? (?:dead|gone forever)|"
    r"lost my (?:\w+ )?(?:mother|mom|mum|father|dad|brother|sister|son|daughter|husband|wife|child|grandmother|grandfather))\b", re.IGNORECASE
)
_ILL = re.compile(r"\b(?:in (?:the )?hospital|(?:very|i'm|i am|he's|she's|feeling) (?:sick|ill|unwell)|i(?:'m| am) (?:\w+ )?(?:tired|exhausted|desperate|broke|dying|in (?:trouble|pain))|surgery|operation|cancer|had an accident|medicine for|lost (?:her|his|their|my) (?:job|house|home)|flood|earthquake|hurricane)\b", re.IGNORECASE)
_JOY = re.compile(r"\b(?:birthday|wedding|graduat\w+|new baby|anniversary|getting married|engaged)\b", re.IGNORECASE)
_PRAISE = re.compile(
    r"\b(?:you're|you are|ur) (?:the best|a star|a (?:life ?saver|legend|gem|angel)|great|awesome|amazing|wonderful|brilliant|fantastic)\b|\byou rock\b|"
    r"\b(?:great|good|excellent|amazing|fantastic|lovely|wonderful) (?:service|job|work|help)\b|\b(?:well|nicely) done\b|\b(?:much appreciated|i appreciate (?:it|that|this|your))\b|"
    r"\bthat was (?:quick|easy|fast|great|painless)\b", re.IGNORECASE
)
_BLESS = re.compile(r"\bgod bless\b|\bbless you\b|\b(?:you're|you are) (?:very |so |too )?(?:kind|sweet|helpful|nice|lovely)\b", re.IGNORECASE)

SO_SORRY = "I'm so sorry for your loss."
SORRY_TO_HEAR = "I'm sorry to hear that. Let's get this done."
HOW_LOVELY = "How lovely."
THIS_DESK = "This is the Corridor payments desk."
I_AM_WELL = "I'm well, thanks for asking."
I_HEAR_YOU = "I can hear you fine."
I_AM_HERE = "I'm right here."
SAME_TO_YOU = "Thank you, the same to you."
KIND_WORDS = "That's kind of you, thank you."
NO_TROUBLE = "No trouble at all."
STEP_BY_STEP = "No problem, we'll take it one step at a time."
KEEP_IT_SHORT = "I hear you, and I'll keep this short."


BE_QUICK = "I'll be quick."
THANK_YOU = "Thank you."
GET_THERE = "We'll get there."
YOUR_WORD = "I'll take your word for it, I'm always at this desk."
RECORDED = "This page keeps a record of the call."
I_DID = "I did."
GLAD = "Glad to hear it."
QUITE_ALL_RIGHT = "That's quite all right."
CAREFUL = "I'll be careful with it."
GOT_THAT = "Got that."
I_SEE, ALL_RIGHT_THEN, OF_COURSE = "I see.", "All right.", "Of course."

SORRY_WAIT = "I'm sorry about the wait."
NO_WORRY = "No need to worry, nothing moves without your clear yes."

_REMARKS = tuple((re.compile(pattern, re.IGNORECASE), line) for pattern, line in (
    (r"\b(?:i'm|im|i am) in (?:a |such a )?(?:hurry|rush)\b|\b(?:it's|its|this is) (?:very |really |so )?urgent\b|\bhurry(?: up)?\b|\b(?:don't|do not|dont) have (?:much|a lot of|any|long|all day)\b|\bbe quick\b", BE_QUICK),
    (r"\bwaiting (?:since|for) (?:yesterday|hours|days|ages|weeks|so long|a (?:long|week|day)|(?:two|three|four|\d+) \w+|\w+day|last \w+|this morning)\b", SORRY_WAIT), (r"^\W*(?:no (?:rush|hurry)|take your time)\b", THANK_YOU), (r"\bi(?:'m| am) (?:\w+ )?(?:worried|scared|nervous|afraid|anxious)\b", NO_WORRY), (r"\bi(?:'m| am) (?:running |already )?late\b", BE_QUICK),
    (r"\bhope (?:this|it|that) (?:works|goes|helps)\b", GET_THERE),
    (r"\b(?:weather|raining|snowing|sunny|freezing|so (?:hot|cold)|(?:lovely|nice|beautiful) day)\b(?!.*\?)", YOUR_WORD),
    (r"\byou (?:sound|seem) (?:\w+ )?(?:nice|kind|friendly|lovely|great|good|sweet)\b", KIND_WORDS),
    (r"\b(?:recorded|recording|taped|monitored)\b[^.!]*\?", RECORDED),
    (r"\bdid you (?:get|catch|hear|understand) (?:that|me|it|all (?:of )?that)\b|^\W*(?:got|heard) (?:that|it|me)\W*\?", I_DID),
    (r"^\W*(?:i'm|im|i am) (?:fine|good|well|great|doing (?:well|fine|good))\b|^\W*not (?:too )?bad\b", GLAD),
    (r"\b(?:it's|its|that's) (?:private|personal|my business|between us)\b|\brather not say (?:why|what)\b", QUITE_ALL_RIGHT),
    (r"\blot of money (?:for|to) (?:me|us)\b", CAREFUL),
    (r"^\W*(?:sorry|excuse me|pardon)\b[^.?!]*\b(?:that was|he's|she's|they're|my \w+)\b|\bbe quiet\b|\bshh+\b|\bstop that\b|\bnot you\b", NO_TROUBLE),
    (r"\b[a-z] as in \w+|\blike the \w+|^\W*(?:that's|it's) (?:[a-z]\W+)+[a-z]\W*$", GOT_THAT),
))  # fmt: skip
_SAYS_WHY = re.compile(r"^\W*(?:it's|its|it is|this is|that's) for (?:(?:his|her|their|my|our|the|a) )?(?!me\b|him\b|her\b|them\b)\w+", re.IGNORECASE)
_ASKS_FOR = re.compile(r"\b(?:want|need|(?:'d|would) like|send|transfer|wire|buy|sell|swap|help)\b", re.IGNORECASE)
_TELLS = re.compile(r"^\W*(?:(?:oh|and|but|so|well|yes|no|you know|actually|before you ask)\W+)*(?:he|she|they|it|my|your|we|i|the|last|that|this|there)(?:'\w+)?\b", re.IGNORECASE)


_ON_THEIR_ACCOUNT = re.compile(
    r"\b(?:my|the) (?:\w+ )?(?:account|card|balance|limits?|money|savings|id|bank)\b|\bi(?:'m| am) (?:already |still |all )?(?:verified|checked|on hold|allowed|cleared|approved|fine|good for|under|over)\b|"
    r"\bi(?:'ve| have)? (?:already )?(?:passed|have|got|own|hold)\b", re.IGNORECASE
)


def reaction(text: str, turn: int = 0) -> str:
    """What he says to a remark before he asks again. "He's my brother." "I see." Without it the same question came back, whatever they said."""
    text = (text or "").replace("\u2019", "'")
    if found := next((line for asks, line in _REMARKS if asks.search(text)), ""):
        return found
    if "?" in text or len(text.split()) < (2 if re.match(r"\W*(?:i'm|it's|that's|he's|she's|we're|they're|this is)\b", text, re.IGNORECASE) else 3):
        return ""
    if _SAYS_WHY.search(text):
        return OF_COURSE
    if not _TELLS.search(text) or _ASKS_FOR.search(text):
        return ""
    return I_SEE if _ON_THEIR_ACCOUNT.search(text) else (I_SEE, ALL_RIGHT_THEN)[turn % 2]  # "All right", to "I'm verified", would agree with it.


def first_words(text: str, greeted: bool, name: str = "") -> str:
    """What he says first, before he goes on. `greeted`: they have said hello already, and nobody does that twice. `name`:
    what they've just said they're called."""
    text = (text or "").replace("\u2019", "'")
    said = []
    if not greeted:
        time = _DAYTIME.search(text)
        if time or name or _HELLO.search(text):
            said.append(f"{f'Good {time[1].lower()}' if time else 'Hello'}{f', {name}' if name else ''}.")
    if _LOSS.search(text):
        said.append(SO_SORRY)
    elif _ILL.search(text):
        said.append(SORRY_TO_HEAR)
    elif _HOW_ARE_YOU.search(text):
        said.append(I_AM_WELL)
    elif _WHERE_AM_I.search(text):
        said.append(THIS_DESK)
    elif _HEARS.search(text):
        said.append(I_HEAR_YOU)
    elif _THERE.search(text) or greeted and _HELLO_AGAIN.search(text):
        said.append(I_AM_HERE)
    elif _WISHES.search(text) or _BLESS.search(text):
        said.append(SAME_TO_YOU)
    elif _PRAISE.search(text):
        said.append(KIND_WORDS)
    elif _JOY.search(text):
        said.append(HOW_LOVELY)
    elif _SORRY.search(text):
        said.append(NO_TROUBLE)
    elif _NEW_TO_THIS.search(text):
        said.append(STEP_BY_STEP)
    elif _FED_UP.search(text):
        said.append(KEEP_IT_SHORT)
    return " ".join(said)


def answers(text: str) -> bool:
    """He has something to say to it besides hello, so "I didn't follow" would be untrue."""
    return bool(first_words(text, True)) or reaction(text) not in ("", I_SEE, OF_COURSE)


def only_chat(text: str) -> bool:
    """Nothing in the line but that, so he goes on as if it hadn't been a question he missed."""
    return bool(first_words(text, False)) and len(re.findall(r"\w+", text)) < 12
