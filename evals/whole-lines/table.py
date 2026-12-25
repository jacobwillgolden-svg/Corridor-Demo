"""How well he finished his lines, from the results of lines.ts.

    python evals/whole-lines/table.py <results> [<results of another version>]
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

STUTTER = 0.1  # Seconds. A shorter hole in a word is no break, but he sounds torn.


def rows(folder: str) -> dict[str, list[str]]:
    calls = [call for part in sorted(Path(folder).glob("lines-*.json")) for call in json.loads(part.read_text(encoding="utf-8"))]
    kinds = defaultdict(list)
    for call in calls:
        kinds[call["kind"]].append(call)
    found = {}
    for kind, some in kinds.items():
        said = [line for call in some for line in call["said"]]
        speech = sum(line["seconds"] for line in said)
        every = [pause for line in said for pause in line["pauses"]]
        pauses = [pause for pause in every if pause > STUTTER]
        smooth = sum(line["heard"] > 0.985 and not line["pauses"] for line in said)
        ended = sum(bool(line["why"]) for line in said)
        begins = sorted(line["begins"] for line in said)
        found[kind] = [
            f"{100 * smooth / len(said):.0f} %", f"{60 * len(pauses) / speech:.1f}", f"{sum(pauses) / len(pauses):.1f} s" if pauses else "",
            f"{100 * sum(every) / (speech + sum(every)):.0f} %", f"{60 * (len(every) - len(pauses)) / speech:.0f}", f"{begins[len(begins) // 2]:.1f} s", f"{ended} of {len(said)}" if ended else "",
        ]
    return found


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    tables = [rows(folder) for folder in sys.argv[1:]]
    heads = ["Said without a break", "Breaks a minute", "Each lasts", "Silent in the middle", "Stutters a minute", "Begins after", "Never finished"]
    print("| What is going on | " + " | ".join(heads * len(tables)) + " |")
    print("|" + " --- |" * (1 + len(heads) * len(tables)))
    for kind in tables[0]:
        print("| " + " | ".join([kind, *(cell for table in tables for cell in table.get(kind, [""] * len(heads)))]) + " |")


if __name__ == "__main__":
    main()
