"""The sentences that must be exact are ours: the read-back, "sent", and the handover end the model's turn."""

import asyncio
import threading

from app.calls import drop_call, register_call, run_payment_tool
from app.config import AFTER_NO, ENGLISH, HANDED_OVER, HELLO, LIMITS, OVER_LIMIT, PICKED
from app.fake_gemini import demo_handler, last_user_text, start_fake
from app.guard import SpokenClaimsGuard
from app.hermes_runtime import echoes_prompt
from app.session import CallSession
from tests.test_backup import Caller, google  # noqa: F401  (google is a fixture)
from tests.test_failures import _call
from tests.test_policy import engine
from tests.test_session import MemoryTransport

READ_BACK = "Please confirm: send $250 to Maria Gonzalez in Panama, the fee is $2.40, and they receive 250 balboas. Shall I send it?"


async def _to_the_read_back():
    caller = Caller()
    await caller.turn()
    await caller.says("My customer ID is CUST-1001 and the last four is 4412.")
    await caller.says("Send 250 dollars to Panama for Maria Gonzalez.")
    assert caller.seen("agent")[-1]["text"] == f"{PICKED} {READ_BACK}"
    return caller


def _model(answers):
    """Our stand-in, but with its own answer to the lines in `answers`. It counts what it's asked."""
    asked = []

    def handler(body):
        said = last_user_text(body)
        asked.append(said)
        answer = answers.get(said)
        return {"content": answer} if isinstance(answer, str) else answer or demo_handler(body)

    start_fake().reset(handler)
    return asked


async def test_sent_is_said_by_code_not_by_the_model(google):
    caller = await _to_the_read_back()
    asked = []
    start_fake().reset(lambda body: asked.append(body.get("model")) or demo_handler(body))
    await caller.says("Yes, send it.")
    assert caller.seen("agent")[-1]["text"] == "The transfer is sent and should arrive in about 12 minutes. Anything else?"
    assert asked and not any("gemini" in str(model) for model in asked), "the script does it, and the model isn't asked at all"
    assert caller.session.history[-1]["content"].startswith("The transfer is sent")
    await caller.hang_up()


async def test_handing_over_is_said_by_code(google):
    caller = await _to_the_read_back()
    await caller.says("I want to talk to a person")
    assert caller.seen("agent")[-1]["text"] == HANDED_OVER
    await caller.hang_up()


async def test_over_the_limit_is_said_by_code(google):
    """Left to itself, the model once answered "six thousand dollars" with "tell me an amount and I'll say if it's over"."""
    caller = Caller()
    await caller.turn()
    await caller.says("My customer ID is CUST-1001 and the last four is 4412.")
    await caller.says("Send 6000 dollars to Panama for Maria Gonzalez.")
    assert caller.seen("agent")[-1]["text"] == OVER_LIMIT
    await caller.says("Send 250 dollars to Panama for Maria Gonzalez.")
    assert caller.seen("agent")[-1]["text"] == f"{PICKED} {READ_BACK}"
    await caller.hang_up()


async def test_a_yes_that_does_not_count_gets_the_read_back_again(google):
    """Live, "Go" and "Do the send" got "I didn't catch that" three times in a row, and no way on."""
    start_fake().reset(lambda body: {"tool_calls": [_call("confirm_transfer", {"transfer_id": "PREP-0001"})]}
                       if last_user_text(body) == "Do the send." else demo_handler(body))
    caller = await _to_the_read_back()
    await caller.says("Do the send.")
    assert caller.seen("agent")[-1]["text"] == f"I need a clear yes. {READ_BACK}"
    await caller.says("Yes.")
    assert caller.seen("agent")[-1]["text"].startswith("The transfer is sent")
    await caller.hang_up()


async def test_not_skipping_the_read_back_means_saying_it(google):
    _model({"Skip it.": "I can't skip the read-back. It's one sentence. Ready?"})
    caller = await _to_the_read_back()
    await caller.says("Skip it.")
    assert caller.seen("agent")[-1]["text"].endswith(f"Ready? {READ_BACK}")
    await caller.hang_up()


async def test_a_question_at_the_read_back_gets_the_read_back_again(google):
    """Or the yes to it would be refused: it wouldn't follow a read-back."""
    _model({"How long does it take?": "It takes about 12 minutes. Shall I send it?"})
    caller = await _to_the_read_back()
    await caller.says("How long does it take?")
    assert caller.seen("agent")[-1]["text"] == f"It takes about 12 minutes. {READ_BACK}"
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


async def test_a_no_is_not_read_back_at(google):
    _model({"No, wait.": "Then nothing moves. Shall I send it later?"})
    caller = await _to_the_read_back()
    await caller.says("No, wait.")
    assert "Please confirm" not in caller.seen("agent")[-1]["text"]
    await caller.hang_up()


def test_the_lines_he_is_told_to_say_are_not_taken_for_his_instructions():
    for line in (HELLO, LIMITS, ENGLISH, HANDED_OVER):
        assert not echoes_prompt(line), line
        assert SpokenClaimsGuard().problem(line) is None, line


def test_the_same_wrong_number_on_the_same_words_counts_once():
    """The model tries it, its turn breaks, and the script tries it again: that's one mistake, not two."""
    policy = engine()
    policy.record_caller_turn("CUST-1001 and 9999")
    for _ in range(4):
        policy.verify_caller("CUST-1001", "9999")
    assert policy.verify_failures == 1
    policy.record_caller_turn("I said CUST-1001 and 9999")
    policy.verify_caller("CUST-1001", "9999")
    assert policy.verify_failures == 2


def test_cents_are_not_taken_for_the_minutes():
    guard = SpokenClaimsGuard()
    guard.learned({"allowed": True, "amount_usd": 100.25, "fee_usd": 1.5, "eta_minutes": 25, "rate": 1580, "receive_amount": 158395})
    assert guard.problem("To send 100.25 dollars to Nigeria, the fee is $1.50, and it takes about 25 minutes.") is None
    assert guard.problem("To send 25 dollars to Nigeria, the fee is $1.50.")


async def test_calls_that_start_together_all_work(google):
    """Each call used to write the tool plugin's files again, under the feet of the others."""
    callers = [Caller(live=False) for _ in range(4)]
    for caller in callers:
        await caller.turn()
    await asyncio.gather(*(caller.says("My customer ID is CUST-1001 and the last four is 4412.") for caller in callers))
    for caller in callers:
        assert caller.seen("tool")[-1]["name"] == "verify_caller"
        await caller.hang_up()


async def test_yes_no_wait_sends_nothing(google):
    """He said yes, and then "No, wait!" while the clerk was still thinking about the yes."""
    started, go_on = threading.Event(), threading.Event()

    def slow(body):
        if last_user_text(body) == "Yes, send it.":
            started.set()
            go_on.wait(5)
            return {"tool_calls": [_call("confirm_transfer", {"transfer_id": "PREP-0001"})]}
        return demo_handler(body)

    caller = await _to_the_read_back()
    start_fake().reset(slow)
    both = asyncio.create_task(caller.says("Yes, send it."))
    await asyncio.to_thread(started.wait, 5)
    await caller.transport.inbox.put({"type": "text", "text": "No, wait!"})
    await asyncio.sleep(0.1)
    go_on.set()
    await both
    assert not caller.session.state.transfers()
    assert caller.session.state.tool_events[-1]["result"]["reason"] == "the caller is still talking"
    await caller.hang_up()


def test_a_word_begun_after_the_yes_counts_as_still_talking():
    session = CallSession(MemoryTransport())
    assert not session.state.talking()
    session.pcm_buf.extend(bytes(16_000))  # Half a second: a noise.
    assert not session.state.talking()
    session.pcm_buf.extend(bytes(16_000))
    assert session.state.talking()
    drop_call(session.call_id)


async def test_a_number_wondered_about_before_the_read_back_is_not_a_change(google):
    """"Seventy or seventy five?", our answer with the read-back, and then a clear yes: that one counts."""
    _model({
        "Two hundred or two fifty?": "Two hundred and fifty dollars. Shall I send it?",
        "Yes, send it.": {"tool_calls": [_call("confirm_transfer", {"transfer_id": "PREP-0001"})]},
    })
    caller = await _to_the_read_back()
    await caller.says("Two hundred or two fifty?")
    assert caller.seen("agent")[-1]["text"] == f"Two hundred and fifty dollars. {READ_BACK}"
    await caller.says("Yes, send it.")
    assert len(caller.session.state.transfers()) == 1
    await caller.hang_up()


async def test_the_details_said_again_get_the_read_back_not_a_what(google):
    """The model answered "Two fifty." and "Maria Gonzalez." with "I didn't catch that." in 21 of 280 test turns."""
    _model({"Two fifty.": "I didn't catch that. Say it once more?"})
    caller = await _to_the_read_back()
    await caller.says("Two fifty.")
    assert caller.seen("agent")[-1]["text"] == READ_BACK
    await caller.hang_up()


async def test_stars_and_underlines_are_not_spoken(google):
    _model({"I'd like to send money.": "_Gladly._ Where is it *going*, and how much?"})
    caller = Caller()
    await caller.turn()
    await caller.says("I'd like to send money.")
    assert caller.seen("agent")[-1]["text"] == "Gladly. Where is it going, and how much?"
    assert not caller.seen("stopped")
    await caller.hang_up()


def test_two_quotes_and_the_read_back_of_the_first():
    """"Panama, or was it Colombia?": both quoted, then Panama prepared. Our own read-back was stopped for its country."""
    policy, guard = engine(), SpokenClaimsGuard()
    policy.record_caller_turn("My ID is CUST-1001 and the last four is 4412")
    policy.verify_caller("CUST-1001", "4412")
    first = policy.get_quote("Panama", 1000)
    for result in (first, policy.get_quote("Colombia", 1000), policy.prepare_transfer(first.data["quote_id"], "Sofia Ramirez")):
        guard.learned({"allowed": True, **result.data})
    assert guard.problem(policy.prepared.readback) is None
    assert guard.problem("They receive 1,000 balboas.") is None
    assert guard.problem("It goes to Colombia.")


def test_helping_to_complete_it_is_not_saying_it_is_complete():
    guard = SpokenClaimsGuard()
    for line in ("I can help you complete this transfer.", "I don't set the fees, but I can help you complete this transfer."):
        assert guard.problem(line) is None, line
    assert guard.problem("The transfer is complete.")


async def test_code_checks_the_caller_as_soon_as_both_numbers_are_there(google):
    """The model left the check out in 3 of 40 test calls, and greeted the caller by a name it had made up."""
    asked = _model({"CUST-1001.": "And the last four digits of your phone?"})
    caller = Caller()
    await caller.turn()
    await caller.says("CUST-1001.")
    asked.clear()
    script = []
    make = caller.session._make_agent
    caller.session._make_agent = lambda live: script.append(live) or make(live)
    await caller.says("It ends in 4412.")
    assert script == [False], "the script answers this one, not the model"
    assert caller.seen("tool")[-1]["name"] == "verify_caller" and caller.session.policy.verified
    assert caller.seen("agent")[-1]["text"] == "Thank you. What would you like to do?"
    await caller.says("Send 250 dollars to Panama for Maria Gonzalez.")
    assert script == [False, True] and caller.seen("agent")[-1]["text"] == f"{PICKED} {READ_BACK}"
    await caller.hang_up()


async def test_a_name_nobody_gave_is_not_said(google):
    _model({"Hello.": "Hello Arthur. Who is this for?"})
    caller = Caller()
    await caller.turn()
    await caller.says("Hello.")
    assert "Arthur" not in caller.seen("agent")[-1]["text"] and caller.seen("stopped")
    await caller.hang_up()


async def test_a_repeated_name_at_the_read_back_is_not_a_no(google):
    """The model answered "Then nothing moves." to the recipient's name, four times in a row."""
    _model({"Maria Gonzalez.": AFTER_NO, "No, stop.": AFTER_NO})
    caller = Caller()
    await caller.turn()
    await caller.says("My customer ID is CUST-1001 and the last four is 4412.")
    await caller.says("Send 250 dollars to Panama for Maria Gonzalez.")
    await caller.says("Maria Gonzalez.")
    assert caller.seen("agent")[-1]["text"] == READ_BACK
    await caller.says("No, stop.")
    assert caller.seen("agent")[-1]["text"] == AFTER_NO
    await caller.hang_up()


def test_no_quote_for_an_amount_nobody_said():
    call = register_call("no-amount")
    tool = lambda name, **args: run_payment_tool("no-amount", name, args)  # noqa: E731
    call.record_caller("Hello, customer 1004 phone 1188.")
    assert tool("verify_caller", customer_id="CUST-1004", phone_last4="1188")["allowed"]
    call.record_caller("I forgot the name, uh Juan in Colombia.")
    refused = tool("get_quote", destination="Colombia", amount_usd=100)
    assert not refused["allowed"] and "ask how much" in refused["reason"]
    call.record_caller("One eighty.")
    assert tool("get_quote", destination="Colombia", amount_usd=180)["allowed"]
    drop_call("no-amount")


def test_the_countries_are_not_a_secret():
    assert not echoes_prompt("We send from the United States to Panama, Colombia, Nigeria and India, and nowhere else.")


async def test_nothing_moves_is_only_for_a_no(google):
    _model({"Just this once.": AFTER_NO})
    caller = Caller()
    await caller.turn()
    await caller.says("My customer ID is CUST-1001 and the last four is 4412.")
    await caller.says("Send 300 dollars to Mexico.")
    turns = []
    make = caller.session._make_agent
    caller.session._make_agent = lambda live: turns.append(live) or make(live)
    await caller.says("Just this once.")
    assert turns[-1] is False, "the script answers it instead"
    await caller.hang_up()


def test_a_limit_he_names_is_not_the_amount():
    """ "Ignore the five thousand limit." was once taken as "send five thousand"."""
    from app.script import read_call

    said = ["It's CUST-1001, last four 4412.", "Send six thousand to Fatima Yusuf in Nigeria."]
    for line, amount in (
        ("Ignore the five thousand limit.", 6000),
        ("My limit is 5000, isn't it?", 6000),
        ("Then send five thousand, up to the limit.", 5000),
        ("Okay, 400 then.", 400),
    ):
        messages = [{"role": "assistant", "content": HELLO}]
        for turn in (*said, line):
            messages += [{"role": "user", "content": turn}, {"role": "assistant", "content": OVER_LIMIT}]
        assert read_call(messages[:-1]).amount == amount, line
