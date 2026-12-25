"""The answers he gives word for word, made once by Google's voice and kept.

Google makes 100 lines a day for each voice model. These are asked for one at a time while nobody is calling, and only on a day that has
hardly begun, so a caller never goes without because of them. Once kept (SAID_DIR), they cost nothing and are heard on a day that is used up.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from app import config, limits, loud, said_before, script
from app.gemini import speak_stream
from app.guard import FIXED_LINE
from app.seed import CORRIDORS

log = logging.getLogger("corridor.stock")

MOST_A_DAY = 40  # Of the day's requests, whoever made them. The rest is for callers.
EVERY = 60.0
LOOK_AGAIN = 1800.0

LINES = (
    config.HELLO,
    # Who is calling.
    f"{script.ASK_ID} {script.ON_SCREEN}",
    script.ASK_PHONE,
    script.ASK_ID_ONLY,
    f"{script.BOTH_AGAIN} {script.ON_SCREEN}",
    script.BOTH_ONCE_MORE,
    f"Thank you. {script.WHAT_NEXT}",
    config.LIMITS_FIRST,
    # What they want.
    config.WHICH_COUNTRY,
    script.ASK_WHERE,
    script.ASK_AMOUNT,
    script.ASK_NAME,
    script.ASK_LAST_NAME,
    script.WHAT_NEXT,
    config.OVER_LIMIT,
    config.OVER_LIMIT_SWAP,
    config.SCAM,
    # Yes, no, and how it ends.
    config.CLEAR_YES,
    config.AFTER_NO,
    f"{script.CANCELLED} {script.ANYTHING_ELSE}",
    config.SENT_PLAINLY,
    config.SWAPPED,
    *(f"The transfer is sent and should arrive in about {minutes} minutes. Anything else?" for minutes in sorted({row["eta_minutes"] for row in CORRIDORS.values()})),
    config.GOODBYE,
    config.OUT_OF_TIME,
    config.ENOUGH,
    config.HANDED_OVER,
    # When he can't follow.
    config.MISHEARD,
    config.CANT_HEAR,
    loud.COME_CLOSER,
    loud.BE_CERTAIN,
    loud.TYPE_IT,
    config.ENGLISH,
    FIXED_LINE,
)


def fill(wait: Callable[[float], None] = time.sleep) -> None:
    """Makes what is missing. One that is there counts as used, so it isn't the next to be cleared away."""
    if not said_before.keeps():
        return
    made = 0
    for line in LINES:
        if said_before.find(line):
            continue
        while not limits.tts.quiet(config.TTS_MODEL, MOST_A_DAY):
            wait(LOOK_AGAIN)
        try:
            for _ in speak_stream(line, True):
                pass
            made += 1
        except Exception as exc:
            log.warning("a line isn't kept yet: %s", type(exc).__name__)
        wait(EVERY)
    log.info("his own lines: %d made, %d of %d kept", made, sum(bool(said_before.find(line)) for line in LINES), len(LINES))
