"""A line said in a loud room: he rather asks again than guesses.

With music around the caller a "yeah" can be the singer's, and speech to text may write down a number that nobody said. So a
yes that would send money has to say what to do, and it and every number have to be heard alike twice. Nothing here decides about
money. It only decides what counts as heard, before the rules see it.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from app.config import MISHEARD
from app.numbers import extract_numbers
from app.policy import caller_digit_stream
from app.script import _AGAIN as ASKS_TO_HEAR_IT_AGAIN
from app.script import NOT_FOLLOWED, NOT_FOLLOWED_AGAIN

COME_CLOSER = "It's loud where you are. Come closer to the microphone and say it once more, or type it to me."
# There's no "yes", "sure" or "send it" in it. His own voice in the microphone would be one, and theirs over his last words would pass for his.
BE_CERTAIN = "I want to be certain I heard you. Tell me in a few words what to do, or tap the button."
WHICH_NUMBER = "The noise got into that number. Say it once more, or type it to me."
TYPE_IT = "I still can't make it out. Type it to me, and I'll carry on."

_WHAT_TO_DO = re.compile(r"\b(?:send|swap|sell|buy|confirm|transfer)\b", re.IGNORECASE)
_AN_AMOUNT = re.compile(r"[$€£]|\d\.\d|\d\s?k\b|\b(?:hundred|thousand|grand|million|half|quarter|point|dollars?|bucks|cents?|usd[tc]?|btc|eth|bitcoins?|ether|coins?)\b", re.IGNORECASE)
_GO_AHEAD = re.compile(r"\b(?:yes|yeah|yep|yup|sure|okay|ok)\b.*\bgo ahead\b", re.IGNORECASE)


class How(NamedTuple):
    """What the page says with the end of what was said."""

    noisy: bool = False  # With music or voices around them that aren't much quieter than they are.
    aside: bool = False  # A short sound, and he went on over it.
    k: int = 0  # Which of the sounds over him it is. The answer to it says so too, for they may have spoken again by then.
    kept: bool = False  # A yes that was tapped waits on the page until he has finished.


def whole_yes(text: str) -> bool:
    """"Yes, send it", and not the "yeah, yeah" that every other song has."""
    return bool(_WHAT_TO_DO.search(text) or _GO_AHEAD.search(text))


def _numbers(text: str) -> tuple[list[float], str]:
    text = re.sub(r"\b(\d+(?:\.\d+)?)\s?k\b", lambda said: f"{float(said[1]) * 1000:g}", text, flags=re.IGNORECASE)
    text = re.sub(r"\blast (?:four|4)\b", " ", text, flags=re.IGNORECASE)  # "And the last four, four four one two."
    return sorted(extract_numbers(text)), caller_digit_stream([text])


def has_a_number(text: str) -> bool:
    return any(_numbers(text))


def same_numbers(one: str, other: str) -> bool:
    """Written differently is fine: "250 dollars" and "two hundred and fifty", "4412" and "four four one two". But only an ID may be
    compared figure by figure: "2 hundred" and "2 thousand" have the same."""
    (amounts, digits), (others, other_digits) = _numbers(one), _numbers(other)
    return amounts == others or len(digits) >= 4 and digits == other_digits and not _AN_AMOUNT.search(f"{one} {other}")


def cant_make_it_out(line: str, noisy: bool) -> bool:
    """The model made nothing of what it was given, or in a loud room the script, which else goes on with a question of its own."""
    return line.strip().startswith((MISHEARD, NOT_FOLLOWED, NOT_FOLLOWED_AGAIN) if noisy else MISHEARD)


class Lost:
    """How often in a row he couldn't make out what was said. He asks once, then he offers typing, and then he leaves it to the
    page, which offers it all the while. Otherwise he goes round in "I didn't catch that"."""

    def __init__(self) -> None:
        self.times = 0
        self.lines: list[str] = []
        self.stage, self.old = "", 0

    def again(self, line: str) -> str:
        """What he says now, or nothing."""
        self.times += 1
        return line if self.times == 1 else TYPE_IT if self.times == 2 else ""

    def found(self) -> None:
        self.times = 0

    def round_again(self, line: str, stage: str, said: str) -> bool:
        """Twice in a row he'd say what he has said before, the call hasn't moved, and nobody asked to hear it again. It's a song that goes on,
        and he reads the transfer out to it each time."""
        if stage != self.stage:
            self.stage, self.old = stage, 0
            self.lines.clear()
        self.old = self.old + 1 if line in self.lines else 0
        self.lines.append(line)
        return self.old > 1 and not ASKS_TO_HEAR_IT_AGAIN.search(said)
