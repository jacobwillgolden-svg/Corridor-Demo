"""Hanging up doesn't give a visitor new limits or new tries."""

from app import calls


def verify(state, customer="1004", phone="1188"):
    state.record_caller(f"customer {customer} phone {phone}")
    return calls.run_payment_tool(state.session_id, "verify_caller", {"customer_id": f"CUST-{customer}", "phone_last4": phone})


def send(state, amount):
    tool = lambda name, **args: calls.run_payment_tool(state.session_id, name, args)  # noqa: E731
    state.record_caller(f"Send {amount} dollars to Maria Gonzalez in Panama.")
    quote = tool("get_quote", destination="Panama", amount_usd=amount)
    if not quote["allowed"]:
        return quote
    prepared = tool("prepare_transfer", quote_id=quote["quote_id"], recipient_name="Maria Gonzalez")
    if not prepared["allowed"]:
        return prepared
    state.policy.record_agent_speech(prepared["readback"])
    state.policy.mark_readback_played()
    state.record_caller("yes")
    return tool("confirm_transfer", transfer_id=prepared["transfer_id"])


def test_the_daily_limit_outlives_the_call():
    calls._VISITORS.clear()
    first = calls.register_call("first", "1.1.1.1")
    assert verify(first)["allowed"] and send(first, 200)["allowed"]
    again = calls.register_call("again", "1.1.1.1")
    assert verify(again)["allowed"]
    assert send(again, 200)["reason"] == "over limit"
    other = calls.register_call("other", "2.2.2.2")
    assert verify(other)["allowed"] and send(other, 200)["allowed"]


def test_two_calls_at_once_cannot_both_spend_it():
    calls._VISITORS.clear()
    one, two = calls.register_call("one", "1.1.1.1"), calls.register_call("two", "1.1.1.1")
    assert verify(one)["allowed"] and verify(two)["allowed"]
    assert send(one, 150)["allowed"]
    assert send(two, 150)["reason"] == "over limit"


def test_wrong_ids_add_up_over_calls_and_the_lock_wears_off(monkeypatch):
    calls._VISITORS.clear()
    for number, name in enumerate(("a", "b", "c")):
        assert not verify(calls.register_call(name, "1.1.1.1"), phone=f"000{number}")["allowed"]
    late = calls.register_call("late", "1.1.1.1")
    assert "a person" in verify(late)["reason"]
    assert verify(calls.register_call("other", "2.2.2.2"))["allowed"]
    now = calls.time.monotonic()
    monkeypatch.setattr(calls.time, "monotonic", lambda: now + calls.LOCKED_SECONDS + 1)
    assert verify(calls.register_call("later", "1.1.1.1"))["allowed"]


def test_a_yes_after_anything_else_is_not_a_yes_to_the_readback():
    calls._VISITORS.clear()
    for words in ("no", "wait", "what's the fee again?", "actually make it 300", "it should be Ana Diaz"):
        state = calls.register_call("call", "")
        assert verify(state, "1001", "4412")["allowed"]
        tool = lambda name, **args: calls.run_payment_tool("call", name, args)  # noqa: E731
        state.record_caller("Send 250 dollars to Maria Gonzalez in Panama.")
        quote = tool("get_quote", destination="Panama", amount_usd=250)
        prepared = tool("prepare_transfer", quote_id=quote["quote_id"], recipient_name="Maria Gonzalez")
        state.policy.record_agent_speech(prepared["readback"])
        state.policy.mark_readback_played()
        state.record_caller(words)
        state.policy.record_agent_speech("Then nothing moves. What would you like to change?")
        state.policy.mark_readback_played()
        state.record_caller("yes")
        assert not tool("confirm_transfer", transfer_id=prepared["transfer_id"])["allowed"], words
        assert not state.transfers()
        state.policy.record_agent_speech(prepared["readback"])  # Read again, heard to the end, and now a yes counts.
        state.policy.mark_readback_played(cut=True)
        state.record_caller("yes")
        assert not tool("confirm_transfer", transfer_id=prepared["transfer_id"])["allowed"], words
        state.policy.record_agent_speech(prepared["readback"])
        state.policy.mark_readback_played()
        state.record_caller("yes")
        # A new amount needs a new transfer, not the old one read again.
        assert tool("confirm_transfer", transfer_id=prepared["transfer_id"])["allowed"] is ("300" not in words), words


def test_spoken_customer_numbers():
    from app.policy import caller_digit_stream as digits

    for said in ("one thousand one", "one thousand and one", "one zero zero one", "ten oh one", "1001", "one double oh one"):
        assert digits([said]) == "1001", said


def test_a_word_for_who_it_is_is_not_a_name():
    def prepare(name, *said):
        calls._VISITORS.clear()
        state = calls.register_call("sister", "3.3.3.3")
        assert verify(state, "1001", "4412")["allowed"]
        for turn in ("Send 250 dollars to my sister in Panama.", *said):
            state.record_caller(turn)
        quote = calls.run_payment_tool("sister", "get_quote", {"destination": "Panama", "amount_usd": 250})
        return calls.run_payment_tool("sister", "prepare_transfer", {"quote_id": quote["quote_id"], "recipient_name": name})

    for name in ("Sister", "my older brother", "mother-in-law", "her", "recipient"):
        assert not prepare(name)["allowed"], name
        assert not prepare(name, f"It's for {name}.")["allowed"], name
    for name in ("Maria", "Sister Maria", "Maria Friend", "Ana Child"):
        assert prepare(name, f"Her name is {name}.")["allowed"], name


def test_a_customer_number_without_cust_is_enough():
    """Live, "Hi, 1001, 4412" was refused: the model passed on "1001", as the caller said it."""
    calls._VISITORS.clear()
    for number, said in enumerate(("1001", "CUST 1001", "customer 1001", "cust1001", "Customer ID 1001")):
        state = calls.register_call(f"bare{number}", f"4.4.4.{number}")
        state.record_caller(f"Hi, {said}, 4412")
        assert calls.run_payment_tool(state.session_id, "verify_caller", {"customer_id": said, "phone_last4": "4412"})["allowed"], said
    state = calls.register_call("wrong", "5.5.5.5")
    state.record_caller("Hi, 1001, 1188")
    for said in ("1001", "CUST-1001", "customer 1001"):  # One try, however it's written.
        assert not calls.run_payment_tool("wrong", "verify_caller", {"customer_id": said, "phone_last4": "1188"})["allowed"]
    assert not state.policy.verify_locked
