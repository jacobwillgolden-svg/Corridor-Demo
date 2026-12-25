"""Only the prebuilt Google voice can speak during a public call."""

import pytest

from app.config import HELLO
from tests.test_backup import Caller, google  # noqa: F401

ID = "My customer id is CUST-1001 and the last four is 4412."
WHOLE = b"\1\0" * 24_000 * 5  # As long as it takes to say a line.


@pytest.fixture
def voices(monkeypatch):
    said = {"gemini": []}
    monkeypatch.setattr("app.session.speak_stream", lambda text, live=False, preferred="", **kwargs: iter([said["gemini"].append(text) or b"\1\0" * 2400]))
    return said


async def test_geminis_voice_says_all_of_a_live_call(google, voices):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await caller.hang_up()
    assert voices["gemini"][0] == HELLO and len(voices["gemini"]) == 2


@pytest.mark.parametrize("ready", [lambda *args, **kwargs: iter(()), lambda *args, **kwargs: 1 / 0])
async def test_text_only_when_geminis_isnt_there(google, voices, monkeypatch, ready):  # noqa: F811
    monkeypatch.setattr("app.session.speak_stream", ready)
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await caller.hang_up()
    assert caller.seen("voice") and not caller.transport.audio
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
    assert len(good) == 2 and caller.seen("voice")


def test_a_kept_greeting_costs_no_request(google, monkeypatch):  # noqa: F811
    """Google was asked for a "Hello." first, about once a call, to know whether it could still speak. The page says so now if it can't."""
    from app import gemini, limits

    monkeypatch.setitem(gemini._spoken, HELLO, WHOLE)
    assert list(gemini.speak_stream(HELLO, True, greeting=True)) == [WHOLE]
    limits.tts.exhaust(gemini.TTS_MODEL)
    assert list(gemini.speak_stream(HELLO, True, greeting=True)) == [WHOLE] and google.hits == 0


def test_a_full_minute_is_not_a_used_up_day(google, monkeypatch):  # noqa: F811
    from app import gemini, limits

    google.fail = (429, "Quota exceeded: requests per minute. Please retry in 20s.")
    with pytest.raises(RuntimeError):
        list(gemini.speak_stream("One.", True))
    hits = google.hits
    with pytest.raises(RuntimeError):
        list(gemini.speak_stream("Two.", True))
    assert google.hits == hits, "it rests until the time Google gave"
    assert limits.tts.available(gemini.TTS_MODEL) and not limits.tts.back_at(gemini.TTS_MODEL)
    google.fail = None
    monkeypatch.setattr(gemini, "_resting", {name: 0.0 for name in gemini._resting})
    assert list(gemini.speak_stream("Three.", True))


async def _a_call_without_new_lines(monkeypatch, *says):
    from app import gemini, limits

    monkeypatch.setitem(gemini._spoken, HELLO, WHOLE)
    limits.tts.exhaust(gemini.TTS_MODEL)
    caller = Caller()
    await caller.turn()
    for line in says:
        await caller.says(line)
    await caller.hang_up()
    return caller


async def test_the_page_says_once_that_his_voice_is_used_up(google, monkeypatch):  # noqa: F811
    from app import gemini, limits

    caller = await _a_call_without_new_lines(monkeypatch, ID, "Send 250 dollars to Panama for Maria Gonzalez.")
    told = caller.seen("no_voice")
    assert [one["back"] for one in told] == [limits.tts.back_at(gemini.TTS_MODEL)] and told[0]["back"].endswith(":00:00Z")
    kinds = [event["type"] for event in caller.transport.events if isinstance(event, dict)]
    assert kinds.index("no_voice") < kinds.index("agent"), "before he starts"
    assert caller.transport.audio, "the greeting was made before"
    assert len(caller.seen("voice")) == 2, "the rest is written"


async def test_what_was_made_before_is_still_heard(google, monkeypatch):  # noqa: F811
    from app import gemini
    from app.config import AFTER_NO

    monkeypatch.setitem(gemini._spoken, AFTER_NO, WHOLE)
    caller = await _a_call_without_new_lines(monkeypatch, ID, "Send 250 dollars to Panama for Maria Gonzalez.", "No.")
    assert caller.seen("agent")[-1]["text"] == AFTER_NO and len(caller.seen("voice")) == 2


async def test_a_line_that_fails_once_is_only_for_a_moment(google, voices, monkeypatch):  # noqa: F811
    caller = Caller()
    await caller.turn()
    monkeypatch.setattr("app.session.speak_stream", lambda *args, **kwargs: 1 / 0)
    await caller.says(ID)
    await caller.hang_up()
    assert [one["back"] for one in caller.seen("no_voice")] == [""]


async def test_nothing_of_it_when_he_can_speak_or_the_script_answers(google, voices):  # noqa: F811
    for live in (True, False):
        caller = Caller(live=live)
        await caller.turn()
        await caller.says(ID)
        await caller.hang_up()
        assert not caller.seen("no_voice")


def test_stock_voice():
    from app import gemini
    config = gemini._speech_request("Hello.")["generationConfig"]
    assert config["speechConfig"] == {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Umbriel"}}}



def test_a_voice_that_is_gone_doesnt_take_the_model_with_it(google, monkeypatch):  # noqa: F811
    from app import backup, gemini

    google.fail = (404, "The voice was not found or the caller does not have permission to access it.")
    with pytest.raises(RuntimeError):
        list(gemini.speak_stream("Hello.", True))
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
