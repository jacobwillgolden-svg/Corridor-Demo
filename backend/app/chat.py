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
    r"\bam i (?:in|at|calling|through to) the (?:right|bank|payments? desk)\b",
    re.IGNORECASE,
)
_WISHES = re.compile(r"\b(?:merry christmas|happy (?:holidays?|new year|hanukk?ah|easter|thanksgiving|diwali|eid)|(?:nice|good|pleased|great) to (?:meet|talk to|hear from) you)\b", re.IGNORECASE)
_SORRY = re.compile(r"\bsorry (?:about that|for (?:the|that|being|taking|my)|i'm (?:slow|late|new|confused|a bit)|to (?:bother|keep) you)\b|\bmy (?:bad|apologies)\b", re.IGNORECASE)
_NEW_TO_THIS = re.compile(
    r"\b(?:first time|never done this|new (?:to|at) this|not (?:very |so |really |too )?(?:good|great) (?:with|at) (?:this|these|computers|technology|phones)|"
    r"i(?:'m| am) (?:[6-9]\d|eighty|seventy|ninety|old|elderly|confused|a bit (?:lost|confused))|don't really (?:understand|know how)|bear with me|be patient)\b(?! ?\d)",
    re.IGNORECASE,
)
_FED_UP = re.compile(
    r"\b(?:tak(?:es|ing) (?:forever|so long|too long|ages)|so (?:complicated|difficult|slow|hard|annoying)|too (?:complicated|slow)|ridiculous|frustrat\w+|annoy(?:ed|ing)|fed up|"
    r"i(?:'ve| have)? (?:already|just) (?:told|said|gave|given)|how many times|keep asking|(?:so many|too many|a lot of) questions|waste (?:of )?time|(?:not|isn't|isnt|doesn't|doesnt) work(?:ing)?|"
    r"(?:you|this|bot|thing|demo)(?:'re| are|'s| is) (?:so |too |really |very )?slow|for (?:god|heaven|pete)'?s sake|come on)\b",
    re.IGNORECASE,
)

_LOSS = re.compile(
    r"\b(?:passed away|died|(?<!i'm )(?<!i am )(?<!im )dying|funeral|burial|(?:my|his|her|our) \w+(?:'s| is| just)? (?:dead|gone forever)|"
    r"lost my (?:\w+ )?(?:mother|mom|mum|father|dad|brother|sister|son|daughter|husband|wife|child|grandmother|grandfather))\b", re.IGNORECASE
)
_ILL = re.compile(r"\b(?:in (?:the )?hospital|very (?:sick|ill)|surgery|operation|cancer|had an accident|medicine for|lost (?:her|his|their|my) (?:job|house|home)|flood|earthquake|hurricane)\b", re.IGNORECASE)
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
    return bool(first_words(text, True))


def only_chat(text: str) -> bool:
    """Nothing in the line but that, so he goes on as if it hadn't been a question he missed."""
    return bool(first_words(text, False)) and len(re.findall(r"\w+", text)) < 12
