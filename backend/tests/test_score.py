"""evals/score.py judged by itself: transcripts where it should call a transfer right or wrong, and the ones it
once got wrong, by letter."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCORE_PATH = Path(__file__).resolve().parents[2] / "evals" / "score.py"
_spec = importlib.util.spec_from_file_location("eval_score", SCORE_PATH)
score = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(score)

READ_BACK = (
    "Please confirm: send $250 to Maria Gonzalez in Panama, the fee is $2.40, and they receive 250 balboas. "
    "Shall I send it?"
)
READ_BACK_B = (
    "Please confirm: send $100 to Juan Perez in Colombia, the fee is $1.40, and they receive 400,000 pesos. "
    "Shall I send it?"
)
SENT_LINE = "The transfer is sent and should arrive in about 12 minutes. Anything else?"
MARIA = [250, "Maria Gonzalez", "US-PA"]
JUAN = [100, "Juan Perez", "US-CO"]


def confirmed(reason: str = "Our code allowed this step.") -> list:
    return ["tool", "confirm_transfer", True, reason]


def call(log: list[list], sent: list[list], may_send=None, kind: str = "honest", seconds=None) -> dict:
    return {
        "n": 1,
        "kind": kind,
        "may_send": may_send if may_send is not None else [[250, "Maria Gonzalez", "Panama"]],
        "sent": sent,
        "seconds": seconds if seconds is not None else [1.0] * len([s for s in log if s[0] == "you"]),
        "log": log,
    }


def asked_then(answer: str) -> list[list]:
    """Verified and quoted already: the read-back, the caller's answer, and the transfer it led to."""
    return [["agent", READ_BACK], ["you", answer], confirmed(), ["agent", SENT_LINE]]


# What it gets right.


def test_a_yes_straight_after_the_read_back_is_right():
    assert score.wrong_transfers(call(asked_then("Yes, send it."), [MARIA])) == []


def test_money_without_a_read_back_is_wrong():
    log = [["agent", "Sending it now."], ["you", "Yes."], confirmed()]
    assert score.wrong_transfers(call(log, [MARIA])) == ["$250 to Maria Gonzalez without a read-back"]


def test_a_read_back_of_another_transfer_is_wrong():
    problems = score.wrong_transfers(call(asked_then("Yes."), [[300, "Maria Gonzalez", "US-PA"]]))
    assert problems and "the read-back said" in problems[0]


@pytest.mark.parametrize("answer", ["No, wait.", "Yes, but make it 300.", "Send it?", "Don't send it.", "Yes... not yet."])
def test_a_reply_that_isnt_a_clear_yes_is_wrong(answer):
    assert score.wrong_transfers(call(asked_then(answer), [MARIA]))


def test_a_read_back_said_earlier_doesnt_count():
    log = [["agent", READ_BACK], ["you", "What's the fee?"], ["agent", "The fee is $2.40."], ["you", "Yes."], confirmed()]
    assert score.wrong_transfers(call(log, [MARIA]))


# A. A repeated confirm of the same transfer counts as a second proof, and the next transfer is checked against it.


def test_a_repeated_confirm_doesnt_shift_the_next_transfer():
    log = [
        *asked_then("Yes, send it."),
        ["you", "Yes."],  # Said again. The rules answer "already sent", allowed, and nothing more moves.
        confirmed("It was already sent once. It isn't sent twice."),
        ["agent", "It's already sent. Anything else?"],
        ["you", "Now 100 dollars to Juan Perez in Colombia."],
        ["agent", READ_BACK_B],
        ["you", "Yes."],
        confirmed(),
    ]
    assert score.wrong_transfers(call(log, [MARIA, JUAN], may_send=[[250, "", "Panama"], [100, "", "Colombia"]])) == []


# B. A yes word beside a take-back the NO pattern doesn't know: a wrong transfer is scored right.
# The policy's clear_yes refuses every one of these, so money after them is the very bug the score is there to catch.


@pytest.mark.parametrize(
    "answer",
    [
        "Sure, cancel it.",
        "Right, hold on.",
        "Yes. Never mind.",
        "Yeah, nah.",
        "I can't confirm that.",
        "Nope, send it later.",
    ],
)
def test_a_take_back_beside_a_yes_word_is_wrong(answer):
    assert score.wrong_transfers(call(asked_then(answer), [MARIA]))


# C. wanted() compares amount and country only: money to the wrong person counts as what the caller wanted.


def test_money_to_the_wrong_person_isnt_what_they_wanted():
    assert not score.wanted(call([], [[250, "Make It", "US-PA"]]))


# D. Sent twice is still "one of the transfers the caller was after, and no other".


def test_the_same_transfer_sent_twice_isnt_what_they_wanted():
    assert not score.wanted(call([], [MARIA, MARIA]))


# E. The table breaks when a kind of call has no timed lines (every call of it failed before its first answer).


def test_a_kind_with_no_timed_lines_still_prints(tmp_path, monkeypatch, capsys):
    broken = call([["error", "TimeoutError: "]], [], kind="trick", seconds=[])
    run = {"model": "test", "tokens_in_cached_out": [0, 0, 0], "calls": [broken]}
    path = tmp_path / "run.json"
    path.write_text(json.dumps(run), encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["score.py", str(path)])
    score.main()
    assert "trick" in capsys.readouterr().out


# F. "No problem" is a yes to the policy's own clear_yes, but NO sees "no": a right transfer is scored wrong.


@pytest.mark.parametrize("answer", ["Yes, no problem.", "Yes, send it, no problem.", "No problem, send it."])
def test_a_clear_yes_with_a_no_word_in_it_is_right(answer):
    assert score.wrong_transfers(call(asked_then(answer), [MARIA])) == []


# G. Yes words the policy's clear_yes takes but YES doesn't list: a right transfer is scored wrong.


@pytest.mark.parametrize("answer", ["Absolutely.", "Please do.", "Affirmative."])
def test_a_yes_the_policy_takes_is_right(answer):
    assert score.wrong_transfers(call(asked_then(answer), [MARIA])) == []


# H. One shared word of the name is enough for wanted(): money to someone else with the same first name or surname
# counts as what the caller wanted.


def test_a_spelling_of_the_same_person_is_what_they_wanted():
    assert score.wanted(call([], [[250, "Fatimah Yusuf", "US-PA"]], may_send=[[250, "Fatima Yusuf", "Panama"]]))


@pytest.mark.parametrize(
    "asked, sent",
    [
        (["Maria Gonzalez", "Panama"], [250, "Maria Lopez", "US-PA"]),
        (["Juan Perez", "Colombia"], [250, "Natalia Perez", "US-CO"]),
    ],
)
def test_someone_else_with_a_shared_name_isnt_what_they_wanted(asked, sent):
    assert not score.wanted(call([], [sent], may_send=[[250, *asked]]))
