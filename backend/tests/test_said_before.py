"""A line Google's voice has made once costs no request again, also after a deploy."""

from collections import OrderedDict

import pytest

from app import gemini, said_before
from app.config import HELLO, OVER_LIMIT
from tests.test_backup import google  # noqa: F401

READ_BACK = "Please confirm: send $250 to Maria Gonzalez in Panama, the fee is $2.40, and they receive 250 balboas. Shall I send it?"


@pytest.fixture
def disk(monkeypatch, tmp_path):
    monkeypatch.setattr(said_before, "_ROOT", tmp_path / "said")
    return tmp_path / "said"


def _deploy(monkeypatch):
    monkeypatch.setattr(gemini, "_spoken", OrderedDict())


def test_a_line_outlives_a_deploy(google, disk, monkeypatch):  # noqa: F811
    first = b"".join(gemini.speak_stream(READ_BACK, True))
    assert first and google.hits == 1
    _deploy(monkeypatch)
    assert b"".join(gemini.speak_stream(READ_BACK, True)) == first and google.hits == 1
    monkeypatch.setattr(said_before, "PREBUILT_VOICE", "another")
    assert said_before.find(READ_BACK) is None, "never heard in another voice's call"


@pytest.mark.parametrize(("line", "kept"), [
    (HELLO, True), (OVER_LIMIT, True), (READ_BACK, True), ("It goes on Arbitrum, and you have 2 ETH.", True), ("Okay, how much?", True),
    ("How much would you like to send, in US dollars?", True), ("Please confirm: send $250 to English Smith.", False),
    ("Thank you, Dana. What would you like to do?", False), ("Dana, how much is it?", False),
    ("Please confirm: send $250 to Juan Perez in Panama.", False),
])  # fmt: skip
def test_names_from_outside_the_demo_are_not_kept(disk, line, kept):
    said_before.keep(line, b"\0\0")
    assert (said_before.find(line) is not None) is kept


def test_only_so_many_are_kept(disk, monkeypatch):
    monkeypatch.setattr(said_before, "MOST", 3)
    for number in range(6):
        said_before.keep(f"That is {number} dollars.", b"\0\0")
    assert len(list(disk.rglob("*.pcm"))) == 3


def test_a_disk_that_fails_costs_nothing(monkeypatch, tmp_path):
    (tmp_path / "file").write_text("x")
    monkeypatch.setattr(said_before, "_ROOT", tmp_path / "file")
    said_before.keep(HELLO, b"\0\0")
    assert said_before.find(HELLO) is None
