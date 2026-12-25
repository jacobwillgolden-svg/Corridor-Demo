"""A voice that breaks off. Now and then a stream of speech stalls, fails, or ends in the middle of a line and says that it's finished.
He takes the line up again from the sentence he was in, and a line cut short is never kept, or every later caller would hear it like that."""

from __future__ import annotations

BYTES_A_SECOND = 24_000 * 2
LETTERS_A_SECOND = 13.5  # A little slower than he speaks, so he rather says a sentence twice than leaves one out.
TOO_FAST = 25.0  # Letters a second. Nobody reads like that: some of the line is missing.
BARELY = 0.4  # Seconds. As good as nothing.


def seconds(sound: bytes | int) -> float:
    return (sound if isinstance(sound, int) else len(sound)) / BYTES_A_SECOND


def whole(read: str, sound: bytes | int) -> bool:
    """Whether there's enough sound for a line, as the voice reads it out."""
    return seconds(sound) >= len(read) / TOO_FAST


def rest_of(sentences: list[str], heard: float) -> str:
    """What he still has to say if his voice broke off after so many seconds: from the start of the sentence he was in."""
    if heard < BARELY:
        return " ".join(sentences)
    letters = heard * LETTERS_A_SECOND
    for at, sentence in enumerate(sentences):
        letters -= len(sentence) + 1
        if letters < 0:
            return " ".join(sentences[at:])
    return " ".join(sentences[-1:])
