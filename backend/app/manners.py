"""Filth said to the clerk gets one warning, and the next time he ends the call.

On 2026-12-20 a caller kept giving names like "Ass Munchkin", and every one of them cost an answer from the model.
Our own code decides here, before the model is asked. Being cross isn't filth: "what the fuck, it's slow", "oh shit" and
"stupid bot" go on as before, and so do real names such as Dick, Butt, Dikshit, Shital, Hassan or Cassandra.
"""

from __future__ import annotations

import re

_MASKED = ((re.compile(r"\bf[*#]+(?:c?k)?", re.IGNORECASE), "fuck"), (re.compile(r"\bs[*#]{2,}t?", re.IGNORECASE), "shit"), (re.compile(r"\ba[*#]{2}(?!\w)", re.IGNORECASE), "ass"))

# No harmless use at a payments desk.
_FILTH = (
    r"poop\w*|poo[- ]?poo|poo[- ]?(?:head|face|stain)s?|turds?|fart\w*|diarrh?o?ea|fa?eces|"
    r"butt[- ]?(?:holes?|munch\w*|heads?|face|plugs?|cracks?|cheeks?|lick\w*|sniff\w*)|bung[- ]?holes?|"
    r"(?:ass|arse)(?:[- ]?(?:holes?|hats?|wipes?|clowns?|munch\w*|lick\w*|fac(?:e|ed)|eat(?:er|ing)|kiss\w*|bandits?|goblins?))|"
    r"dick[- ]?(?:heads?|face|wad|suck\w*|cheese)|cock[- ]?(?:suck\w*|heads?)|cum[- ]?(?:shots?|dumpsters?|stains?)|jizz\w*|"
    r"penis(?:es)?|vaginas?|titt(?:y|ies)|tits|boob(?:s|ies)|dildos?|scrotums?|(?:ball|nut)[- ]?sacks?|blow[- ]?jobs?|hand[- ]?jobs?|"
    r"shit[- ]?(?:heads?|face|bags?|stains?|eat(?:er|ing))|porno?|rapists?|"
    r"nigg(?:er|a)s?|fagg?ots?|kikes?|spics?|chinks?|trann(?:y|ies)|wetbacks?|"
    r"cunts?|twats?|mother[- ]?fuckers?"
)
_AT_HIM = (
    r"(?:fuck|screw) (?:you|u|off|yourself|your\w*)|suck (?:my|on my|a|it|these|deez)\b|(?:kiss|lick|eat|smell) my \w+|eat (?:shit|ass|a dick)|"
    r"you(?:'re|’re| are)?(?: (?:a|an|such|little|stupid|dumb|fucking|big|total|ugly|piece|of|utter)){0,4} "
    r"(?:bitch|pricks?|fuckers?|dumb ?ass|jack ?ass|dip ?shit|bastard|pussy|wanker|whore|slut|dick|piece of shit)|"
    r"you(?:'re|’re| are)?(?: (?:a|an|such))* fucking (?:idiot|moron|retard)"
)
# "Ass management" is how speech to text wrote one of those names. "A big ass bill" and "a pain in the ass" aren't names.
_ASS_NAME = r"(?:^|\b(?:to|for|is|it's|name's|named|called|mr|mrs|ms|miss|dr|i'm|am)) ?ass[- ](?!off|backwards?|is|was|and|or|on|in|to|of|hurts?|long\b)\w+"
# Where a name goes. "Shit, I forgot the name" and "for fuck's sake" aren't one.
_IN_THE_NAME = (
    r"(?:name(?:'s| is)|named|called|\b(?:send|pay|give|transfer|wire|goes|going)\b[^.?!,]{0,40} (?:to|for)) (?:mr |mrs |ms |miss |dr )?"
    r"(?:fuck(?!ing\b|'|s sake|’)\w*|shit(?:ty|s)?|bitch\w*|poo|pee[- ]?pee|crap|asses)\b"
)
_A_BARE_NAME = r"\W*(?:fuck|shit|shitty|bitch|poo|crap) (?!this|that|it|off|me|no|sorry|wait|yes|yeah|i|i'm|man|dude|okay|ok|never|not|what|my|the|you|we|hold|hang|one|let|all|sake)[a-z]+(?: [a-z]+)?\W*"

_RUDE = re.compile(rf"\b(?:{_FILTH})\b|\b(?:{_AT_HIM})\b|{_ASS_NAME}|{_IN_THE_NAME}", re.IGNORECASE)
_BARE = re.compile(_A_BARE_NAME, re.IGNORECASE)


def filthy(text: str, he_said: str = "") -> bool:
    """Whether this line is filth. `he_said`: his last line, because after "What's their name?" a bare answer is a name."""
    for masked, word in _MASKED:
        text = masked.sub(word, text)
    text = " ".join(text.replace("’", "'").split())
    return bool(_RUDE.search(text)) or ("name" in he_said.lower() and bool(_BARE.fullmatch(text)))
