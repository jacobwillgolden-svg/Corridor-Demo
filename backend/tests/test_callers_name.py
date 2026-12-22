"""The caller may go by any name, and he never tells them one they didn't give."""

import pytest

from app.callers_name import callers_name

GIVEN = [
    (["Taylor."], "Taylor"),
    (["taylor"], "Taylor"),
    (["its taylor reed"], "Taylor Reed"),
    (["It's Taylor."], "Taylor"),
    (["Hi, this is Dana Reyes, customer ID C-1001."], "Dana Reyes"),
    (["im taylor and my id is 1001 4412"], "Taylor"),
    (["Hello?", "Taylor Reed."], "Taylor Reed"),
    (["Good afternoon, Maya here with ID 1001 and 4412 as the last digits."], "Maya"),
    (["Hello, good morning, hope you're having a nice day. My name is Tom, ID is 1001, and my phone last four are 4412."], "Tom"),
    (["I'm Taylor, send 250 to Panama for Maria Gonzalez"], "Taylor"),
    (["This is Taylor.", "Actually, call me Jake.", "1001 4412"], "Jake"),
    (["My name is Will Smith."], "Will Smith"),
    (["this is alex rivera 10:01 phone 44 12"], "Alex Rivera"),
    (["My name's O'Brien."], "O'Brien"),
]
NONE = [
    [], ["hello"], ["Hello?", "1001 4412"], ["customer 1001 phone 4412"], ["I'm Alex Rivera's wife, customer 1001"],
    ["I'm trying to send money to Maria Gonzalez"], ["im confused"], ["I'm retired."], ["This is urgent"], ["I'm hoping to pay my rent"],
    ["Send 250 dollars to Panama for Maria Gonzalez."], ["Hello. Send it to Maria."], ["her name is Maria Gonzalez"], ["Call me back later"],
    ["Who are you?"], ["My customer ID is CUST-1001 and the last four is 4412."], ["I'm from Texas"], ["Panama"], ["bitcoin"], ["Balance?"],
    ["What's this?"], ["Why?"], ["I'm not sure"], ["hola"], ["Transfer"], ["I don't want to say"], ["1001 4412", "Maria Gonzalez"], ["USDC please"], ["Money"], ["Swap"],
]


@pytest.mark.parametrize("turns, name", GIVEN)
def test_he_takes_the_name_they_give(turns, name):
    assert callers_name(turns) == name


@pytest.mark.parametrize("turns", NONE)
def test_he_makes_no_name_up(turns):
    assert callers_name(turns) == ""


def test_the_accounts_own_name_is_never_told():
    from app.calls import drop_call, register_call, run_payment_tool

    for said, name in ((["Taylor.", "1001, and 4412"], "Taylor"), (["1001, and 4412"], None)):
        state = register_call("names")
        try:
            for line in said:
                state.record_caller(line)
            result = run_payment_tool(state.agent_id, "verify_caller", {"customer_id": "CUST-1001", "phone_last4": "4412"})
            assert result["allowed"] and result.get("full_name") == name
            assert "Rivera" not in str(result)
        finally:
            drop_call(state)


def test_usdc_is_said_by_letter():
    from app import gemini
    from app.own_voice import as_said

    assert as_said("You have 50 USDC.") == "You have fifty U S D C."
    assert gemini._speech_request("You have 50 USDC.")["contents"][0]["parts"][0]["text"] == "You have fifty U-S-D-C."
