"""A voice that breaks off. Now and then a stream of speech stalls, fails, or ends in the middle of a line and says that it's finished.
He takes the line up again from the sentence he was in, and a line cut short is never kept, or every later caller would hear it like that."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable, Iterator

log = logging.getLogger("corridor.voice")

BYTES_A_SECOND = 24_000 * 2
LETTERS_A_SECOND = 13.5  # A little slower than he speaks, so he rather says a sentence twice than leaves one out.
TOO_FAST = 25.0  # Letters a second. Nobody reads like that: some of the line is missing.
BARELY = 0.4  # Seconds. As good as nothing.
PIECE = BYTES_A_SECOND // 5  # A line that was made before is here in one piece of 300 KB. Nobody waits for the whole of it, and no pong waits behind it.
FIRST_SOUND_SECONDS = 6.0  # For a new line. His words are on the screen meanwhile, and without a sound they would be all there is.


def seconds(sound: bytes | int) -> float:
    return (sound if isinstance(sound, int) else len(sound)) / BYTES_A_SECOND


def whole(read: str, sound: bytes | int) -> bool:
    """Whether there's enough sound for a line, as the voice reads it out."""
    return seconds(sound) >= len(read) / TOO_FAST


def rest_of(sentences: list[str], heard: float) -> list[str]:
    """What he still has to say if his voice broke off after so many seconds: from the start of the sentence he was in."""
    if heard < BARELY:
        return sentences
    letters = heard * LETTERS_A_SECOND
    for at, sentence in enumerate(sentences):
        letters -= len(sentence) + 1
        if letters < 0:
            return sentences[at:]
    return sentences[-1:]


class Voice:
    """One line, piece by piece while it's being made. `ask` gives the pieces for a text. If they break off in the middle, it's asked
    once more for the rest. `patience`: so many seconds he waits for a piece at most, once he speaks."""

    def __init__(self, sentences: list[str], ask: Callable[[str], Iterator[bytes]], patience: float) -> None:
        self._sentences = sentences  # What he still has to say.
        self._ask = ask
        self._patience = patience
        self.broke_off = 0.0  # Seconds he had said by then.
        self._begin()

    def _begin(self) -> None:
        self._pieces = self._ask(self.unsaid)
        self._here = b""  # Not handed on yet.
        self._came, self._since = 0, 0.0

    @property
    def unsaid(self) -> str:
        """The line, or what he still had to say when he began again."""
        return " ".join(self._sentences)

    def _waits(self) -> float:
        """The next piece may take as long as there's something left to play, and a second more."""
        if not self._came:
            return FIRST_SOUND_SECONDS
        return min(self._patience, max(1.5, seconds(self._came) - (time.monotonic() - self._since) + 1.0))

    async def next(self) -> bytes | None:
        """The next piece, or nothing once that was all. Raises what broke it if there's no going on."""
        while not self._here:
            try:
                async with asyncio.timeout(self._waits()):
                    piece = await asyncio.to_thread(next, self._pieces, None)
            except Exception as exc:
                if self.broke_off or seconds(self._came) < BARELY:
                    raise
                self.close()
                self.broke_off = round(seconds(self._came), 1)
                self._sentences = rest_of(self._sentences, seconds(self._came))
                log.warning("his voice broke off after %.1f s (%s), so he says the last %d letters again", self.broke_off, type(exc).__name__, len(self.unsaid))
                self._begin()
                continue
            if piece is None:
                return None
            self._since = self._since or time.monotonic()
            self._came += len(piece)
            self._here = piece
        await asyncio.sleep(0)  # The other calls get their turn.
        piece, self._here = self._here[:PIECE], self._here[PIECE:]
        return piece

    def close(self) -> None:
        with contextlib.suppress(ValueError, AttributeError):  # Still making a piece after a timeout.
            self._pieces.close()
