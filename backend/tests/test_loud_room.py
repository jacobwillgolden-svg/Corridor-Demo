"""Music around the caller. The page says so (`noisy`), and then he rather asks again than guesses.

A "yeah" from a song is a clear yes to the money rules, and speech to text can write down a number that nobody said.
"""

import asyncio
import time

import pytest

from app import loud
from app.config import MISHEARD
from tests.test_backup import Caller, google  # noqa: F401
from tests.test_endings import _model
from tests.test_noise import ID, SEND, hears  # noqa: F401
from tests.test_over_him import _at_the_read_back, _speaking
from tests.test_whole_lines import _until

LOUD_SOUND = ({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end", "noisy": True})


@pytest.fixture
def ear(monkeypatch):
    """What each try at the next sound makes of it: the first one, and the second he asks for when there's a number in it."""
    tries: list[str] = []
    for one in ("transcribe", "transcribe_again"):
        monkeypatch.setattr(f"app.session.{one}", lambda pcm, live=False: tries.pop(0) if tries else "")
    return tries


async def _in_the_noise(caller, ear, *tries, quiet=False):
    ear[:] = tries
    lines = len(caller.seen("agent"))
    for message in LOUD_SOUND:
        await caller.transport.inbox.put(message)
    for _ in range(150 if not quiet else 50):
        await asyncio.sleep(0.02)
        if len(caller.seen("agent")) > lines:
            break
    await asyncio.sleep(0.1)
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.1)
    caller.turns = len(caller.seen("turn"))
    return " ".join(event["text"] for event in caller.seen("agent")[lines:])


async def _waiting_for_a_yes():
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await caller.says(SEND)
    assert caller.seen("agent")[-1]["text"].endswith("Shall I send it?")
    return caller


@pytest.mark.parametrize("sung", ["Yeah.", "Yeah, yeah, yeah.", "Oh yeah.", "Do it.", "Sure.", "I do.", "Let's go.", "Of course.", "Absolutely."])
async def test_a_songs_yeah_sends_no_money(google, ear, sung):  # noqa: F811
    caller = await _waiting_for_a_yes()
    assert await _in_the_noise(caller, ear, sung) == loud.BE_CERTAIN
    assert not caller.session.state.transfers() and caller.seen("lost")
    await _in_the_noise(caller, ear, "Yes, send it.", "Yeah, send it.")  # He said how, and that counts at once.
    assert len(caller.session.state.transfers()) == 1, caller.seen("agent")
    await caller.hang_up()


@pytest.mark.parametrize("words, sent", [("Send 50 USDT to Maria.", 1), ("Send it to Maria, please.", 1), ("Send 60 USDT to Maria.", 0), ("Send 50 USDT to Priya.", 0), ("Send all of it.", 0)])
async def test_the_few_words_he_asks_for_count(google, ear, words, sent):  # noqa: F811
    """ "Tell me in a few words what to do." "Send 50 USDT to Maria." "A clear yes is all I need." "Yes." And so on, round and round."""
    caller = await _waiting_for_a_yes()
    assert await _in_the_noise(caller, ear, "Yes.") == loud.BE_CERTAIN
    await _in_the_noise(caller, ear, words, words)
    assert len(caller.session.state.transfers()) == sent, caller.seen("agent")[-1]
    await caller.hang_up()


async def test_the_same_order_out_of_the_blue_is_no_yes(google, ear):  # noqa: F811
    caller = await _waiting_for_a_yes()
    await _in_the_noise(caller, ear, "Send 50 USDT to Maria.", "Send 50 USDT to Maria.")
    assert not caller.session.state.transfers()
    await caller.hang_up()


@pytest.mark.parametrize("second", ["Yes. No, wait.", "Guess who's sending it.", "", None])
async def test_a_whole_yes_has_to_be_heard_alike_twice(google, monkeypatch, second):  # noqa: F811
    """At the edge of what can be made out, a free recogniser wrote "Yes, send it." for "Yes, no, wait."."""
    tries = ["Yes, send it.", second]

    def transcribe(pcm, live=False):
        if (said := tries.pop(0)) is None:
            raise RuntimeError("busy")
        return said

    monkeypatch.setattr("app.session.transcribe", transcribe)
    monkeypatch.setattr("app.session.transcribe_again", transcribe)
    caller = await _waiting_for_a_yes()
    await caller.turn(*LOUD_SOUND)
    assert caller.seen("agent")[-1]["text"] == loud.BE_CERTAIN and not caller.session.state.transfers()
    await caller.says("Yes")  # A tap on the button.
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("words", ["Yeah.", "Yes, send it."])
async def test_nor_does_one_sung_over_his_last_words(google, hears, words):  # noqa: F811
    """Without noise it would be kept, and count once he has finished."""
    caller = await _at_the_read_back()
    hears["text"] = words
    for message in ({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end", "left": 0.6, "noisy": True}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(1)
    assert caller.seen("carry_on")[0]["yes"] == ""
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(0.4)
    assert caller.seen("agent")[-1]["text"] == loud.BE_CERTAIN and not caller.session.state.transfers()
    await caller.hang_up()


async def test_a_yes_that_sends_nothing_counts_in_a_loud_room_too(google, hears):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await _speaking(caller, "How long does it take to Panama?")
    hears["text"] = "Yes."
    for message in ({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end", "left": 0.6, "noisy": True}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.5)
    assert caller.seen("carry_on")[-1]["yes"] == "Yes."
    await caller.hang_up()


async def test_without_noise_a_plain_yes_is_enough(google, hears):  # noqa: F811
    caller = await _waiting_for_a_yes()
    hears["text"] = "Yes."
    await caller.turn({"type": "audio", "pcm": b"\x00\x10" * 4000}, {"type": "speech_end"})
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


async def test_a_number_counts_only_if_it_is_heard_alike_twice(google, ear):  # noqa: F811
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    assert await _in_the_noise(caller, ear, "Send 15 USDT to Maria.", "Send 50 USDT to Maria.") == loud.WHICH_NUMBER
    assert await _in_the_noise(caller, ear, "Seven hundred dollars", "", quiet=True) == loud.TYPE_IT, "nobody said that one"
    assert not caller.seen("you")[1:] and not caller.session.state.policy.current_quote
    said = await _in_the_noise(caller, ear, "Send fifty USDT to Maria.", "Send 50 USDT to Maria.")
    assert "send 50 USDT" in said and "Maria Gonzalez" in said and said.endswith("Shall I send it?")
    await caller.hang_up()


async def test_when_the_second_try_breaks_the_first_one_counts(google, monkeypatch):  # noqa: F811
    """Otherwise nobody could say a number any more. He reads every amount back."""
    tries = ["Send 50 USDT to Maria."]

    def transcribe(pcm, live=False):
        if not tries:
            raise RuntimeError("busy")
        return tries.pop()

    monkeypatch.setattr("app.session.transcribe", transcribe)
    monkeypatch.setattr("app.session.transcribe_again", transcribe)
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    await caller.turn(*LOUD_SOUND)
    assert "send 50 USDT" in caller.seen("agent")[-1]["text"]
    await caller.hang_up()


async def test_a_correction_that_got_lost_in_the_noise_isnt_sent_over(google, ear):  # noqa: F811
    """ "No, make it 15.", and the second ear heard 50. He asked for the number again, and the next yes sent what he had read out before."""
    caller = await _waiting_for_a_yes()
    assert await _in_the_noise(caller, ear, "No, make it 15.", "No, make it 50.") == loud.WHICH_NUMBER
    said = await _in_the_noise(caller, ear, "Yes, send it.", "Yes, send it.")
    assert said.endswith("Shall I send it?") and not caller.session.state.transfers(), "he reads it out again first"
    await _in_the_noise(caller, ear, "Yes, send it.", "Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("words", ["Yeah.", "Yes.", "Yes, send it."])
@pytest.mark.parametrize("noisy", [True, False])
async def test_a_yes_from_before_he_has_read_it_out_is_no_answer(google, ear, words, noisy):  # noqa: F811
    """A song's "yeah" while he was still thinking about the order waited until he had read it out, and then sent the money."""
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    think = caller.session._run_hermes

    def slowly(text, live):
        time.sleep(1)
        return think(text, live)

    caller.session._run_hermes = slowly
    ear[:] = [words, words]
    for message in ({"type": "text", "text": SEND}, {"type": "audio", "pcm": b"\x00\x10" * 12_000}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.2)
    await caller.transport.inbox.put({"type": "speech_end", **({"noisy": True} if noisy else {})})
    caller.turns += 1
    while len(caller.seen("turn")) < caller.turns:
        await asyncio.sleep(0.02)
    assert caller.seen("agent")[-1]["text"].endswith("Shall I send it?")
    await caller.transport.inbox.put({"type": "played"})
    await asyncio.sleep(1)
    assert not caller.session.state.transfers() and caller.seen("state")[-1]["state"] == "listening"
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("noisy", [True, False])
async def test_nor_is_one_from_before_he_has_read_the_same_out_again(google, ear, noisy):  # noqa: F811
    """ "How long does it take?", and a song's "yeah" while he thinks. He answers and reads the same transfer out once more. Then the money went
    out, and nobody had said a word since."""
    question = "How long does it take?"
    _model({question: "It takes about two minutes. Shall I send it?"})
    caller = await _waiting_for_a_yes()
    think = caller.session._run_hermes

    def slowly(text, live):
        time.sleep(1)
        return think(text, live)

    caller.session._run_hermes = slowly
    ear[:] = ["Yeah.", "Yeah."]
    for message in ({"type": "text", "text": question}, {"type": "audio", "pcm": b"\x00\x10" * 12_000}):
        await caller.transport.inbox.put(message)
    await asyncio.sleep(0.2)
    await caller.transport.inbox.put({"type": "speech_end", **({"noisy": True} if noisy else {})})
    caller.turns += 1
    while len(caller.seen("turn")) < caller.turns:
        await asyncio.sleep(0.02)
    assert "about two minutes" in " ".join(event["text"] for event in caller.seen("agent")[-3:])
    for _ in range(3 if noisy else 1):  # Where it's loud he then asks whether that was a yes.
        await caller.transport.inbox.put({"type": "played"})
        await asyncio.sleep(0.5)
    assert not caller.session.state.transfers()
    caller.turns = len(caller.seen("turn"))
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("typed", [True, False])
async def test_nor_is_a_stuttered_one(google, ear, monkeypatch, typed):  # noqa: F811
    """The money rules get "Y-yes" as "yes", so whatever asks when a yes came has to see one in it as well."""
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    monkeypatch.setattr(caller.session, "_agrees", lambda text: False)  # "First name Maria, last name Gonzalez.": the model gets that, the script doesn't.
    ear[:] = ["Y-yes, send it."]
    yes = [{"type": "text", "text": "Y-yes, send it."}] if typed else [LOUD_SOUND[0], {"type": "speech_end"}]
    await caller.turn({"type": "text", "text": SEND}, *yes)
    assert caller.seen("agent")[-1]["text"].endswith("Shall I send it?")
    await asyncio.sleep(1)
    assert not caller.session.state.transfers()
    await caller.says("Y-yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("noisy", [True, False])
async def test_he_asks_about_one_that_began_before_he_had_read_it_out(google, ear, noisy):  # noqa: F811
    """The sound came in while he was still thinking, and its end only once he had read it all out. Nobody knows when in it the yes was."""
    caller = Caller()
    await caller.turn()
    await caller.says(ID)
    ear[:] = ["Yes, send it.", "Yes, send it."]
    await caller.transport.inbox.put(LOUD_SOUND[0])
    await caller.says(SEND)
    await caller.turn({"type": "speech_end", **({"noisy": True} if noisy else {})})
    assert caller.seen("agent")[-1]["text"] == loud.BE_CERTAIN and not caller.session.state.transfers()
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


async def test_a_whole_yes_right_after_his_last_word_is_heard_twice_and_counts(google, ear):  # noqa: F811
    """The page says that the end of his line can be in it. He asked for a yes again and again, and from the third time on he said nothing."""
    caller = await _waiting_for_a_yes()
    ear[:] = ["Yes, send it.", "Yes, send it."]
    for message in (LOUD_SOUND[0], {**LOUD_SOUND[1], "left": 0}):
        await caller.transport.inbox.put(message)
    await _until(lambda: caller.session.state.transfers())
    assert len(caller.session.state.transfers()) == 1 and not ear
    await caller.hang_up()


async def test_he_doesnt_read_it_out_to_a_song_again_and_again(google, ear):  # noqa: F811
    caller = await _waiting_for_a_yes()
    said = [await _in_the_noise(caller, ear, "Oh, oh.", quiet=True) for _ in range(6)]
    assert sum("Shall I send it?" in line for line in said) <= 2 and said[-1] == "" and loud.TYPE_IT in said, said
    assert (await _in_the_noise(caller, ear, "Can you say that again?")).endswith("Shall I send it?"), "whoever asks to hear it again does"
    await caller.hang_up()


async def test_a_yes_that_goes_on_isnt_one(google, monkeypatch):  # noqa: F811
    """ "Yes, send it. ... No, wait.": the second half begins while the second ear still listens to the first."""
    tries = ["Yes, send it.", "Yes, send it."]

    def slowly(pcm, live=False):
        time.sleep(0.05 if len(tries) == 2 else 0.8)
        return tries.pop() if tries else "No, wait."

    monkeypatch.setattr("app.session.transcribe", slowly)
    monkeypatch.setattr("app.session.transcribe_again", slowly)
    caller = await _waiting_for_a_yes()
    # The page sends more than half a second from before a word too, so the first message of it is long enough.
    for message in (*LOUD_SOUND, {"type": "audio", "pcm": b"\x00\x10" * 10000}, LOUD_SOUND[-1]):
        await caller.transport.inbox.put(message)
        await asyncio.sleep(0.3)
    await _until(lambda: "wait" in " ".join(event["text"].lower() for event in caller.seen("you")))
    await _until(lambda: not caller.session.turn_lock.locked())
    assert not caller.session.state.transfers()
    assert [event["text"] for event in caller.seen("you")][-2:] == ["Yes, send it.", "No, wait."], "in the order they were said"
    await caller.hang_up()


async def test_a_tap_counts_though_he_isnt_sure_of_the_words(google, monkeypatch):  # noqa: F811
    """They said it and tapped. He listened to it a second time, heard something else and asked, and for that he refused the tap."""
    tries = ["Yes, send it.", "Guess who's sending it."]

    def slowly(pcm, live=False):
        words = tries.pop(0)
        time.sleep(0.5)
        return words

    monkeypatch.setattr("app.session.transcribe", slowly)
    monkeypatch.setattr("app.session.transcribe_again", slowly)
    caller = await _waiting_for_a_yes()
    for message in LOUD_SOUND:
        await caller.transport.inbox.put(message)
    await _until(lambda: not tries)
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


@pytest.mark.parametrize("after", ["", "Thank you."])
async def test_a_drum_after_a_yes_doesnt_undo_it(google, monkeypatch, after):  # noqa: F811
    """Anything at all that was heard while the second ear listened used to cancel the yes, six times out of six."""
    tries = [after, "Yes, send it.", "Yes, send it."]

    def slowly(pcm, live=False):
        time.sleep(0.05 if len(tries) == 3 else 0.8)
        return tries.pop() if tries else after

    monkeypatch.setattr("app.session.transcribe", slowly)
    monkeypatch.setattr("app.session.transcribe_again", slowly)
    caller = await _waiting_for_a_yes()
    for message in (*LOUD_SOUND, {"type": "audio", "pcm": b"\x00\x10" * 10000}, LOUD_SOUND[-1]):
        await caller.transport.inbox.put(message)
        await asyncio.sleep(0.3)
    if after:  # He asks once more, and then it goes out. He doesn't go round in circles.
        await _until(lambda: "Thank you." in [event["text"] for event in caller.seen("you")] and not caller.session.turn_lock.locked())
        await caller.says("Yes, send it.")
    await _until(lambda: caller.session.state.transfers())
    assert sum(event["text"].startswith("I want to be certain") for event in caller.seen("agent")) <= 1
    await caller.hang_up()


async def test_the_second_ear_is_another_model(google, monkeypatch):  # noqa: F811
    """When the words didn't come while they were spoken, the recording has been written down already, and by the one that would be asked again."""
    asked = []
    for one in ("transcribe", "transcribe_again"):
        monkeypatch.setattr(f"app.session.{one}", lambda pcm, live=False, one=one: asked.append(one) or "Yes, send it.")
    caller = await _waiting_for_a_yes()
    await caller.turn(*LOUD_SOUND)
    assert asked == ["transcribe", "transcribe_again"] and len(caller.session.state.transfers()) == 1

    async def words(may_send_money=False):
        return "Yes, send it."

    caller.session.ears.words = words  # They came while they were spoken.
    await caller.says("Send 20 dollars to Panama for Maria Gonzalez.")
    asked.clear()
    await caller.turn(*LOUD_SOUND)
    assert asked == ["transcribe"] and len(caller.session.state.transfers()) == 2
    await caller.hang_up()


async def test_he_says_once_that_it_is_loud_then_offers_typing_and_then_leaves_it_to_the_page(google, ear):  # noqa: F811
    """He went round in "I didn't catch that". Half the time there are no words, and half the time words that mean nothing here."""
    sung = ["I never thought I'd see the day.", "This is not where I belong.", "So I wait.", ""]
    _model(dict.fromkeys(sung, MISHEARD))
    caller = Caller()
    await caller.turn()
    said = [await _in_the_noise(caller, ear, words, quiet=True) for words in sung]
    assert said[:2] == [loud.COME_CLOSER, loud.TYPE_IT] and not said[2] and not said[3]
    assert len(caller.seen("lost")) >= 3 and MISHEARD not in str(caller.seen("agent"))
    assert caller.seen("state")[-1]["state"] == "listening"
    await caller.says(ID)  # Typing always works, and gets its answer.
    assert caller.session.state.policy.verified
    assert await _in_the_noise(caller, ear, "") == loud.COME_CLOSER, "he understood something since, so he may say so again"
    await caller.hang_up()


@pytest.mark.parametrize("one, other, same", [
    ("Send 250 dollars.", "send two hundred and fifty dollars", True),
    ("My ID is CUST-1001, and the last four is 4412.", "C U S T one zero zero one, last four, four four one two", True),
    ("Send 15 dollars.", "Send 50 dollars.", False),
    ("Send 250 dollars.", "", False),
    ("Four four one two.", "4412", True),
    ("Four four one two.", "4 4 1 5", False),
    ("Send 2 thousand dollars.", "Send 2 hundred dollars.", False),
    ("Send a hundred and fifty dollars.", "Send fifty dollars.", False),
    ("Send $1.50.", "Send $150.", False),
    ("Send 5k.", "Send 5 dollars.", False),
    ("Send 5k.", "Send five thousand.", True),
    ("Send 250.", "Send 2 50.", False),
    ("My number is 44 12.", "My number is 4412.", True),
    ("Send 50 cents.", "Send 50.", False),
])
def test_the_same_numbers_may_be_written_differently(one, other, same):
    assert loud.same_numbers(one, other) is same


@pytest.mark.parametrize("text, whole", [("Yes, send it.", True), ("Yeah, go ahead.", True), ("Swap it.", True), ("Yeah.", False), ("Sure, do it.", False), ("Go ahead.", False)])
def test_a_whole_yes_says_what_to_do(text, whole):
    assert loud.whole_yes(text) is whole
