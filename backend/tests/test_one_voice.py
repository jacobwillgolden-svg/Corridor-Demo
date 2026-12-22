"""Only the prebuilt Google voice can speak during a public call."""

import pytest

from app.config import HELLO
from tests.test_backup import Caller, google  # noqa: F401

ID = "My customer id is CUST-1001 and the last four is 4412."


@pytest.fixture
def voices(monkeypatch):
    said = {"gemini": [], "ours": []}
    monkeypatch.setattr("app.session.speak_stream", lambda text, live=False, preferred="", **kwargs: iter([said["gemini"].append(text) or b"\1\0" * 2400]))
    monkeypatch.setattr("app.own_voice.say", lambda text: said["ours"].append(text) or b"\1\0" * 2400)
    return said


async def test_geminis_voice_says_all_of_a_live_call(google, voices):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await caller.hang_up()
    assert voices["gemini"][0] == HELLO and len(voices["gemini"]) == 2 and not voices["ours"]


@pytest.mark.parametrize("ready", [lambda *args, **kwargs: iter(()), lambda *args, **kwargs: 1 / 0])
async def test_text_only_when_geminis_isnt_there(google, voices, monkeypatch, ready):  # noqa: F811
    monkeypatch.setattr("app.session.speak_stream", ready)
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await caller.hang_up()
    assert caller.seen("voice") and not voices["ours"] and not caller.transport.audio
    assert not caller.seen("mode"), "only the voice is missing: the model still answers"


async def test_a_failed_line_is_text_and_the_next_keeps_the_same_voice(google, voices, monkeypatch):  # noqa: F811
    caller = Caller()
    await caller.turn()
    good = voices["gemini"]

    def breaks(text, live=False, preferred="", **kwargs):
        raise RuntimeError("requests for the day")
        yield

    monkeypatch.setattr("app.session.speak_stream", breaks)
    await caller.says(ID)
    monkeypatch.setattr("app.session.speak_stream", lambda text, live=False, preferred="", **kwargs: iter([good.append(text) or b"\1\0"]))
    await caller.says("Send 250 dollars to Panama for Maria Gonzalez.")
    await caller.hang_up()
    assert len(good) == 2 and not voices["ours"] and caller.seen("voice")


def test_the_voice_is_tried_before_the_call(google, monkeypatch):  # noqa: F811
    from app import gemini

    monkeypatch.setattr(gemini, "_worked_at", float("-inf"))
    assert gemini.voice_ready() and google.hits == 1
    assert gemini.voice_ready() and google.hits == 1, "it just worked"
    monkeypatch.setattr(gemini, "_worked_at", float("-inf"))
    google.fail = (429, "this model has had its requests for the day, retry in 900")
    assert not gemini.voice_ready() and not gemini.voice_available()
    hits = google.hits
    assert not gemini.voice_ready() and google.hits == hits, "they rest until the time Google gave"


def test_stock_voice():
    from app import gemini
    config = gemini._speech_request("Hello.")["generationConfig"]
    assert config["speechConfig"] == {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Umbriel"}}}



def test_a_voice_that_is_gone_doesnt_take_the_model_with_it(google, monkeypatch):  # noqa: F811
    from app import backup, gemini

    monkeypatch.setattr(gemini, "_worked_at", float("-inf"))
    google.fail = (404, "The voice was not found or the caller does not have permission to access it.")
    assert not gemini.voice_ready()
    assert not backup.gemini_out()


def test_quota_stops_speech_without_retrying_or_stopping_text(google, monkeypatch):  # noqa: F811
    from io import BytesIO

    from app import backup, gemini, limits

    def stream(request):
        assert gemini.TTS_MODEL in request.full_url
        return BytesIO(b'data: {"error":{"code":429,"message":"No more today"}}\n')

    retries = []

    def retry(url, *args):
        retries.append(url)
        return {"error": {"status": "RESOURCE_EXHAUSTED", "message": "No more"}}

    monkeypatch.setattr(gemini, "_open", stream)
    monkeypatch.setattr(gemini, "_post", retry)
    with pytest.raises(RuntimeError, match="voice unavailable"):
        list(gemini.speak_stream("Test refusal.", True))
    assert not limits.tts.available(gemini.TTS_MODEL)
    assert not retries
    assert not backup.gemini_out()
    assert google.hits == 0
