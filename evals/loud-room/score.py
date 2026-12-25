"""Says how well the page listened: from the results of calls.ts, and the sound it sent for each line.

    python evals/loud-room/score.py <folder with calls> <folder with results> [--texts texts.json]
    python evals/loud-room/score.py calls before after [--texts before.json after.json]        # Side by side.

A line is heard when one turn holds all of it, first word to last. It ends in time when the turn is over within 1.2 seconds
of the last word, and not before it. `texts.json` is what a recogniser wrote down for each .pcm file of the results (16 kHz,
16 bits), by its name. We used a free one on our own machine. It only stands in for Google's, so its figures say which way is
better, and not how often Google will be right.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

IN_TIME = 1.2
WHOLE = 0.12  # Seconds that may be missing at either end. No word is that short.

ONES = {word: number for number, word in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {word: 10 * number for number, word in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}


def numbers(text: str) -> list[str]:
    """Every number in it as figures: "two hundred and fifty", "$250" and "four four one two" too."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower()).replace("cust", " ")
    text = re.sub(r"(?<=\d)[-. ](?=\d\b)(?=(?:\d[-. ])*\d\b)", "", text)
    words = re.findall(r"\d+(?:\.\d+)?|[a-z]+", text)
    found: list[str] = []
    total, digits = None, ""
    for word in [*words, ""]:
        if re.fullmatch(r"\d+(?:\.0+)?", word):
            if total is not None:
                found.append(str(total))
                total = None
            digits += word.split(".")[0] if len(word.split(".")[0]) == 1 or not digits else ""
            if len(word.split(".")[0]) > 1 and digits != word.split(".")[0]:
                found.append(digits)
                digits = word.split(".")[0]
            continue
        if word in ("hundred", "thousand") and (total is not None or digits):
            total = (total if total is not None else int(digits)) * (100 if word == "hundred" else 1000)
            digits = ""
            continue
        if word in ONES and ONES[word] < 10 and (digits or total is None):
            digits += str(ONES[word])
            continue
        if digits and word in ONES | TENS:
            found.append(digits)
            digits = ""
        if word in ONES or word in TENS:
            more = ONES.get(word, TENS.get(word, 0))
            total = more if total is None else total + more
            continue
        if word == "and" and total is not None and total >= 100:
            continue
        if total is not None and digits:
            total += int(digits)
            digits = ""
        if digits:
            found.append(digits)
        if total is not None:
            found.append(str(total))
        total, digits = None, ""
    return [str(int(number)) if len(number) < 4 or not number.startswith("0") else number for number in found]


YES = re.compile(r"\b(?:yes|yeah|yep|yup|ok|okay|sure|go ahead|send it|do it)\b", re.IGNORECASE)
NO = re.compile(r"\b(?:no|nope|don't|wait|stop)\b", re.IGNORECASE)


def right(line: dict, said: str) -> str:
    """"right", "wrong" (another amount, or a yes for a no), or "missing": the clerk has to ask again."""
    text = said.lower()
    found = numbers(text)
    if line["numbers"]:
        if line["kind"] == "id":
            together = "".join(found)
            return "right" if all(number in together for number in line["numbers"]) else "missing"
        if not found:
            return "missing"
        if sorted(found) != sorted(line["numbers"]):
            return "wrong"
    yes, no = YES.search(text), NO.search(text)
    if line["kind"] in ("yes", "no", "back", "over"):
        if line["kind"] == "yes":
            return "wrong" if no else "right" if yes else "missing"
        return "right" if no else "wrong" if yes else "missing"
    return "right" if all(word in text for word in line["words"]) else "missing"


def judged(call: dict, lines: dict) -> list[dict]:
    """What became of each line, and of the noise around it."""
    found = []
    for at, line in enumerate(call["lines"]):
        first, last = line["turns"]
        turns = call["turns"][first:last]
        length = line["to"] - line["from"]

        def share(turn: dict) -> float:
            return max(0.0, min(turn["to"], line["to"]) - max(turn["from"], line["from"])) / length

        best = max(turns, key=share, default=None)
        whole = bool(best and best["from"] <= line["from"] + WHOLE and best["to"] >= line["to"] - WHOLE)
        last_turn = next((turn for turn in turns if turn["to"] >= line["to"] - WHOLE and share(turn) > 0), None)
        late = last_turn["ended"] - line["to"] if last_turn else None
        since = call["lines"][at - 1]["turns"][1] if at else 0
        alone = [turn for turn in call["turns"][since:last] if not turn["his"]]
        extra = sum(turn["seconds"] for turn in alone)
        if best:
            extra += max(0.0, line["from"] - 0.6 - best["from"]) + max(0.0, best["to"] - line["to"] - 0.8)
        held = (line["heldUp"] - line["clerk"]) if line["heldUp"] is not None and not line["over"] else None
        found.append({
            "call": call["id"], "room": call["room"], "strength": call["strength"], "device": call["device"], "kind": line["kind"], "name": line["name"],
            "heard": whole, "started": bool(best and best["from"] <= line["from"] + WHOLE), "late": late,
            "in_time": whole and late is not None and late <= IN_TIME, "extra": extra, "alone": len(alone), "held": held,
            "turn": best["name"] if best and share(best) > 0.1 else None, "noise_turns": [turn["name"] for turn in alone if turn["seconds"] >= 0.8],
        })
    return found


HEADS = ["Heard whole", "Ended in time", "Late, middle / worst tenth", "Noise sent, s a line", "He is held up"]
WORDS = ["Right", "Wrong", "Ask again"]
ORDER = {"quiet": 0, "low voice": 1, "traffic": 2, "crowd": 3, "music": 4, "song": 5, "talker": 6}


def cells(some: list[dict]) -> list[str]:
    late = sorted(line["late"] if line["late"] is not None else 21.0 for line in some)
    held = [line["held"] for line in some if line["held"] is not None]

    def percent(found: list[bool]) -> str:
        return f"{100 * sum(found) / max(1, len(found)):.0f} %"

    row = [percent([line["heard"] for line in some]), percent([line["in_time"] for line in some]), f"{median(late):.1f} / {late[int(len(late) * 0.9)]:.1f} s",
           f"{sum(line['extra'] for line in some) / len(some):.1f}", percent([one > 0.6 for one in held])]
    if "words" in some[0]:
        row += [percent([line["words"] == what for line in some]) for what in ("right", "wrong", "missing")]
    return row


def table(versions: list[list[dict]]) -> str:
    """One row for each room and strength. With two versions, each cell says what it was and what it is."""
    rows: dict = defaultdict(lambda: [[] for _ in versions])
    for at, lines in enumerate(versions):
        for line in lines:
            rows[(line["room"], line["strength"])][at].append(line)
    heads = ["Around the caller", "Caller above it", "Lines", *HEADS, *(WORDS if "words" in versions[0][0] else [])]
    out = ["| " + " | ".join(heads) + " |", "|" + " --- |" * len(heads)]
    for (room, strength), some in sorted(rows.items(), key=lambda row: (ORDER.get(row[0][0], 9), -(row[0][1] or 0))):
        found = [" → ".join(dict.fromkeys(both)) for both in zip(*map(cells, some))]
        out.append("| " + " | ".join([room, "" if strength is None else f"{strength} dB", str(len(some[0])), *found]) + " |")
    return "\n".join(out)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser()
    ask.add_argument("calls")
    ask.add_argument("results", nargs="+")
    ask.add_argument("--texts", nargs="*", default=[])
    given = ask.parse_args()
    lines = json.loads((Path(given.calls) / "lines.json").read_text(encoding="utf-8"))
    lines["half"] = {"kind": "pause", "numbers": lines["half1"]["numbers"], "words": lines["half2"]["words"]}
    versions = []
    for at, results in enumerate(given.results):
        calls = [call for part in sorted(Path(results).glob("results-*.json")) for call in json.loads(part.read_text(encoding="utf-8"))]
        found = [line for call in sorted(calls, key=lambda call: call["id"]) for line in judged(call, lines)]
        versions.append(found)
        if at >= len(given.texts):
            continue
        texts = json.loads(Path(given.texts[at]).read_text(encoding="utf-8"))
        for line in found:
            text = texts.get(line["turn"] or "", "")
            line["words"] = right({**lines[line["name"]], "kind": line["kind"]}, text) if text else "missing"
        sung = [text for line in found for name in line["noise_turns"] if (text := texts.get(name))]
        yes = sum(bool(YES.search(text)) and not NO.search(text) and len(text.split()) < 5 for text in sung)
        print(f"{results}: {len(sung)} turns with nobody in them were written down as words, {yes} of them as a yes.\n")
    print(table(versions))


if __name__ == "__main__":
    main()
