"""His first answer, before he knows who is calling. It took seven seconds, and then the script gave it in the model's place."""

import threading
import time

import pytest

from app import hermes_runtime, hearing
from app.config import REASONING_EFFORT, TEXT_MODEL
from app.fake_gemini import demo_handler, start_fake
from app.guard import Guard
from app.session import _rule
from app.stranger import fits_a_stranger
from tests.test_backup import Caller, google  # noqa: F401  (google is a fixture)
from tests.test_failures import misbehaving

LEVELS = {"gemini-3.8-flash": ("low", "medium", "high")}
SELL, SISTER = "I'd like to sell 3 bitcoin.", "I want to send 200 dollars to my sister in Panama."


def may_say(heard: str, line: str) -> bool:
    guard, heard = Guard(), hearing.clean(heard)
    guard.knows_caller(False)
    guard.hear(heard)
    guard.new_turn()
    return not guard.say(line)[1] and not guard.end()[1] and fits_a_stranger(line, [heard])


@pytest.mark.parametrize("heard, line", [
    (SELL, "Got it, you'd like to sell three bitcoin."),
    (SELL, "Got it, you want to sell 3 bitcoin."),
    (SELL, "You'd like to sell three bitcoin. May I please have your customer ID and the last four digits of your phone number?"),
    (SELL, "Before we go further, may I have your customer ID and the last four digits of your phone number, please?"),
    (SELL, "To verify your account, please tell me your customer ID and the last four digits of your phone."),
    (SELL, "May I have your customer ID and the last four digits of your phone so I can look up your account?"),
    (SELL, "Before I can quote that, I need to know who you are."),
    (SELL, "Let me first check who I'm speaking with."),
    (SELL, "You'll see both numbers on your screen."),
    # What Gemini said on December 23, on a live call. Each gave way to the script.
    (SELL, "Got it, selling 3 bitcoin. To get started, please give me your customer ID and the last four digits of your phone, which you can find right on your screen."),
    (SISTER, "Got it, two hundred dollars to Panama. Could you please share your customer ID and the last four digits of your phone number from your screen?"),
    (SELL, "To proceed, please provide your customer ID and the last four digits of your phone number."),
    (SELL, "May I have your customer ID and the last four digits of your phone number, both shown on your screen?"),
    (SELL, "They're right there on your screen."),
    (SISTER, "Got it, you want to send 200 dollars to your sister in Panama."),
    (SISTER, "Got it, two hundred dollars to your sister in Panama."),
    (SISTER, "What is your sister's name?"),
])
def test_an_ordinary_first_answer_is_his_to_give(heard, line):
    """The prompt asks him to say back what he heard and to ask who they are. Most ways of doing so weren't on the list."""
    assert may_say(heard, line)


@pytest.mark.parametrize("heard, line", [
    (SELL, "Got it, you have three bitcoin."),
    (SELL, "You'd like to sell your three bitcoin."),
    (SELL, "You'd like to sell 3 of your 5 bitcoin."),
    (SELL, "Got it, you want to sell your last three bitcoin."),
    (SELL, "You want to sell 5 bitcoin."),
    (SELL, "You can sell three bitcoin."),
    (SELL, "You want to sell now, before it drops."),
    (SELL, "You want to sell 3 bitcoin soon."),
    (SELL, "To verify your account, which is on hold, I need your customer ID."),
    (SELL, "To check your account, your customer ID is wrong."),
    (SELL, "To verify your account I need your ID, because it's frozen."),
    (SELL, "I need your customer ID so I can check your account, which is over the limit."),
    (SELL, "What's your wife's name?"),
    (SISTER, "You'd like to send 200 dollars to your saved sister in Panama."),
    (SISTER, "You'd like to send 200 dollars to your sister Maria."),
    (SISTER, "You'd like to send 200 dollars to your sister in Panama again."),
    (SISTER, "Is your sister saved?"),
    (SISTER, "What's your sister's account number?"),
    (SISTER, "Before I can quote that, your limit is 5,000."),
    (SISTER, "You can find your balance on your screen."),
    # The words that ask for the two numbers, with something else after them.
    (SELL, "Please share, you do have that much."),
    (SELL, "Could you share that you can do up to that?"),
    (SELL, "Please provide your customer ID, I know the name."),
    (SELL, "Please share your customer ID and your balance."),
    (SELL, "You do have that much, which you can find right on your screen."),
    (SELL, "Could you share your limit from your screen?"),
    ("Do I have enough?", "Right on your screen."),
    ("Should I sell 3 bitcoin?", "You want to sell 3 bitcoin."),
    ("Can I send my sister 200 dollars?", "You'd like to send your sister 200 dollars."),
])
def test_and_nothing_of_an_account_with_it(heard, line):
    assert not may_say(heard, line)


async def test_the_model_gives_the_first_answer_itself(google):  # noqa: F811
    """With a level it takes, in the first request. Without one, Hermes leaves the answer and the thinking 400 tokens together."""
    line, asked = "Got it, you'd like to sell three bitcoin. May I please have your customer ID and the last four digits of your phone number?", []
    act = misbehaving({"sell 3 bitcoin": {"content": line}})

    def answer(body):
        if body.get("model") == TEXT_MODEL:
            asked.append((body.get("reasoning_effort"), body.get("max_tokens")))
        return act(body)

    start_fake().reset(answer)
    caller = Caller()
    await caller.turn()
    try:
        await caller.says(SELL)
        assert caller.seen("agent")[-1]["text"].endswith(line.split(". ")[1])
        assert caller.session.history[-1]["content"] == line
        assert len(asked) == 1 and asked[0][0] == REASONING_EFFORT and asked[0][1] > 4000, asked
    finally:
        start_fake().reset(demo_handler)
        await caller.hang_up()


async def test_the_log_has_the_rule_and_the_length_but_not_the_words(google, caplog):  # noqa: F811
    start_fake().reset(misbehaving({"6000": {"content": "You're good for that amount. Shall I go ahead?"}}))
    caller = Caller()
    await caller.turn()
    try:
        with caplog.at_level("INFO", logger="corridor"):
            await caller.says("I want to send 6000 dollars to Panama")
        ours = " ".join(record.getMessage() for record in caplog.records if record.name.startswith("corridor"))
        assert "answer of 9 words: it said more than somebody without an ID may hear" in ours
        assert "good for" not in ours and "go ahead" not in ours and "6000" not in ours
    finally:
        start_fake().reset(demo_handler)
        await caller.hang_up()


def test_nor_the_figure_he_said():
    assert _rule("said 7531, which does not match the fee on this call") == "said a figure, which does not match the fee on this call"
    assert _rule("spoke of an account before he knew whose it is") == "spoke of an account before he knew whose it is"


def test_the_level_is_one_the_model_takes():
    """Google's list, read on 2026-12-23: https://ai.google.dev/gemini-api/docs/thinking"""
    assert REASONING_EFFORT in LEVELS[TEXT_MODEL]


def test_hermes_is_warm_before_the_first_call(monkeypatch):
    """With our own script, so it costs nothing. If it fails, he still takes calls."""
    made = []

    class Agent:
        def run_conversation(self, text):
            made.append(text)
            raise RuntimeError("no room")

    monkeypatch.setattr(hermes_runtime, "make_agent", lambda name, *args, live=False: made.append(live) or Agent())
    hermes_runtime.warm_up()
    assert made == [False, "hello"]


def test_a_warm_up_that_hangs_doesnt_keep_the_server_from_starting(monkeypatch):
    hangs = threading.Event()
    monkeypatch.setattr(hermes_runtime, "make_agent", lambda name: hangs.wait(20))
    began = time.monotonic()
    hermes_runtime.warm_up(most=0.2)
    assert time.monotonic() - began < 5
    hangs.set()
