"""A call goes on when its connection breaks: everything arrives once and in its order, and nobody else can pick it up."""

import asyncio
import base64
import contextlib
import gc
import json
import math
import secrets
import time
from array import array
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import calls, limits
from app import session as sessions
from app import main as desk
from app.small_sound import LONGEST, squeeze, unfold
from app.transport import browser
from tests.test_backup import google  # noqa: F401
from tests.test_websocket_call import _until

LOST = 1005  # What the server is told of a connection that is just gone.
HOME, TRAIN = "203.0.113.7", "198.51.100.9"
WHO = "My customer ID is CUST-1001 and the last four is 4412."
SEND = "Send 250 dollars to Maria Gonzalez in Panama."


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "somewhere")
    calls._VISITORS.clear()  # What a visitor has sent is remembered from call to call.
    with TestClient(desk.create_app()) as made:  # One loop for all its connections, as on the server.
        yield made
        for call in [*browser._CALLS.values()]:
            made.portal.call(call.hang_up)


@pytest.fixture
def live(google, client):  # noqa: F811
    return client


class Page:
    """A page's end of the line, as frontend/src/line.ts has it: it counts what it takes, and comes back for the rest."""

    def __init__(self, client: TestClient, key: str | None = None, address: str = HOME):
        self.client, self.address, self.key = client, address, key or secrets.token_hex(16)
        self.got = 0
        self.seen: list[dict] = []  # Every message once, in the order it came. A sound is {"sound": bytes}.
        self.ours: list = []  # All we have sent, to send again what he hasn't had.
        self.plays = True
        self.open = contextlib.ExitStack()  # The first connection of a call has to stay, or the test client ends the call with it.
        self.socket = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.open.close()

    def _connect(self):
        self.socket = self.open.enter_context(self.client.websocket_connect("/ws/call", headers={"x-real-ip": self.address}))

    def start(self, **more) -> dict:
        self._connect()
        self.socket.send_json({"type": "start", "line": self.key, **more})
        return self.until("ready", "denied")

    def back(self, got: int | None = None, address: str | None = None, each: float = 0.0) -> dict:
        """On a new connection. Gives his answer, and sends again what he hasn't had. `each`: the seconds that the line needs for one of those."""
        self.address = address or self.address
        self._connect()
        self.socket.send_json({"type": "again", "line": self.key, "got": self.got if got is None else got, "more": True})
        answer = self._next()
        if answer["type"] == "line":
            for one in self.ours[answer["got"] :]:
                self._put(one)
                time.sleep(each)
            self.says({"type": "caught_up"})
        return answer

    def breaks(self, code: int = LOST):
        self.socket.close(code)

    def _put(self, one):
        self.socket.send_bytes(one) if isinstance(one, bytes) else self.socket.send_json(one)

    def says(self, *messages):
        for one in messages:
            self.ours.append(one)
            self._put(one)

    def types(self, text: str):
        self.says({"type": "text", "text": text})

    def confirms(self):
        self.socket.send_json({"type": "ping", "got": self.got})

    def _next(self) -> dict:
        message = self.socket.receive()
        if message["type"] == "websocket.close":
            return {"type": "closed", "code": message.get("code")}
        if message.get("bytes") is not None:
            return {"type": "sound", "sound": message["bytes"]}
        return json.loads(message["text"])

    def until(self, *kinds, name: str = "") -> dict:
        """The next message of these kinds. What is played to the end is said so, as the page does."""
        for _ in range(500):
            said = self._next()
            if said["type"] in ("pong", "line", "gone", "closed"):
                if said["type"] in kinds:
                    return said
                assert said["type"] == "pong", f"{said} while waiting for {kinds}"
                continue
            self.got += 1
            self.seen.append(said)
            if said["type"] == "turn" and self.plays:
                self.says({"type": "played", "n": said["n"]})
            if said["type"] in kinds and name in str(said.get("name", "")):
                return said
        raise AssertionError(f"no {kinds} in {self.seen[-20:]}")

    def his_turn_ends(self):
        self.until("turn")
        self.until("state")

    def steps(self) -> list[tuple[str, bool]]:
        return [(one["name"], one["result"]["allowed"]) for one in self.seen if one["type"] == "tool"]


def _read_back(page: Page):
    """A call up to the question whether he shall send it."""
    page.start()
    page.his_turn_ends()
    page.types(WHO)
    page.until("tool", name="verify_caller")
    page.his_turn_ends()
    page.types(SEND)
    page.until("tool", name="prepare_transfer")
    page.his_turn_ends()


def _wait(true, seconds: float = 5):
    until = time.monotonic() + seconds
    while not true() and time.monotonic() < until:
        time.sleep(0.01)
    return true()


def _call(page: Page) -> browser.BrowserAudioTransport:
    return browser._CALLS[page.key]


def _sessions(page: Page) -> list[sessions.CallSession]:
    return [one for one in gc.get_objects() if isinstance(one, sessions.CallSession) and one.transport is _call(page)]


def test_the_call_goes_on_where_it_was_and_nobody_is_checked_twice(client):
    with Page(client) as page:
        page.start()
        page.his_turn_ends()
        page.types(WHO)
        page.until("tool", name="verify_caller")
        page.his_turn_ends()
        page.breaks()
        assert page.back(address=TRAIN)["type"] == "line", "from another network too"
        page.types(SEND)
        page.until("tool", name="prepare_transfer")
        page.his_turn_ends()
        assert page.steps() == [("verify_caller", True), ("get_quote", True), ("prepare_transfer", True)]


@pytest.mark.parametrize("he_had_it", [True, False])
def test_a_yes_at_the_moment_the_connection_breaks_sends_it_once(client, he_had_it):
    with Page(client) as page:
        _read_back(page)
        if he_had_it:
            taken = _call(page)._taken
            page.types("Yes, send it.")
            assert _wait(lambda: _call(page)._taken > taken)
            page.breaks()
        else:
            page.breaks()
            page.ours.append({"type": "text", "text": "Yes, send it."})  # It never left the phone.
        ours = len(page.ours)
        answer = page.back()
        assert answer["got"] == ours - (0 if he_had_it else 1)
        page.until("tool", name="confirm_transfer")
        page.his_turn_ends()
        page.types("What's my balance?")
        page.his_turn_ends()
        assert page.steps().count(("confirm_transfer", True)) == 1
        assert sum(one["type"] == "you" and one["text"] == "Yes, send it." for one in page.seen) == 1


def test_what_the_page_has_missed_comes_again_once_and_in_its_order(client):
    with Page(client) as page, Page(client, address=TRAIN) as other:
        for each, broken in ((page, True), (other, False)):  # The same call twice, and one of them has a gap in it.
            each.start()
            each.his_turn_ends()
            each.types(WHO)
            if broken:
                each.until("you")
                assert _wait(lambda: len(_call(page)._unsure) > page.got + 3)
                each.breaks()  # The rest was on its way.
                assert _wait(lambda: _call(page).socket is None)
                each.back()
            each.until("tool")
            each.his_turn_ends()
        assert page.seen == other.seen


def test_it_can_break_again_and_again(client):
    with Page(client) as page:
        page.start()
        for _ in range(4):
            page.breaks()
            assert page.back()["type"] == "line"
        page.his_turn_ends()
        page.types(WHO)
        page.breaks()
        page.back()
        page.breaks()
        page.back()
        page.until("tool", name="verify_caller")
        page.his_turn_ends()
        assert page.steps() == [("verify_caller", True)]


def test_a_new_connection_takes_over_from_one_that_still_looks_open(client):
    with Page(client) as page:
        page.start()
        page.his_turn_ends()
        old = page.socket
        assert page.back()["type"] == "line", "he hasn't heard yet that the first one is dead"
        old.send_json({"type": "text", "text": "Too late."})  # On its way for a while. The page has sent it again if it matters.
        page.types(WHO)
        page.until("tool", name="verify_caller")
        assert [one["text"] for one in page.seen if one["type"] == "you"] == [WHO]


@pytest.mark.parametrize("key", ["", "0" * 32, "../../etc", None, 7, ["a"]])
def test_nobody_comes_back_with_a_key_that_isn_t_one(client, key):
    with Page(client) as page, Page(client, address=TRAIN) as stranger:
        page.start()
        page.his_turn_ends()
        page.breaks()
        stranger.key = key
        assert stranger.back(got=page.got) == {"type": "gone"}
        assert stranger._next()["type"] == "closed"
        assert page.back()["type"] == "line", "and the call is still there for its own page"


@pytest.mark.parametrize("got", [-1, 10_000, "3", None, 2.5])
def test_a_count_that_can_t_be_is_refused(client, got):
    with Page(client) as page:
        page.start()
        page.his_turn_ends()
        page.breaks()
        page.socket = page.open.enter_context(client.websocket_connect("/ws/call", headers={"x-real-ip": HOME}))
        page.socket.send_json({"type": "again", "line": page.key, "got": got})
        assert page._next() == {"type": "gone"}


def test_a_short_key_is_no_key(client):
    """A page may make up what it likes. One that could be guessed gives a call without a way back."""
    with Page(client, key="12345") as page:
        assert page.start()["type"] == "ready"
        assert "12345" not in browser._CALLS
        page.breaks()
        assert page.back() == {"type": "gone"}


def test_a_key_that_is_in_use_doesn_t_open_a_second_call_under_it(client):
    with Page(client) as page, Page(client, address=TRAIN) as copy:
        page.start()
        mine = _call(page)
        copy.key = page.key
        assert copy.start()["type"] == "ready"
        assert _call(page) is mine
        page.his_turn_ends()


@pytest.mark.parametrize(("code", "goes_on"), [(1005, True), (1006, True), (1011, True), (4000, True), (1000, False), (1001, False)])
def test_a_lost_connection_is_waited_for_and_a_goodbye_isn_t(client, code, goes_on):
    with Page(client) as page:
        page.start()
        page.his_turn_ends()
        page.breaks(code)
        if goes_on:
            assert page.back()["type"] == "line"
        else:
            assert _wait(lambda: page.key not in browser._CALLS)
            assert page.back() == {"type": "gone"}


def test_a_line_that_takes_nothing_for_too_long_is_let_go_and_the_page_comes_back(client, monkeypatch):
    """The server closes such a connection, and a browser answers with the number that it was closed with. The server took that for the page
    hanging up, and the call was over on just the lines that coming back is made for."""
    monkeypatch.setattr(browser, "SEND_SECONDS", 0.2)
    with Page(client) as page:
        page.start()
        page.his_turn_ends()

        async def stuck(_):
            await asyncio.sleep(60)

        line = _call(page).socket
        monkeypatch.setattr(line, "send_json", stuck)
        monkeypatch.setattr(line, "send_bytes", stuck)
        page.types(WHO)
        page.breaks(page.until("closed")["code"])
        assert page.back()["type"] == "line"
        page.until("tool", name="verify_caller")
        assert page.steps() == [("verify_caller", True)]


def test_a_page_without_a_key_has_no_way_back(client):
    """An older page, or another program. Its call ends with its connection, as before."""
    with client.websocket_connect("/ws/call") as socket:
        socket.send_json({"type": "start"})
        _until(socket, lambda said: said.get("type") == "ready", [])
        assert not browser._CALLS
        socket.close(LOST)
        assert _wait(lambda: not limits._CALLS)


def test_a_page_that_comes_too_late_hears_how_the_call_ended(client, monkeypatch):
    monkeypatch.setattr(sessions, "QUIET_SECONDS", 0.6)
    with Page(client) as page:
        page.start()
        page.his_turn_ends()
        page.breaks()
        assert _wait(lambda: not limits._CALLS), "he doesn't wait for ever"
        assert page.back()["type"] == "line"
        assert page.until("ended")["why"] == "line"
        assert page.until("closed")


def test_after_a_while_the_end_is_forgotten_too(client, monkeypatch):
    monkeypatch.setattr(sessions, "QUIET_SECONDS", 0.4)
    monkeypatch.setattr(browser, "AFTER_SECONDS", 0.2)
    with Page(client) as page:
        page.start()
        page.breaks()
        assert _wait(lambda: page.key not in browser._CALLS)
        assert page.back() == {"type": "gone"}


def test_the_page_s_next_call_ends_the_one_it_has_lost(live):
    """Without it, a visitor who calls again would hear that there's already a call from their connection."""
    with Page(live) as page, Page(live) as again, Page(live, address=TRAIN) as stranger:
        assert page.start()["live"] is True
        page.his_turn_ends()
        page.breaks()
        assert stranger.start(after="0" * 32)["live"] is True, "somebody else's guess ends nothing"
        assert page.key in browser._CALLS
        began = time.monotonic()
        assert again.start(after=page.key)["live"] is True
        assert time.monotonic() - began < 2 and page.key not in browser._CALLS


@pytest.mark.parametrize("address, names_it, dollars", [(HOME, False, 2747.60), (TRAIN, True, 2747.60), (TRAIN, False, 3000.0)])
def test_the_next_call_over_another_network_knows_what_was_sent(client, address, names_it, dollars):
    """When the line is gone for good the page says "Call again and ask for your balance". Over 4G nothing had been sent, by him."""
    with Page(client) as page, Page(client, address=address) as again:
        _read_back(page)
        page.types("Yes, send it.")
        page.until("tool", name="confirm_transfer")
        page.his_turn_ends()
        again.start(**({"after": page.key} if names_it else {}))
        again.his_turn_ends()
        again.types(WHO)
        assert again.until("tool", name="verify_caller")["result"]["balances"]["USD"] == dollars


def test_also_when_a_call_in_between_was_never_taken(client, monkeypatch):
    with Page(client) as page, Page(client, address=TRAIN) as refused, Page(client, address=TRAIN) as again:
        _read_back(page)
        page.types("Yes, send it.")
        page.until("tool", name="confirm_transfer")
        page.his_turn_ends()
        with monkeypatch.context() as full:
            full.setattr(desk, "begin_call", lambda _: False)
            assert refused.start(after=page.key)["type"] == "denied"
        again.start(after=refused.key)
        again.his_turn_ends()
        again.types(WHO)
        assert again.until("tool", name="verify_caller")["result"]["balances"]["USD"] == 2747.60


def test_a_page_that_has_been_away_for_long_doesn_t_keep_the_line(live, monkeypatch):
    monkeypatch.setattr(desk, "STILL_THERE_SECONDS", 1.5)
    with Page(live) as page, Page(live) as other:
        page.start()
        page.his_turn_ends()
        page.breaks()
        time.sleep(1.6)
        began = time.monotonic()
        assert other.start()["live"] is True, "counted from its last sign of life, not from now"
        assert time.monotonic() - began < 1.4


def _speech(seconds: float, rate: int = 24_000) -> bytes:
    """Something that swells and fades like a voice."""
    return array("h", (int(9000 * math.sin(i / 9) * math.sin(i / 1500) ** 2) for i in range(int(seconds * rate)))).tobytes()


def _sounds(page: Page, seconds: float, each: int) -> list[bytes]:
    """The pieces that he sends of so much speech, `each` bytes a second."""
    live, pieces = page.client, []
    live.portal.call(_call(page).send_audio, _speech(seconds))
    while sum(map(len, pieces)) < seconds * each:
        pieces.append(page.until("sound")["sound"])
    return pieces


def test_his_voice_leaves_in_small_pieces(live):
    with Page(live) as page:
        page.start()
        page.his_turn_ends()
        pieces = _sounds(page, 1.5, 48_000)
        assert b"".join(pieces) == _speech(1.5)
        assert len(pieces) == 8 and max(map(len, pieces)) == browser.PIECE


def test_on_a_weak_line_the_sound_is_a_quarter_both_ways(live):
    with Page(live) as page:
        page.start()
        page.his_turn_ends()
        page.says({"type": "small"})
        page.until("small")
        pieces = _sounds(page, 1.5, 12_000)
        assert max(map(len, pieces)) == 4 + browser.PIECE // 4
        was, now = array("h", _speech(1.5)), array("h", b"".join(map(unfold, pieces)))
        assert len(was) == len(now)
        off = sum((a - b) ** 2 for a, b in zip(was, now)) / sum(a**2 for a in was)
        assert off < 0.003, "what is lost is 25 dB under his voice"

        call, taken = _call(page), []
        receive = call.receive

        async def listen():
            said = await receive()
            taken.append(dict(said or {}))
            return said

        call.receive = listen
        page.says({"type": "speech_end"}, squeeze(_speech(0.04, 16_000))[0], {"type": "speech_end"})
        assert _wait(lambda: any(one.get("type") == "audio" for one in taken))
        sound = next(one for one in taken if one.get("type") == "audio")
        assert len(sound["pcm"]) == 640 * 2 and "small" not in sound


def test_when_even_that_is_too_much_the_call_goes_on_in_writing(live):
    with Page(live) as page:
        page.start()
        page.his_turn_ends()
        page.says({"type": "no_sound"})
        assert page.until("mic")["closed"] == "line", "he doesn't listen any more either"
        page.types(WHO)
        page.until("tool", name="verify_caller")
        before = len(page.seen)
        page.his_turn_ends()
        answer = page.seen[before:]
        assert not any(one["type"] == "sound" for one in answer) and any(one["type"] == "voice" and one["text"] for one in answer)
        assert not any(one["type"] == "no_voice" for one in answer), "his voice is all right. It's the line"
        page.types(SEND)
        page.until("tool", name="prepare_transfer")
        page.his_turn_ends()
        page.types("Yes, send it.")
        page.until("tool", name="confirm_transfer")
        assert page.steps()[-1] == ("confirm_transfer", True)


def test_he_waits_for_the_read_back_to_be_heard_while_it_is_still_on_its_way(live, monkeypatch):
    """Or a yes after a gap in it wouldn't count, though all of it was heard."""
    monkeypatch.setattr(sessions, "PLAYED_SECONDS", 1)
    with Page(live) as page:
        page.start()
        page.his_turn_ends()
        page.types(WHO)
        page.until("tool")
        page.his_turn_ends()
        page.types(SEND)
        page.until("tool", name="prepare_transfer")
        page.breaks()  # In the middle of the read-back.
        time.sleep(2.5)
        page.back()
        page.his_turn_ends()
        page.types("Yes, send it.")
        page.until("tool", name="confirm_transfer")
        assert page.steps()[-1] == ("confirm_transfer", True)


def test_a_yes_from_the_gap_counts_if_the_read_back_was_heard_before_it(client):
    """He had said it all, and the page played its end and took the yes while the connection was gone."""
    with Page(client) as page:
        page.start()
        page.his_turn_ends()
        page.types(WHO)
        page.until("tool", name="verify_caller")
        page.his_turn_ends()
        page.plays = False
        page.types(SEND)
        page.until("tool", name="prepare_transfer")
        turn = page.until("turn")
        page.breaks()
        page.ours += [{"type": "played", "n": turn["n"]}, {"type": "text", "text": "Yes, send it."}]
        page.plays = True
        page.back()
        page.until("tool", name="confirm_transfer")
        assert page.steps()[-1] == ("confirm_transfer", True)


@pytest.mark.parametrize("order, yes", [(SEND, "Yes, send it."), ("Swap 100 dollars to USDC.", "Yes, swap it.")])
def test_a_yes_from_the_gap_is_no_answer_to_a_read_back_that_came_after_it(client, order, yes):
    with Page(client) as page:
        page.start()
        page.his_turn_ends()
        page.types(WHO)
        page.until("tool", name="verify_caller")
        page.his_turn_ends()
        page.breaks()
        page.ours += [{"type": "text", "text": order}, {"type": "text", "text": yes}]
        page.back()
        page.until("tool", name="prepare_transfer")
        page.his_turn_ends()
        page.his_turn_ends()
        assert ("confirm_transfer", True) not in page.steps()
        page.types(yes)
        page.until("tool", name="confirm_transfer")
        assert page.steps()[-1] == ("confirm_transfer", True), "he has asked again, and this one counts"


@pytest.mark.parametrize("each", [0.1, 0.9, 1.4])
def test_a_no_from_the_gap_comes_in_time_for_the_yes_before_it(client, each):
    """They tapped the yes and then said "No, wait.", while the connection was gone. Over a slow line the yes was here first, and the money
    was out before the rest had come."""
    with Page(client) as page:
        _read_back(page)
        page.breaks()
        page.ours += [{"type": "text", "text": "Yes, send it."}, {"type": "text", "text": "No, wait."}]
        page.back(each=each)
        while not any(one["type"] == "you" and one["text"] == "No, wait." for one in page.seen):
            page.until("you")
        page.his_turn_ends()
        page.types("What's my balance?")
        page.his_turn_ends()
        assert ("confirm_transfer", True) not in page.steps()


def test_a_yes_from_the_gap_doesnt_count_if_words_after_it_were_lost(client):
    """On a line too weak for sound the page throws away what was said in the gap. It can have been a "no"."""
    with Page(client) as page:
        _read_back(page)
        page.breaks()
        page.ours += [{"type": "no_sound", "lost": True}, {"type": "text", "text": "Yes, send it."}]
        page.back()
        page.until("tool", name="confirm_transfer")
        page.his_turn_ends()
        assert ("confirm_transfer", True) not in page.steps()
        page.types("Yes, send it.")
        page.until("tool", name="confirm_transfer")
        assert page.steps()[-1] == ("confirm_transfer", True), "he has read it out again, and this one counts"


@pytest.mark.parametrize("before, after", [([], ["Yes.", "Yes, send it."]), (["Yes."], ["Yes, send it."])])
def test_a_yes_to_the_read_back_counts_whatever_other_yes_is_there(client, before, after):
    """In a gap nobody answers, so they say it twice. The second was more that they had said, and he refused the first. A yes from before the
    read-back had him read it out again. Either way the good one was too early for that, he refused it as well, and read it out a third time."""
    with Page(client) as page:
        page.start()
        page.his_turn_ends()
        page.types(WHO)
        page.until("tool", name="verify_caller")
        page.his_turn_ends()
        page.breaks()
        page.ours += [{"type": "text", "text": text} for text in (SEND, *before)]
        page.plays = False
        page.back()
        page.until("tool", name="prepare_transfer")
        turn = page.until("turn")
        page.breaks()
        page.ours += [{"type": "played", "n": turn["n"]}, *({"type": "text", "text": text} for text in after)]
        page.plays = True
        page.back()
        page.until("tool", name="confirm_transfer")
        assert page.steps()[-1] == ("confirm_transfer", True)
        page.his_turn_ends()
        page.types("What's my balance?")
        page.his_turn_ends()
        assert page.steps().count(("confirm_transfer", True)) == 1


def test_the_end_of_another_line_isn_t_the_end_of_the_read_back(client):
    """After a gap the page can still say that it has played what he said before it."""
    with Page(client) as page:
        page.start()
        page.his_turn_ends()
        page.types(WHO)
        page.until("tool", name="verify_caller")
        page.his_turn_ends()
        page.plays = False
        page.types(SEND)
        page.until("tool", name="prepare_transfer")
        turn = page.until("turn")
        page.says({"type": "played", "n": turn["n"] - 1})
        page.confirms()
        page.until("pong")
        time.sleep(0.2)
        assert not any(call.policy.readback_played for call in _sessions(page))
        page.says({"type": "played", "n": turn["n"]})
        page.until("state")
        page.types("Yes, send it.")
        page.until("tool", name="confirm_transfer")
        assert page.steps()[-1] == ("confirm_transfer", True)


def test_what_a_page_asks_of_the_line_counts_like_everything_else_it_sends(client):
    with Page(client) as page:
        page.start()
        page.his_turn_ends()
        for _ in range(sessions.MESSAGES_AT_ONCE + 200):
            page.socket.send_json({"type": "small"})
        assert page.until("ended", "closed")


def test_only_our_own_end_says_that_a_page_came_back(client):
    with Page(client) as page:
        page.start()
        page.his_turn_ends()
        noted = []
        call = next(iter(_sessions(page)))
        add = call.log.add
        call.log.add = lambda call_id, kind, payload: (noted.append(kind), add(call_id, kind, payload))
        page.says({"type": "came_back", "seconds": "a long time"}, {"type": "no_sound"}, {"type": "no_sound"})
        page.breaks()
        page.back()
        page.types(WHO)
        page.until("tool")
        assert noted.count("came_back") == 1 and noted.count("no_sound") == 1


def test_a_read_back_whose_sound_is_given_up_is_there_to_be_read(live, monkeypatch):
    real = sessions.speak_stream

    def slowly(*given, **more):
        time.sleep(0.4)
        yield from real(*given, **more)

    with Page(live) as page:
        page.start()
        page.his_turn_ends()
        page.types(WHO)
        page.until("tool", name="verify_caller")
        page.his_turn_ends()
        monkeypatch.setattr(sessions, "speak_stream", slowly)
        page.types(SEND)
        page.until("tool", name="prepare_transfer")
        said = page.until("agent")
        page.says({"type": "no_sound"})
        assert page.until("voice", "turn").get("text") == said["text"]


def test_a_page_that_takes_nothing_doesn_t_pile_up_his_voice(live):
    with Page(live) as page:
        page.start()
        call = _call(page)
        for _ in range(3 * browser.AHEAD_PIECES):
            live.portal.call(call.send_audio, bytes(browser.PIECE))
        time.sleep(0.2)
        assert sum(kind == "sound" for kind, _ in call._unsure) <= browser.AHEAD_PIECES
        assert call.behind


@pytest.mark.parametrize("small", [b"", b"\0" * 4, b"\0\0\xff\0" + b"\0" * 20, b"\0" * (LONGEST + 1)])
def test_broken_sound_is_no_sound(small):
    assert unfold(small) == b""


def test_the_page_and_the_server_make_and_read_the_same_small_sound():
    """The same sample is in frontend/test/small-sound.test.ts."""
    sample = json.loads((Path(__file__).resolve().parents[2] / "frontend/test/small-sound.json").read_text())
    pcm, small, back = (base64.b64decode(sample[name]) for name in ("pcm", "small", "back"))
    assert squeeze(pcm, sample["step"]) == (small, sample["next"])
    assert unfold(small) == back
    assert len(small) == 4 + math.ceil(len(pcm) / 4)
