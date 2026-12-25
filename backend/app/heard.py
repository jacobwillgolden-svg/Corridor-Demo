"""What a page says of each of his lines: how much of it was heard, and what stopped it. Numbers and a few set words. Nothing that was
said, and nothing about who called, so it can stand in the server's log. frontend/src/call-record.ts writes it."""

from __future__ import annotations

import re
from typing import Any

MOST_LINES = 60  # On one call,
MOST_STOPS = 6  # and in one line.
_LINE = ("line", "letters", "written", "came", "heard", "waited", "gap", "holes", "silent", "stuck")
_STOP = ("at", "level", "limit", "his", "sure", "took", "held")
_ENDS = {"all", "cut", "typed", "hung up", "sound stopped", "line lost", "over"}
_WAS = {"caller", "scrap"}
_THEN = {"went on", "cut"}
_STATES = re.compile(r"(?:running|suspended|interrupted|closed)(?:, (?:running|suspended|interrupted|closed))*")


def _numbers(given: dict[str, Any], names: tuple[str, ...]) -> dict[str, float]:
    found = {}
    for name in names:
        value = given.get(name)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and -2 < value < 100_000:
            found[name] = round(float(value), 2)
    return found


def _one_of(words: set[str], value: Any) -> str:
    return value if isinstance(value, str) and value in words else ""


def line(given: dict[str, Any]) -> dict[str, Any]:
    """Only what belongs there. A page can send anything."""
    found: dict[str, Any] = _numbers(given, _LINE)
    found["end"] = _one_of(_ENDS, given.get("end")) or "?"
    sound = str(given.get("sound") or "")[:80]
    if _STATES.fullmatch(sound):
        found["sound"] = sound
    stops = given.get("stops")
    found["stops"] = [
        {**_numbers(stop, _STOP), "was": _one_of(_WAS, stop.get("was")) or "?", "then": _one_of(_THEN, stop.get("then"))}
        for stop in (stops[:MOST_STOPS] if isinstance(stops, list) else [])
        if isinstance(stop, dict)
    ]
    return found


def in_short(found: dict[str, Any]) -> str:
    """One line for the server's log."""
    get = found.get
    parts = [f"heard {get('heard', 0)} of {get('came', 0)} s", f"end: {get('end')}"]
    if get("written"):
        parts.append(f"{get('written'):.0f} of {get('letters', 0):.0f} letters only written")
    if get("holes"):
        parts.append(f"{get('holes'):.0f} holes, {get('silent')} s")
    for one in found["stops"]:
        parts.append(f"{one['was']} at {one.get('at')} s, level {one.get('level')} over {one.get('limit')}: {one['then'] or 'open'}")
        if one.get("held"):
            parts[-1] += f", silent for {one['held']} s"
    if get("sound"):
        parts.append(f"sound {get('sound')}")
    if get("stuck"):
        parts.append(f"clock stood still {get('stuck'):.0f} times")
    return "; ".join([*parts, f"first sound after {get('waited', 0)} s", f"longest wait for more {get('gap', 0)} s"])
