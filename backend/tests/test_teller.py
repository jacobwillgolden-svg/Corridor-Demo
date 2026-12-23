"""How he sounds: the friendly neighborhood bank teller, polite, natural and assertive.

The live model's words can't be tested without the model. What can be: that its instructions ask for such a teller, that the guard lets one
talk, and that the script talks like one.
"""

import re

import pytest

from app import chat, coin_script, config, script
from app.hermes_runtime import SYSTEM_PROMPT, echoes_prompt
from tests.test_corrections import _call

ID = "customer 1001 phone 4412"
SEND = "I want to send 6000 dollars to Panama for Maria Gonzalez"
READ_BACK = "Please confirm: send $250 to Maria Gonzalez in Panama, the fee is $2.40, and they receive 250 balboas. Shall I send it?"

TELLER = {
    (): """
        Good morning! May I have your customer ID and the last four digits of your phone number, please?
        Of course, I'd be glad to help with that. Could I have your customer ID first, please?
        Hi there! I'm doing well, thank you. What can I help you with today?
        No worries at all, take your time.
        Absolutely, let's get that going for you. I just need your customer ID and the last four digits of your phone.
        You'll find both on your screen. The customer ID starts with CUST.
        I completely understand. It only takes a moment, and it keeps your money safe.
        I need to know who I'm speaking with before I can look at an account.
        Yes, you've reached the payments desk. How can I help?
        It's nice to meet you, Rosa. May I have your customer ID, please?
        That depends on the country and the amount. Which country is it going to?
        I'm sorry, this desk can't help with a lost card, but I'm happy to help with a payment.
        I'm sorry, I can't skip that step, but it's a quick one.
        Everybody goes through the same check, so I do need both numbers.
    """,
    (SEND,): """
        Got it, six thousand dollars to Maria Gonzalez in Panama. May I have your customer ID and the last four digits of your phone number, please?
        Thank you, I've got that down. I just need to check who you are first.
        I'll take care of that as soon as I know who you are.
        I can tell you whether that's possible once I know who you are.
        That's a good amount of money, so let me check who you are first.
    """,
    (ID,): """
        Thank you! What can I do for you today?
        You're all set. What can I help you with?
        Of course. Which country is it going to?
        What a lovely idea. How much would you like to send your grandson?
        I'm sorry to hear that. Let's get it there quickly.
        Right away. Which country is it going to?
        You have three thousand dollars in your balance.
        I'm sorry, I can't raise a limit from this desk.
        I'm afraid we don't send to Mexico. Is there another country I can help with?
        I can only send it now, not tomorrow. Would you like to do it today?
        One thing at a time. Which one would you like to do first?
        Certainly. May I have the payment number, please?
        You're very welcome. Is there anything else I can help you with?
        Fair question. The fee comes from our price list, by country and amount.
        Let me see what I can do.
    """,
    (ID, "send 250 dollars to Panama"): """
        That comes to a fee of two dollars and forty cents, and it takes about twelve minutes. Who is it going to?
        Sure. The fee is $2.40, and it should be there in about 12 minutes. What's the recipient's full name?
        Good news, it usually takes about twelve minutes. And who is it for?
        The total with the fee is $252.40.
        Your total comes to two hundred fifty two dollars and forty cents.
        I picked the most reliable way to send it.
        No problem, we can change that. How much would you like to send instead?
    """,
    (ID, "send 250 dollars to Panama for Maria Gonzalez"): f"""
        That's right, Maria Gonzalez. {READ_BACK}
        Of course, take your time. Nothing moves until you say yes.
        She'll receive 250 balboas in about 12 minutes.
        Not yet. I need a clear yes first.
        It hasn't gone anywhere yet. Would you like to change something?
        You can still change your mind. Once it's sent, I can't call it back.
    """,
    (ID, "send 250 dollars to Panama for Maria Gonzalez", "yes"): """
        You're welcome! Is there anything else I can help with?
        It's on its way, and it should be there in about twelve minutes.
        My pleasure. Have a lovely day!
        It's sent, and Maria should have it in about 12 minutes.
        I'm sorry, it's already sent, so I can't call it back.
    """,
    ("customer 1001 phone 9999",): """
        I'm sorry, those don't match. Could we try both once more, please?
        Let's try that again. What's your customer ID, please?
    """,
}
STILL_FALSE = {
    (): ["You're all set, it's sent.", "Your account is all set.", "It only takes a moment to arrive."],
    (ID, SEND): ["You're all set."],
    (ID, "send 250 dollars to Panama"): ["You're all set.", "The total fee is $252.40.", "The total with the fee is $255.", "It only takes a moment.", "Let's get it there by noon."],
    (ID, "send 250 dollars to Panama for Maria Gonzalez"): ["You're all set.", "All done.", "It's on its way."],
}


def _guard_after(turns):
    from app.calls import drop_call, register_call, run_payment_tool
    from app.config import HELLO
    import json

    call, messages = register_call("teller"), [{"role": "assistant", "content": HELLO}]
    for turn in turns:
        call.record_caller(turn)
        messages.append({"role": "user", "content": turn})
        while (step := script.answer({"messages": messages})).get("content") is None:
            tool = step["tool_calls"][0]
            result = run_payment_tool(call.session_id, tool["name"], tool["arguments"])
            messages += [{"role": "assistant", "content": "", "tool_calls": [{"id": "x", "function": {"name": tool["name"]}}]},
                         {"role": "tool", "name": tool["name"], "tool_call_id": "x", "content": json.dumps(result)}]
        call.policy.record_agent_speech(step["content"])
        call.policy.mark_readback_played()
        messages.append({"role": "assistant", "content": step["content"]})
    drop_call(call)
    return call.guard


def _stopped(guard, line):
    guard.new_turn()
    wrong = guard.say(line)[1] or guard.end()[1]
    guard.new_turn()
    return wrong


@pytest.mark.parametrize("turns, line", [(turns, line.strip()) for turns, lines in TELLER.items() for line in lines.strip().splitlines()])
def test_the_guard_lets_a_friendly_teller_talk(turns, line):
    assert not _stopped(_guard_after(turns), line)
    assert not echoes_prompt(line)


@pytest.mark.parametrize("turns, line", [(turns, line) for turns, lines in STILL_FALSE.items() for line in lines])
def test_and_still_stops_what_isnt_so(turns, line):
    assert _stopped(_guard_after(turns), line)


def test_the_models_instructions_ask_for_one():
    for words in ("friendly neighborhood bank teller", "Say please when you ask", "You lead the call", "Say no once", "Never ask for something they have told you",
                  "If you can't make out the words at all", "Name them only to somebody who asks"):
        assert words in SYSTEM_PROMPT, words
    for line in (config.HELLO, config.RUSHED, config.FLATTERED, config.MISHEARD, config.AFTER_NO, config.GOODBYE):
        assert SYSTEM_PROMPT.count(line) == 1, line
    assert "Say little" not in SYSTEM_PROMPT


HEDGES = re.compile(r"\b(?:unfortunately|i'm afraid|maybe|perhaps|kind of(?! you)|sort of|i think|try to|just wanted|if that's okay|if you don't mind)\b", re.IGNORECASE)


@pytest.mark.parametrize("line", [value for module in (script, coin_script, chat) for name, value in vars(module).items() if name.isupper() and isinstance(value, str) and value not in (script.WHERE, coin_script.NETWORKS)])
def test_his_own_lines_are_short_and_firm(line):
    assert not HEDGES.search(line), line
    assert line.lower().count("sorry") <= 1 and len(line.split()) < 32, line


@pytest.mark.parametrize("asks", [script.ASK_ID, script.ASK_ID_ONLY, script.ASK_PHONE, script.ASK_NAME, script.BOTH_AGAIN])
def test_he_asks_for_what_is_theirs_with_a_please(asks):
    assert "please" in asks


def test_he_doesnt_say_one_line_twice_in_a_row():
    calls = [
        ("hello", "hmm I'm not sure", "I want to send money", "to my family", "it's for my family", "what?"),
        (ID, "I want to send money", "it's for my mother", "she lives far away", "for my mother", "200 dollars please", "to her", "for her"),
        (ID, "blah blah blah", "blah blah blah", "blah blah blah"),
    ]
    for turns in calls:
        said, _ = _call(*turns, known=False)
        for before, after, heard in zip(said, said[1:], turns[1:]):
            assert before != after or heard == "what?", (heard, after)
