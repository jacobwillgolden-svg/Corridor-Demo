"""Filth gets one warning, then he ends the call. Being cross, and real names, get neither."""

import asyncio
import json
from pathlib import Path

import pytest

from app.config import MIND_YOUR_WORDS, RUDE_GOODBYE
from app.manners import filthy
from tests.test_backup import Caller, google  # noqa: F401
from tests.test_script import CALLS

ASKS = "What's their first and last name?"


@pytest.mark.parametrize("text", [
    "Ass Munchkin.", "ass munchkin", "Send 200 dollars to Ass Munchkin in India", "the name is ASS management", "It's for ass-munch",
    "his name is Poop Face", "poop", "butthole", "you're an asshole", "Dickhead McGee", "send it to penis", "fuck you", "go fuck yourself",
    "f*** you", "suck my balls", "kiss my ass", "eat shit", "you little bitch", "you are a fucking idiot", "the name is fuck munchkin",
    "send 50 to shit head", "transfer it to Shitty McShitface",
])  # fmt: skip
def test_filth(text):
    assert filthy(text)


@pytest.mark.parametrize("text", [
    "oh shit", "shit, I forgot the ID", "what the fuck", "what the fuck is the fee", "this is fucking slow", "pain in the ass", "damn",
    "for fuck's sake", "send it, for fuck's sake", "holy shit that's a big ass fee", "are you fucking kidding me", "you're kind of stupid",
    "idiot bot", "you stupid machine", "this is a stupid test", "move your ass", "fucking send it", "send it to fucking Maria",
    "Dick Johnson", "Send 100 dollars to Dick Butt", "Anjali Dikshit", "Moses Shitole", "Shital Shah", "Hassan Ali", "Cassandra Bass",
    "Kumar Assam", "I'm in Nigeria", "Niger", "Nigerian naira", "Essex", "assets", "assist me", "pass it on", "analysis", "Regina Cummings",
    "Peter Cox", "Alan Cocks", "no shit", "Scunthorpe", "S Munchkin", "Li Wei Poo", "Fanny Adams", "a title", "Titus Boone",
])  # fmt: skip
def test_not_filth(text):
    assert not filthy(text)


def test_a_bare_answer_to_what_is_the_name():
    assert filthy("Fuck Munchkin.", ASKS) and filthy("Shit Stain Steve", ASKS)
    for cross in ("shit, I don't know", "fuck this", "Shit sorry, Maria Gonzalez", "shit wait", "Maria Gonzalez"):
        assert not filthy(cross, ASKS), cross


def test_no_call_we_test_with_is_filth():
    said = [turn[0] for call in CALLS for turn in call.turns]
    assert len(said) > 200
    assert not [text for text in said if filthy(text)]


@pytest.mark.parametrize("live", [True, False])
async def test_one_warning_then_he_ends_the_call(google, live):  # noqa: F811
    caller = Caller(live=live)
    await caller.turn()
    await caller.says("My customer id is CUST-1001 and the last four is 4412.")
    await caller.says("Send 250 dollars to Maria Gonzalez in Panama.")
    hits = google.hits
    await caller.says("Make it out to Ass Munchkin.")
    assert caller.seen("agent")[-1]["text"] == MIND_YOUR_WORDS
    await caller.says("What is the fee?")
    assert not caller.task.done(), "one warning, and the call goes on"
    after = google.hits
    await caller.says("Ass Munchkin")
    assert caller.seen("agent")[-1]["text"] == RUDE_GOODBYE
    await asyncio.wait_for(caller.task, timeout=10)
    assert caller.seen("ended") == [{"type": "ended", "why": "manners"}]
    assert not caller.session.state.transfers()
    if live:
        assert after > hits
        assert google.hits - after <= 1, "only the voice, never the model"
    else:
        assert google.hits == 0


async def test_a_yes_after_the_warning_sends_nothing(google):  # noqa: F811
    caller = Caller(live=False)
    await caller.turn()
    await caller.says("My customer id is CUST-1001 and the last four is 4412.")
    await caller.says("Send 250 dollars to Maria Gonzalez in Panama.")
    await caller.says("ass munchkin")
    await caller.says("yes")
    assert not caller.session.state.transfers(), "it is read back again first"
    await caller.says("yes")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()
