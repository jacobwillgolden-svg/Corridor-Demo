"""Scripted calls: he listens for a while each day, on Gemini's speech to text and nothing else."""

import json

import pytest
from fastapi.testclient import TestClient

from app import limits
from app.daily import DailyCap, Store, opens_at
from tests.test_backup import BROKE, Caller, google  # noqa: F401
from tests.test_noise import hears  # noqa: F401

DAY = 1_766_188_800  # A midnight UTC.
TALK = ({"type": "audio", "pcm": b"\x00\x10" * 16_000}, {"type": "speech_end"})  # One second.


@pytest.fixture
def some(monkeypatch):
    def allow(total, each):
        monkeypatch.setattr(limits._TALK_CAP, "total", total)
        monkeypatch.setattr(limits._TALK_CAP, "each", each)

    return allow


async def test_he_hears_a_scripted_call(google, hears):  # noqa: F811
    caller = Caller(live=False)
    await caller.turn()
    ready = caller.seen("ready")[0]
    assert ready["mic"] is True and ready["closed"] == "" and ready["mode"] == "demo" and ready["live"] is False
    hears["text"] = "My customer id is CUST-1001 and the last four is 4412."
    await caller.turn(*TALK)
    assert caller.seen("you")[-1]["text"]
    assert "Thank you" in " ".join(e["text"] for e in caller.seen("agent"))
    assert google.hits == 0, "scripted replies stay local"
    assert limits._TALK_CAP._used == pytest.approx(1.0)
    await caller.says("Send 250 dollars to Maria Gonzalez in Panama.")
    assert limits._TALK_CAP._used == pytest.approx(1.0), "typing is free"
    await caller.hang_up()


@pytest.mark.parametrize(("total", "each", "why"), [(2, 100, "site"), (100, 2, "visitor")])
async def test_the_day_runs_out_in_the_middle(google, hears, some, total, each, why):  # noqa: F811
    some(total, each)
    caller = Caller(live=False)
    await caller.turn()
    hears["text"] = "What can you do?"
    await caller.turn(*TALK)
    assert not caller.seen("mic")
    await caller.turn(*TALK)
    assert [(e["closed"], e["opens"]) for e in caller.seen("mic")] == [(why, opens_at())]
    heard = len(caller.seen("you"))
    for message in TALK:
        await caller.transport.inbox.put(message)
    await caller.says("My customer id is CUST-1001 and the last four is 4412.")
    assert len(caller.seen("you")) == heard + 1, "typed lines still count, and nothing more is listened to"
    assert limits._TALK_CAP._used == pytest.approx(2.0)
    await caller.hang_up()
    later = Caller(live=False)
    await later.turn()
    assert later.seen("ready")[0]["mic"] is False and later.seen("ready")[0]["closed"] == why
    await later.hang_up()


async def test_a_live_call_spends_none_of_it(google, hears):  # noqa: F811
    caller = Caller()
    await caller.turn()
    hears["text"] = "What can you do?"
    await caller.turn(*TALK)
    assert limits._TALK_CAP._used == 0 and caller.seen("ready")[0]["mic"] is True
    await caller.hang_up()


async def test_gemini_goes_out_while_a_free_caller_talks(google):  # noqa: F811
    caller = Caller(live=False)
    await caller.turn()
    google.fail = BROKE
    await caller.turn(*TALK)
    assert "Type it" in caller.seen("agent")[-1]["text"]
    assert [e["closed"] for e in caller.seen("mic")] == ["off"] and not caller.seen("mode")
    google.fail = None
    await caller.says("My customer id is CUST-1001 and the last four is 4412.")
    assert caller.session.policy.verified
    await caller.hang_up()


def test_the_page_can_ask_first(google, some, monkeypatch):  # noqa: F811
    """The start page said "closed for today" once others had used up the free talking, while the next call was live."""
    from app.main import app

    page = TestClient(app)
    assert page.get("/api/hours").json() == {"mic": True, "why": "", "opens": opens_at()}
    some(0, 100)
    assert page.get("/api/hours").json()["why"] == "", "a live call has minutes of its own"
    monkeypatch.setattr(limits._LIVE_CAP, "total", 0)
    assert page.get("/api/hours").json()["why"] == "site"


def test_without_a_key_there_is_no_microphone():
    assert limits.talk_refused("1.1.1.1") == "off"


def test_a_deploy_keeps_todays_counts(tmp_path):
    file, now = tmp_path / "data" / "daily_caps.json", [DAY + 100.0]

    def after_a_deploy(name="talk"):
        return DailyCap(name, 10, 4, Store(file), clock=lambda: now[0])

    cap = after_a_deploy()
    cap.use(3.5, "203.0.113.9")
    assert cap.refusal("203.0.113.9") == ""
    cap.use(1, "203.0.113.9")
    assert after_a_deploy().refusal("203.0.113.9") == "visitor" and after_a_deploy().refusal("203.0.113.10") == ""
    after_a_deploy().use(6, "203.0.113.10")
    assert after_a_deploy().refusal("203.0.113.11") == "site"
    assert after_a_deploy("live").refusal() == "", "each limit counts for itself"
    assert "203.0.113" not in file.read_text(encoding="utf-8")
    now[0] += 86_400
    assert after_a_deploy().refusal("203.0.113.9") == ""


@pytest.mark.parametrize("broken", ["{not json", "[]", json.dumps({"salt": 3, "caps": {"talk": {"day": "x", "each": 4}}})])
def test_a_broken_file_starts_fresh(tmp_path, broken):
    file = tmp_path / "daily_caps.json"
    file.write_text(broken, encoding="utf-8")
    cap = DailyCap("talk", 10, 4, Store(file))
    cap.use(5, "a")
    assert DailyCap("talk", 10, 4, Store(file)).refusal("a") == "visitor"


def test_a_disk_that_cant_be_written_still_counts(tmp_path):
    (tmp_path / "file").write_text("x", encoding="utf-8")
    cap = DailyCap("talk", 10, 4, Store(tmp_path / "file" / "caps.json"))
    cap.use(5, "a")
    assert cap.refusal("a") == "visitor"


def test_midnight_is_the_next_one():
    assert opens_at(DAY) == opens_at(DAY + 86_399) == "2025-12-21T00:00:00Z"
