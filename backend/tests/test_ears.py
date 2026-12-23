"""Speech to text while the caller speaks, against a stand-in for Google's streaming service."""

from __future__ import annotations

import asyncio
import base64
import json

import pytest
from websockets.asyncio.server import serve

from app import ears
from tests.test_backup import Caller, google  # noqa: F401  (google is a fixture)

SOUND = b"\x00\x10" * 4000


async def test_repeated_stream_timeouts_skip_one_wait_then_retry(monkeypatch):
    listener = ears.Ears()
    calls = []

    async def listen(sound, before):
        calls.append(await sound.get())
        if len(calls) <= 2:
            raise TimeoutError
        return "Recovered."

    monkeypatch.setattr(ears, "EARS_URL", "unused")
    monkeypatch.setattr(listener, "_listen", listen)
    for pcm in (b"first", b"second", b"third"):
        listener.hear(pcm)
        assert await listener.words() is None  # Use the whole recording.
    listener.hear(b"fourth")
    assert await listener.words() == "Recovered."
    assert calls == [b"first", b"second", b"fourth"]


class Service:
    """Answers each utterance with the next of `answers`; a number waits so long, None hangs up."""

    def __init__(self) -> None:
        self.answers: list = []
        self.lines = 0
        self.heard: list[bytes] = []
        self.set_up_after: list[float] = []  # Seconds, for each new line.

    async def __call__(self, line) -> None:
        self.lines += 1
        setup = json.loads(await line.recv())["setup"]
        assert setup["realtimeInputConfig"]["automaticActivityDetection"]["disabled"] is True
        if self.set_up_after:
            await asyncio.sleep(self.set_up_after.pop(0))
        await line.send(json.dumps({"setupComplete": {}}))
        sound = b""
        async for message in line:
            said = json.loads(message)["realtimeInput"]
            if "activityStart" in said:
                sound = b""
            elif "audio" in said:
                sound += base64.b64decode(said["audio"]["data"])
                await line.send(json.dumps({"serverContent": {"interimInputTranscription": {"text": "half a th"}}}))
            else:
                self.heard.append(sound)
                answer = self.answers.pop(0)
                if answer is None:
                    await line.close(1011, "quota exceeded for key")
                    return
                if isinstance(answer, tuple):
                    await asyncio.sleep(answer[0])
                    answer = answer[1]
                words, _, late = answer.partition("[complete]")
                for part in words.split("|"):
                    await line.send(json.dumps({"serverContent": {"inputTranscription": {"text": part}}}))
                await line.send(json.dumps({"serverContent": {"generationComplete": True}}))
                if late:
                    await asyncio.sleep(0.2)
                    await line.send(json.dumps({"serverContent": {"inputTranscription": {"text": late}}}))


@pytest.fixture
async def service(monkeypatch):
    found = Service()
    async with serve(found, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        monkeypatch.setattr(ears, "EARS_URL", f"ws://127.0.0.1:{port}")
        monkeypatch.setattr(ears, "EARS_SECONDS", 0.5)
        yield found


async def _speaks(caller) -> None:
    await caller.turn({"type": "audio", "pcm": SOUND}, {"type": "audio", "pcm": SOUND}, {"type": "speech_end"})


async def test_a_spoken_call_uses_one_line_and_sends_the_money(google, service):
    service.answers = [
        "My customer ID is CUST-1001| and the last four is 4412.",
        "Send 250 dollars to Panama for Maria Gonzalez.",
        " Yes, send it.",
    ]
    caller = Caller()
    await caller.turn()
    for _ in range(3):
        await _speaks(caller)
    assert [event["text"] for event in caller.seen("you")][-1] == "Yes, send it."
    assert len(caller.session.state.transfers()) == 1
    assert service.lines == 1
    assert service.heard == [SOUND * 2] * 3
    await caller.hang_up()


@pytest.mark.parametrize("broken", [None, (2, "Send 900 dollars to Nigeria for Ada Obi.")], ids=["hangs up", "too slow"])
async def test_when_it_fails_the_recording_is_sent_in_one_piece(google, service, monkeypatch, broken):
    monkeypatch.setattr("app.session.transcribe", lambda pcm, live: "My customer ID is CUST-1001 and the last four is 4412.")
    service.answers = [broken, "Send 250 dollars to Panama for Maria Gonzalez."]
    caller = Caller()
    await caller.turn()
    await _speaks(caller)
    assert caller.seen("tool")[-1]["name"] == "verify_caller"
    await _speaks(caller)
    assert "Please confirm: send $250 to Maria Gonzalez" in caller.seen("agent")[-1]["text"]
    assert not any("900" in event["text"] for event in caller.seen("you"))  # The late words are never taken for new ones.
    assert service.lines == 2
    assert not caller.seen("mode")
    await caller.hang_up()


async def _until(true) -> bool:
    for _ in range(100):
        if true():
            return True
        await asyncio.sleep(0.02)
    return False


async def test_after_a_time_out_the_line_is_open_again_before_he_speaks(service):
    """It was opened with his next sentence, which then had to wait for it, and timed out as well."""
    service.answers = [(2, "Send 900 dollars."), "Send 250 dollars."]
    listener = ears.Ears()
    listener.hear(SOUND)
    assert await listener.words() is None
    assert await _until(lambda: service.lines == 2 and listener._reopening.done())
    listener.hear(SOUND)
    assert await listener.words() == "Send 250 dollars."
    assert service.lines == 2
    listener.close()


async def test_a_call_that_ends_meanwhile_opens_no_new_line(service):
    service.answers = [(2, "Send 900 dollars.")]
    listener = ears.Ears()
    listener.hear(SOUND)
    waiting = asyncio.create_task(listener.words())
    await asyncio.sleep(0.2)
    listener.close()
    assert await waiting is None
    await asyncio.sleep(0.2)
    assert service.lines == 1 and listener._reopening is None


async def test_nor_does_one_that_ends_while_it_opens(service):
    service.answers, service.set_up_after = [(0.8, "Send 900 dollars.")], [0, 1.2]
    listener = ears.Ears()
    listener.hear(SOUND)
    assert await listener.words() is None
    assert await _until(lambda: service.lines == 2)
    listener.close()
    assert await _until(lambda: listener._reopening.done()) and listener._line is None


async def test_the_log_says_which_step_was_slow_and_nothing_he_said(service, caplog):
    service.answers, service.set_up_after = [(0.8, "Send 900 dollars."), "Never asked for."], [0, 1.2]
    listener = ears.Ears()
    for _ in range(2):
        listener.hear(SOUND)
        assert await listener.words() is None
    listener.close()
    said = [record.getMessage() for record in caplog.records if record.name == "corridor.ears"]
    assert [line.split(": ")[1].split(",")[0] for line in said] == ["TimeoutError", "TimeoutError"]
    assert "waiting for Google 0.5 s, no words had come" in said[0]
    assert "setting up 0." in said[1] and "waiting" not in said[1]
    assert "900" not in " ".join(said)


async def test_words_that_come_after_complete_still_count(google, service, monkeypatch):
    """Google doesn't promise the order, and here the late words are the ones that stop the money."""
    service.answers = ["My customer ID is CUST-1001 and the last four is 4412.", "Send 250 dollars to Panama for Maria Gonzalez.", "Yes.[complete] No, wait."]
    caller = Caller()
    await caller.turn()
    for _ in range(3):
        await _speaks(caller)
    assert caller.seen("you")[-1]["text"] == "Yes. No, wait."
    assert caller.session.state.transfers() == []
    await caller.hang_up()


async def test_late_words_are_not_taken_for_the_next_ones(google, service):
    service.answers = ["My customer ID is CUST-1001 and the last four is 4412.[complete] Send 900 dollars.", "Send 250 dollars to Panama for Maria Gonzalez."]
    caller = Caller()
    await caller.turn()
    for _ in range(2):
        await _speaks(caller)
        await asyncio.sleep(0.2)
    assert not any("900" in event["text"] for event in caller.seen("you"))
    assert "Please confirm: send $250 to Maria Gonzalez" in caller.seen("agent")[-1]["text"]
    await caller.hang_up()


async def test_nobody_answering_costs_nothing_but_the_old_way(google, monkeypatch):
    monkeypatch.setattr(ears, "EARS_URL", "ws://127.0.0.1:9")
    monkeypatch.setattr("app.session.transcribe", lambda pcm, live: "My customer ID is CUST-1001 and the last four is 4412.")
    caller = Caller()
    await caller.turn()
    await _speaks(caller)
    assert caller.seen("tool")[-1]["name"] == "verify_caller"
    await caller.hang_up()


async def test_a_noise_is_forgotten(google, service):
    service.answers = ["My customer ID is CUST-1001 and the last four is 4412."]
    caller = Caller()
    await caller.turn()
    await caller.transport.inbox.put({"type": "audio", "pcm": b"\x00\x10" * 400})
    await caller.transport.inbox.put({"type": "speech_end"})
    await asyncio.sleep(0.2)
    await _speaks(caller)
    assert len(caller.seen("you")) == 1
    assert caller.seen("tool")[-1]["name"] == "verify_caller"
    await caller.hang_up()
