"""The voice on our own server: what it is given to say, and what the caller gets with it and without it."""

from __future__ import annotations

import asyncio
import json

import pytest

from app import own_voice
from tests.test_backup import Caller, google  # noqa: F401  (google is a fixture)

ID = "My customer id is CUST-1001 and the last four is 4412."
ASK = "Quote 250 dollars to Panama for Maria Gonzalez."


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("the fee is $2.40,", "the fee is two dollars and forty cents,"),
        ("send $250 to Maria", "send two hundred fifty dollars to Maria"),
        ("send $1 to Maria", "send one dollar to Maria"),
        ("send $0.50 to Maria", "send fifty cents to Maria"),
        ("send $1,000.01 to Maria", "send one thousand dollars and one cent to Maria"),
        ("about 12 minutes.", "about twelve minutes."),
        ("they receive 412,000 pesos.", "they receive four hundred twelve thousand pesos."),
        ("they receive 160,250.5 naira.", "they receive one hundred sixty thousand two hundred fifty point five naira."),
        ("Payment PAY-24018 is in transit.", "payment two four zero one eight is in transit."),
        ("so you don't have to read any.", "so you don't have to reed any."),
        ("I read it back,", "I read it back,"),
        ("ending •••• now", "ending now"),
    ],
)
def test_short_forms_are_written_out(written, said):
    assert own_voice.as_said(written) == said


@pytest.mark.parametrize("single_sentence", [False, True])
def test_what_he_says_most_is_recorded_whole(monkeypatch, single_sentence):
    from app import script, seed
    from app.guard import sentences

    if single_sentence:  # Exercise the 160-character clip limit even when the script uses short sentences.
        monkeypatch.setattr(script, "WHERE", f"We send to {seed.DESTINATION_LIST}.")
    lines = own_voice.fixed_lines()
    for line in ("Who's calling?", "Both are on your screen.", "Which coin: bitcoin, ether, USDT or USDC?", "Shall I hand you over?"):
        assert line in lines
    assert not [line for line in lines if any(sign in line for sign in "{}_\\") or len(line) > 160]

    monkeypatch.setattr("app.session.CALL_VOICE", "kokoro")
    monkeypatch.setattr(own_voice, "there", lambda: True)
    monkeypatch.setattr(own_voice, "RECORDED", dict.fromkeys(lines))
    clips = [clip for sentence in sentences(script.WHERE) for clip in own_voice.parts(sentence)]
    assert " ".join(clips) == script.WHERE
    assert all(clip in lines for clip in clips)


def test_recordings_of_another_voice_are_left_aside(tmp_path, monkeypatch):
    (tmp_path / "said").mkdir()
    (tmp_path / "said" / "001.pcm").write_bytes(b"\0\0")
    kept = {"voice": "somebody_else", "lines": {"Hello.": "001.pcm", "Gone.": "002.pcm"}}
    (tmp_path / "said" / "lines.json").write_text(json.dumps(kept))
    monkeypatch.setattr(own_voice, "OWN_VOICE_DIR", tmp_path)
    assert own_voice._recorded() == {}
    monkeypatch.setattr(own_voice, "OWN_VOICE", "somebody_else")
    assert list(own_voice._recorded()) == ["Hello."]


def test_a_long_sentence_starts_early_and_loses_nothing(monkeypatch):
    read_back = "Please confirm: send $250 to Maria Gonzalez in Panama, the fee is $2.40, and they receive 250 balboas."
    assert own_voice.parts(read_back) == [read_back], "without the voice there is nothing to wait for"
    monkeypatch.setattr("app.session.CALL_VOICE", "kokoro")
    monkeypatch.setattr(own_voice, "there", lambda: True)
    assert own_voice.parts(read_back) == [
        "Please confirm: send $250 to Maria Gonzalez in Panama,",
        "the fee is $2.40, and they receive 250 balboas.",
    ]
    assert own_voice.parts("Shall I send it?") == ["Shall I send it?"]


def test_without_its_files_it_says_so_at_once():
    with pytest.raises(RuntimeError):
        own_voice.say("A sentence nobody has recorded.")


async def test_browser_switch_enables_kokoro(google, monkeypatch):  # noqa: F811
    said = []
    monkeypatch.setattr("app.session.CALL_VOICE", "kokoro")
    monkeypatch.setattr(own_voice, "there", lambda: True)
    monkeypatch.setattr(own_voice, "say", lambda text: said.append(text) or b"\1\0" * 2400)
    caller = Caller(live=False)
    await caller.turn()
    await caller.says(ID)
    await caller.says(ASK)
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    assert not caller.seen("voice"), "nothing is left for the page to show without sound"
    assert "Who's calling?" in said and "the fee is $2.40, and they receive 250 balboas." in said
    assert google.hits == 0
    await caller.hang_up()


async def test_when_our_own_voice_fails_the_words_are_shown_and_the_call_goes_on(google, monkeypatch):  # noqa: F811
    def broken(text):
        raise RuntimeError("no memory")

    monkeypatch.setattr("app.session.CALL_VOICE", "kokoro")
    monkeypatch.setattr(own_voice, "there", lambda: True)
    monkeypatch.setattr(own_voice, "say", broken)
    caller = Caller(live=False)
    await caller.turn()
    await caller.says(ID)
    await caller.says(ASK)
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    assert "Shall I send it?" in [event["text"] for event in caller.seen("voice")]
    await caller.hang_up()


async def test_a_slow_voice_never_holds_up_the_call(google, monkeypatch):  # noqa: F811
    import time

    monkeypatch.setattr("app.session.OWN_VOICE_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr("app.session.CALL_VOICE", "kokoro")
    monkeypatch.setattr(own_voice, "there", lambda: True)
    monkeypatch.setattr(own_voice, "say", lambda text: time.sleep(0.3) or b"\1\0" * 10)
    caller = Caller(live=False)
    await asyncio.wait_for(caller.turn(), timeout=5)
    assert [event["text"] for event in caller.seen("voice")][-1] == "Who's calling?"
    await caller.hang_up()


@pytest.mark.parametrize(
    "words",
    [
        "I don't have a customer ID.", "i dont have one", "What's my customer ID?", "what id?", "Where do I find my number?",
        "I'm not a customer.", "I don't know it.", "which number?", "no id",
    ],
)  # fmt: skip
def test_a_caller_without_an_id_is_told_where_it_is(words):
    from app.script import YOUR_CARD, answer

    hello = {"role": "assistant", "content": "Payments desk. Who's calling?"}
    asked = {"role": "assistant", "content": answer({"messages": [hello, {"role": "user", "content": "taylor"}]})["content"]}
    assert asked["content"].endswith("Both are on your screen.")
    said = answer({"messages": [hello, {"role": "user", "content": "taylor"}, asked, {"role": "user", "content": words}]})["content"]
    assert said.startswith(YOUR_CARD)


@pytest.mark.parametrize("words", ["Do you take bitcoin?", "is this on a blockchain", "Do you do crypto?"])
def test_crypto_gets_a_plain_answer(words):
    from app.coin_script import COINS_DO
    from app.script import answer

    hello = {"role": "assistant", "content": "Payments desk. Who's calling?"}
    assert answer({"messages": [hello, {"role": "user", "content": words}]})["content"].startswith(COINS_DO)


@pytest.mark.parametrize(("espeak", "right"), [("ðɪ ˌiθəɹˈiəm nˈɛtwɜɹk", "ðɪ ɪθˈɪɹiəm nˈɛtwɜɹk"), ("θˈWzənd nˈɛɹə.", "θˈWzənd nˈIɹə."), ("ˈiθəɹ", "ˈiθəɹ")])
def test_ethereum_and_naira_are_said_as_people_say_them(espeak, right):
    """He said "ether-reum". Ether itself was right, and stays."""
    for wrong, mended in own_voice._MENDED:
        espeak = wrong.sub(mended, espeak)
    assert espeak == right


@pytest.mark.parametrize(
    "line",
    [
        "The fee is $0.25, and it can't be called back. Shall I send it?",
        "Please confirm: send $250 to Maria, the fee is $2.40, and they receive 412,500 pesos.",
        "Payment PAY-24018 is in transit.",
        "You have 0.0025 bitcoin and 1,500 USDC.",
    ],
)
def test_geminis_voice_gets_no_figures(line):
    """Given "$0.25", it said 25 dollars, right before asking for the yes."""
    from app import gemini

    read = gemini._speech_request(line)["contents"][0]["parts"][0]["text"]
    assert not any(sign.isdigit() or sign == "$" for sign in read), read


def test_a_fee_under_a_dollar_is_cents_and_the_pause_stays():
    assert own_voice.in_words("The fee is $0.25, and it can't") == "The fee is twenty five cents, and it can't"
    assert own_voice.in_words("send $250, then 100, and 1,000.") == "send two hundred fifty dollars, then one hundred, and one thousand."
