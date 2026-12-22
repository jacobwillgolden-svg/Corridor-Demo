"""When Gemini can't be used (no money left, key refused, or down), calls go on without it.

The scripted clerk uses the same payment tools and checks. Replies appear as text.
"""

from __future__ import annotations

import logging
import re
import threading
import time

log = logging.getLogger("corridor.backup")

NO_MONEY_SECONDS = 15 * 60
DOWN_SECONDS = 60

_NO_MONEY = re.compile(
    r"\b(401|402|403|429)\b|quota|billing|credit|exhausted|api[ _]key|permission|rate.?limit|prepay", re.IGNORECASE
)
_LOCK = threading.Lock()
_until = 0.0
_misses = 0


def one_model_is_full(detail: object) -> bool:
    """One model had its requests for this minute or this day, or the voice is gone. The account isn't out of money."""
    return bool(re.search(r"per minute|requests for the day|voice was not found", str(detail), re.IGNORECASE))


def failed(detail: object) -> bool:
    """Note a failed Gemini request. True when it can't work again soon, so this call shouldn't ask again."""
    global _until, _misses
    if one_model_is_full(detail):
        return False
    no_money = bool(_NO_MONEY.search(str(detail)))
    with _LOCK:
        _misses += 1
        if no_money or _misses >= 3:
            _until = max(_until, time.monotonic() + (NO_MONEY_SECONDS if no_money else DOWN_SECONDS))
            log.warning("Gemini is out (%s): calls go on with the backup", "quota or key" if no_money else "not answering")
    return no_money


def worked() -> None:
    global _misses
    with _LOCK:
        _misses = 0


def gemini_out() -> bool:
    with _LOCK:
        return time.monotonic() < _until


def reset_for_tests() -> None:
    global _until, _misses
    with _LOCK:
        _until, _misses = 0.0, 0
