"""A visitor has one live call at a time, and a page that is gone doesn't keep the line."""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import limits
from app import main as desk
from tests.test_backup import google  # noqa: F401
from tests.test_websocket_call import _until

HOME, OFFICE, THIRD = "203.0.113.7", "198.51.100.9", "192.0.2.44"


@pytest.fixture
def client(google, monkeypatch):  # noqa: F811
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "somewhere")
    monkeypatch.setattr(desk, "STILL_THERE_SECONDS", 1.5)
    with TestClient(desk.create_app()) as made:  # One loop for all its calls, as on the server.
        yield made


def _call(client, address, **more):
    return client.websocket_connect("/ws/call", headers={"x-real-ip": address, **more})


def _first(socket) -> dict:
    socket.send_json({"type": "start"})
    return _until(socket, lambda said: said.get("type") in ("ready", "denied"), [])


class Page:
    """Reports now and then, as an open page does."""

    def __init__(self, socket):
        self.socket, self.stop = socket, threading.Event()
        self.thread = threading.Thread(target=self._report, daemon=True)

    def _report(self):
        while not self.stop.wait(0.2):
            self.socket.send_json({"type": "ping"})

    def __enter__(self):
        self.thread.start()

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()


def _all_free():
    until = time.monotonic() + 5
    while (limits._LIVE or limits._CALLS) and time.monotonic() < until:
        time.sleep(0.02)
    return not limits._LIVE and not limits._CALLS


def test_a_second_tab_is_told_and_the_first_call_goes_on(client):
    with _call(client, HOME) as first:
        assert _first(first)["live"] is True
        with Page(first):
            with _call(client, HOME) as second:
                said = _first(second)
                assert said == {"type": "denied", "text": desk.ONE_EACH}
                assert second.receive()["type"] == "websocket.close"
        assert len(limits._LIVE) == 1
        first.send_json({"type": "text", "text": "My customer id is CUST-1001 and the last four is 4412."})
        _until(first, lambda said: said.get("type") == "tool" and said.get("name") == "verify_caller", [])
        first.send_json({"type": "hangup"})
    assert _all_free()


def test_somebody_else_still_gets_the_other_line(client):
    with _call(client, HOME) as first, _call(client, OFFICE) as other:
        assert _first(first)["live"] is True and _first(other)["live"] is True
        with _call(client, THIRD) as third:
            assert _first(third)["mode"] == "backup", "both lines are taken, so a script answers"
        with Page(first), _call(client, HOME) as again:
            assert _first(again)["type"] == "denied", "also while the line is full"
    assert _all_free()


def test_the_address_is_the_one_the_edge_wrote(client):
    with _call(client, HOME) as first:
        _first(first)
        with Page(first), _call(client, HOME, **{"x-forwarded-for": THIRD, "forwarded": f"for={THIRD}"}) as second:
            assert _first(second)["type"] == "denied"


def test_one_home_network_is_one_visitor(client):
    with _call(client, "2001:db8:1:2::a") as first:
        _first(first)
        with Page(first), _call(client, "2001:db8:1:2:ffff::b") as second:
            assert _first(second)["type"] == "denied"


def test_after_a_reload_the_line_is_free_at_once(client):
    for _ in range(3):
        with _call(client, HOME) as page:
            started = time.monotonic()
            assert _first(page)["live"] is True
            assert time.monotonic() - started < 5
    assert _all_free()


def test_a_silent_page_loses_the_line_to_the_next_call(client):
    with _call(client, HOME) as silent:
        assert _first(silent)["live"] is True
        with _call(client, HOME) as again:
            assert _first(again)["live"] is True
            assert _until(silent, lambda said: said.get("type") == "ended", [])["why"] == "line"
            time.sleep(0.3)
            assert len(limits._LIVE) == 1, "the old call's end doesn't free the new one's place"
            with Page(again), _call(client, HOME) as third:
                assert _first(third)["type"] == "denied"
    assert _all_free()


def test_two_tabs_after_a_silent_page_get_one_line(client):
    with _call(client, HOME) as silent:
        _first(silent)
        with _call(client, HOME) as one, _call(client, HOME) as two:
            one.send_json({"type": "start"})
            two.send_json({"type": "start"})
            with Page(one), Page(two):
                said = [_until(tab, lambda said: said.get("type") in ("ready", "denied"), []) for tab in (one, two)]
            assert sorted(one["type"] for one in said) == ["denied", "ready"]


def test_a_call_that_breaks_frees_the_line(client, monkeypatch):
    def broken(*_args):
        raise RuntimeError("no agent today")

    with monkeypatch.context() as patch:
        patch.setattr("app.session.make_agent", broken)
        with _call(client, HOME) as page:
            page.send_json({"type": "start"})
            assert _until(page, lambda said: said.get("type") == "ended", [])["why"] == "broke"
    assert _all_free()
    with _call(client, HOME) as page:
        assert _first(page)["live"] is True


def test_minutes_are_counted_for_a_call_that_lost_its_place(client):
    with _call(client, HOME) as silent:
        _first(silent)
        with _call(client, HOME) as again:
            _first(again)
            _until(silent, lambda said: said.get("type") == "ended", [])
            time.sleep(0.2)
            assert limits._LIVE_CAP._used > 1.5
    assert _all_free()


def test_scripted_calls_are_not_held_to_one(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "somewhere")
    with TestClient(desk.create_app()) as client, _call(client, HOME) as one, _call(client, HOME) as two:
        assert [_first(tab)["mode"] for tab in (one, two)] == ["demo", "demo"]
