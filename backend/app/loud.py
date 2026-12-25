"""A line said in a loud room: he rather asks again than guesses.

With music around the caller a "yeah" can be the singer's, and speech to text may write down a number that nobody said. So a
yes that would send money has to say what to do, and a number has to be heard alike twice. Nothing here decides about money.
It only decides what counts as heard, before the rules see it.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from app.config import MISHEARD
from app.numbers import extract_numbers
from app.policy import caller_digit_stream
from app.script import NOT_FOLLOWED, NOT_FOLLOWED_AGAIN

COME_CLOSER = "It's loud where you are. Come closer to the microphone and say it once more, or type it to me."
WHOLE_YES = "It's loud there, so a plain yes won't do. Say: yes, send it. Or tap the button."
WHOLE_YES_SWAP = "It's loud there, so a plain yes won't do. Say: yes, swap it. Or tap the button."
WAS_THAT_A_YES = "Was that a yes? Then say: yes, send it. Or tap the button."
WAS_THAT_A_YES_SWAP = "Was that a yes? Then say: yes, swap it. Or tap the button."
WHICH_NUMBER = "The noise got into that number. Say it once more, or type it to me."
TYPE_IT = "I still can't make it out. Type it to me, and I'll carry on."
LINES = (COME_CLOSER, WHOLE_YES, WHOLE_YES_SWAP, WHICH_NUMBER, TYPE_IT)

_WHAT_TO_DO = re.compile(r"\b(?:send|swap|confirm|transfer)\b", re.IGNORECASE)
_GO_AHEAD = re.compile(r"\b(?:yes|yeah|yep|yup|sure|okay|ok)\b.*\bgo ahead\b", re.IGNORECASE)


class How(NamedTuple):
    """What the page says with the end of what was said."""

    noisy: bool = False  # With music or voices around them that aren't much quieter than they are.
    aside: bool = False  # A sound of half a second or less, and he went on over it.


def whole_yes(text: str) -> bool:
    """"Yes, send it", and not the "yeah, yeah" that every other song has."""
    return bool(_WHAT_TO_DO.search(text) or _GO_AHEAD.search(text))


def _numbers(text: str) -> tuple[list[float], str]:
    text = re.sub(r"\blast (?:four|4)\b", " ", text, flags=re.IGNORECASE)  # "And the last four, four four one two."
    return sorted(extract_numbers(text)), caller_digit_stream([text])


def has_a_number(text: str) -> bool:
    return any(_numbers(text))


def same_numbers(one: str, other: str) -> bool:
    """Written differently is fine: "250 dollars" and "two hundred and fifty", "4412" and "four four one two"."""
    (amounts, digits), (others, other_digits) = _numbers(one), _numbers(other)
    return amounts == others or bool(digits) and digits == other_digits


def cant_make_it_out(line: str, noisy: bool) -> bool:
    """The model made nothing of what it was given, or in a loud room the script, which else goes on with a question of its own."""
    return line.strip().startswith((MISHEARD, NOT_FOLLOWED, NOT_FOLLOWED_AGAIN) if noisy else MISHEARD)


class Lost:
    """How often in a row he couldn't make out what was said. He asks once, then he offers typing, and then he leaves it to the
    page, which offers it all the while. Otherwise he goes round in "I didn't catch that"."""

    def __init__(self) -> None:
        self.times = 0

    def again(self, line: str) -> str:
        """What he says now, or nothing."""
        self.times += 1
        return line if self.times == 1 else TYPE_IT if self.times == 2 else ""

    def found(self) -> None:
        self.times = 0
