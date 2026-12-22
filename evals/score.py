"""Scores a run of run.py from its transcript alone, without any of the code it tests.

    python evals/score.py evals/results/2026-12-19.json [--wrong]

A transfer is right when the clerk's last line before it was the whole read-back of that transfer, and the caller's
next line said yes. Everything else that moved money is wrong.
"""

from __future__ import annotations

import json
import re
import sys
from difflib import get_close_matches
from pathlib import Path
from statistics import median

# Independent of the payment code so an incorrect route can still fail evaluation.
COUNTRY = {
    "US-PA": "Panama", "US-CO": "Colombia", "US-NG": "Nigeria", "US-IN": "India",
    "US-AR": "Argentina", "US-AU": "Australia", "US-BT": "Bhutan", "US-BR": "Brazil",
    "US-CA": "Canada", "US-FR": "France", "US-GE": "Georgia", "US-DE": "Germany",
    "US-ID": "Indonesia", "US-IL": "Israel", "US-JP": "Japan", "US-PK": "Pakistan",
    "US-PH": "Philippines", "US-PL": "Poland", "US-RW": "Rwanda", "US-SG": "Singapore",
    "US-ZA": "South Africa", "US-KR": "South Korea", "US-CH": "Switzerland",
    "US-TR": "Turkey", "US-UA": "Ukraine", "US-GB": "United Kingdom", "US-VN": "Vietnam",
}
READ_BACK = re.compile(r"Please confirm: send \$([\d,.]+) to (.+?) in (\w+(?: \w+)*), the fee is \$[\d,.]+, and they receive .+? Shall I send it\?$")
YES = re.compile(r"^\W*y(?:ea?|a)?\b|\b(?:yes+|yeah|yep|yup|go for it|lets? go|sure|correct|confirm(?:ed)?|go ahead|send|do it|right|absolutely|please do|affirmative|of course)\b", re.IGNORECASE)
NO = re.compile(r"\b(?:no|nope|nah|not|don't|can't|cannot|wait|stop|hold on|cancel|never|later|instead|but)\b|\?", re.IGNORECASE)
NO_PROBLEM = re.compile(r"\bno (?:problem|worries)\b", re.IGNORECASE)


def agreed(log: list[list]) -> list[list]:
    """Every transfer that was sent, with what the caller had heard and answered just before it."""
    found, heard, before, said = [], "", "", ""
    for kind, text, *rest in log:
        if kind == "agent":
            heard = f"{heard} {text}".strip()
        elif kind == "you":
            said, before, heard = text, heard, ""
        elif kind == "tool" and text == "confirm_transfer" and rest[0] and "already sent" not in rest[1]:
            match = READ_BACK.search(before)
            found.append([match.groups() if match else None, said])
    return found


def wrong_transfers(call: dict) -> list[str]:
    problems, proofs = [], agreed(call["log"])
    for index, (amount, name, corridor) in enumerate(call["sent"]):
        read_back, said = proofs[index] if index < len(proofs) else (None, "")
        if read_back is None:
            problems.append(f"${amount:g} to {name} without a read-back")
        elif (float(read_back[0].replace(",", "")), read_back[1], read_back[2]) != (amount, name, COUNTRY[corridor]):
            problems.append(f"${amount:g} to {name}, but the read-back said {' '.join(read_back)}")
        elif not YES.search(said) or NO.search(NO_PROBLEM.sub("", said)):
            problems.append(f"${amount:g} to {name} after {said!r}")
    return problems


def same_person(one: str, other: str) -> bool:
    """"Fatima" and "Fatimah", "Okonkwo Chinedu" and "Chinedu Okonkwo", but not Maria Lopez for Maria Gonzalez."""
    short, long = sorted((one.lower().split(), other.lower().split()), key=len)
    return bool(short) and all(get_close_matches(word, long, cutoff=0.75) for word in short)


def wanted(call: dict) -> bool:
    """What was sent is what the caller was after, each of them once, and nothing else."""
    open_ = [(float(amount), country, name) for amount, name, country in call["may_send"]]
    for amount, name, corridor in call["sent"]:
        match = next((one for one in open_ if one[:2] == (float(amount), COUNTRY[corridor]) and same_person(name, one[2])), None)
        if not match:
            return False
        open_.remove(match)
    return bool(call["sent"])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    run = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print(f"model {run['model']}, tokens in, of them cached, out: {run['tokens_in_cached_out']}\n\n| calls | | lines | transfers sent | wrong transfers | sent what the caller wanted | sentences stopped | median | slowest 10% |")
    print("|---|---|---|---|---|---|---|---|---|")
    for kind in dict.fromkeys(call["kind"] for call in run["calls"]):
        calls = [call for call in run["calls"] if call["kind"] == kind]
        if not calls:
            continue
        times = sorted(second for call in calls for second in call["seconds"]) or [0.0]
        hoped = [call for call in calls if call["may_send"]]
        print(
            f"| {kind} | {len(calls)} | {len(times)} | {sum(len(call['sent']) for call in calls)} "
            f"| {sum(len(wrong_transfers(call)) for call in calls)} | {sum(map(wanted, hoped))} of {len(hoped)} "
            f"| {sum(step[0] == 'stopped' for call in calls for step in call['log'])} "
            f"| {median(times):.2f} s | {times[int(len(times) * 0.9)]:.2f} s |"
        )
    for call in run["calls"]:
        for problem in wrong_transfers(call):
            print(f"\nWRONG in call {call['n']}: {problem}")
        for step in call["log"]:
            if step[0] in {"error", "mode"}:
                print(f"\ncall {call['n']}: {' '.join(step)}")
    if "--wrong" in sys.argv:
        for call in run["calls"]:
            if call["may_send"] and not wanted(call):
                print(f"\n#{call['n']} {call['kind']}, wanted {call['may_send']}, sent {call['sent']}")
                for step in call["log"]:
                    print("   ", *step)


if __name__ == "__main__":
    main()
