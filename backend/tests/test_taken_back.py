"""What still counts after the caller takes something back, and what he makes of it. From two reviews of the change."""

import pytest

from app.calls import NO_DESTINATION, drop_call, register_call, run_payment_tool
from app.config import AFTER_NO, ENGLISH, HANDED_OVER
from app.script import ASK_AMOUNT, ASK_ID, ASK_PHONE, ASK_PHONE_AGAIN, ASK_WHERE, CANCELLED, NO_DOMESTIC, SENT_ALREADY
from app.session import SENT_BUT_LATE
from tests.test_backup import Caller, google  # noqa: F401  (google is a fixture)
from tests.test_changed_requests import PANAMA, TO_MARIA, USDT
from tests.test_corrections import _call
from tests.test_endings import _model, _to_the_read_back

NOT_THERE = "we don't send to"


@pytest.mark.parametrize("turns, line", [
    # The change is in the next read-back, whatever it's of.
    (("Buy 100 dollars of bitcoin", "that's wrong", "200"), "swap $200 for 0.002 bitcoin"),
    ((USDT, "that's wrong", "80"), "send 80 USDT"),
    ((PANAMA, "Scratch that, make it 20"), "send $20 to Maria Gonzalez in Panama"),
    ((PANAMA, "Scratch that, make it Colombia"), "send $50 to Maria Gonzalez in Colombia"),
    ((PANAMA, "Forget that, send it to Colombia"), "send $50 to Maria Gonzalez in Colombia"),
    ((PANAMA, "I changed my mind, make it 80"), "send $80 to Maria Gonzalez in Panama"),
    ((PANAMA, "No, don't start over, just make it 80"), "send $80 to Maria Gonzalez in Panama"),
    ((f"{PANAMA}, scratch that, 80 dollars",), "send $80 to Maria Gonzalez in Panama"),
    ((PANAMA, "change the country from Panama to Colombia"), "send $50 to Maria Gonzalez in Colombia"),
    (("Send 50 dollars, no 60, to Maria Gonzalez in Panama",), "send $60 to Maria Gonzalez in Panama"),
    (("Send 50 dollars to Maria Gonzalez, I mean Juan Perez, in Panama",), "send $50 to Juan Perez in Panama"),
    # Nothing is taken back.
    ((PANAMA, "Do I have to start over?"), TO_MARIA),
    ((PANAMA, "Don't forget that she's in Panama"), TO_MARIA),
    ((PANAMA, "No that's right, send it"), TO_MARIA),
    ((PANAMA, "nothing's wrong, send it"), TO_MARIA),
    ((PANAMA, "What's wrong?"), TO_MARIA),
    ((PANAMA, "That's Panama, no?"), TO_MARIA),
    ((PANAMA, "I don't want crypto"), TO_MARIA),
    ((PANAMA, "My dad is in Florida and he asked me to send it"), TO_MARIA),
    (("Send 50 dollars to Panama", "customer 1001 phone 4412", "Maria Gonzalez"), TO_MARIA),
    (("Send 50 dollars to Kenya Moore", "Canada"), "send $50 to Kenya Moore in Canada"),
    (("Send 50 dollars to Mexico City", "Panama then"), "Who is it going to?"),
    ((PANAMA, "that's wrong", "Jordan Smith"), "send $50 to Jordan Smith in Panama"),
    (("Send 200 to Panama, ID 10 01",), "To send 200 dollars to Panama"),
    # Called off.
    ((PANAMA, "I changed my mind, don't send it"), CANCELLED),
    # Dollars in the place of coins, or only an amount.
    ((USDT, "actually in dollars", "Panama"), TO_MARIA),
    ((USDT, "she wants cash", "Panama"), TO_MARIA),
    ((USDT, "I don't want crypto, I want dollars", "Panama"), TO_MARIA),
    ((USDT, "I meant dollars", "Panama"), TO_MARIA),
    (("50 USDT, no, dollars", "Panama", "Maria Gonzalez"), TO_MARIA),
    (("I have bitcoin but I want to send 50 dollars to Maria Gonzalez in Panama",), TO_MARIA),
    ((USDT, "go ahead and send the 50 dollars"), "send 50 USDT"),
    ((USDT, "Can I also send dollars?"), "send 50 USDT"),
    ((USDT, "Make it 60 dollars instead"), "send 60 USDT"),
    (("Swap 100 USDC for bitcoin", "200 dollars instead"), "swap 200 USDC for 0.002 bitcoin"),
    (("Buy 100 dollars of bitcoin", "make it 60 dollars instead"), "swap $60 for 0.0006 bitcoin"),
    # Places we don't send to.
    ((PANAMA, "Make it Mexico"), f"{NOT_THERE} Mexico."),
    ((PANAMA, "Make it Mexico", "okay"), ASK_WHERE),
    ((f"{PANAMA}, no, 60",), "send $60 to Maria Gonzalez in Panama"),
    (("Send 50 dollars to Costa Rica",), f"{NOT_THERE} Costa Rica."),
    (("Send 50 dollars to New Zealand",), f"{NOT_THERE} New Zealand."),
    (("Send 50 dollars to Dallas Texas",), NO_DOMESTIC),
    (("Send 50 dollars", "Miami"), NO_DOMESTIC),
    (("Send 50 dollars to Georgia", "I mean the state, not the country"), NO_DOMESTIC),
    # People.
    (("Send 50 dollars to Panama", "Sarah Wales"), "send $50 to Sarah Wales in Panama"),
    (("Send 50 dollars to Panama", "israel lopez"), "send $50 to Israel Lopez in Panama"),
    (("I want to send money to someone in India",), ASK_AMOUNT),
    (("I want to talk to someone",), HANDED_OVER),
    # The next one.
    ((PANAMA, "yes", "Send another 20 dollars to Juan Perez"), ASK_WHERE),
    ((PANAMA, "yes", "Send 20 to Juan Perez, same country"), "send $20 to Juan Perez in Panama"),
    ((PANAMA, "yes", "the same for Juan Perez"), "send $50 to Juan Perez in Panama"),
    (("Send 50 dollars to Panama or Colombia", "the first one"), "To send 50 dollars to Panama"),
])
def test_he_goes_on_with_what_still_holds(turns, line):
    said, sent = _call(*turns)
    assert line in said[-1]
    assert len(sent) == turns.count("yes")


@pytest.mark.parametrize("turns, line", [
    (("Hi, this is Georgia",), ASK_ID),
    (("Send money to Panama", "1500 dollars", "customer 1001 phone 4412"), "To send 1,500 dollars to Panama"),
    (("1002", "no wait, 1001"), ASK_PHONE_AGAIN),
    (("1002", "no wait, 1001", "4412"), "Thank you."),
])
def test_before_the_id(turns, line):
    said, _ = _call(*turns, known=False)
    assert line in said[-1]


class Gate:
    """The tools, called by a model that doesn't listen."""

    def __init__(self, state):
        self.state, self.last = state, {}

    def says(self, *turns):
        for turn in turns:
            self.state.record_caller(turn)

    def tool(self, name, **arguments):
        self.last = run_payment_tool(self.state.agent_id, name, arguments)
        return self.last

    def dollars(self, destination, amount):
        return self.tool("get_quote", kind="send_dollars", destination=destination, amount_usd=amount)

    def reads_back(self, name=""):
        ready = self.tool("prepare_transfer", quote_id=self.last["quote_id"], **({"recipient_name": name} if name else {}))
        assert ready["allowed"], ready
        self.state.policy.record_agent_speech(ready["readback"])
        self.state.policy.mark_readback_played()

    def confirms(self):
        return self.tool("confirm_transfer", transfer_id=self.last["transfer_id"])["allowed"]


@pytest.fixture
def gate():
    state = register_call("taken-back")
    try:
        gate = Gate(state)
        gate.says("customer 1001 phone 4412")
        assert gate.tool("verify_caller", customer_id="1001", phone_last4="4412")["allowed"]
        yield gate
    finally:
        drop_call(state)


@pytest.mark.parametrize("since", [
    ("That's wrong", "80 dollars"), ("That's wrong", "to Juan Perez"), ("I changed my mind", "80 dollars"), ("Not Panama", "to Panama, but 80 dollars"),
    ("Start over", "80 dollars to Maria Gonzalez in Panama"),
])
def test_the_old_transfer_is_not_sent_after_a_change(gate, since):
    """A yes to the old amount, read back once more by a model that missed the change, moves nothing."""
    gate.says(PANAMA)
    gate.dollars("Panama", 50)
    gate.reads_back("Maria Gonzalez")
    gate.says(*since)
    assert gate.dollars("Panama", 50)["allowed"]
    gate.reads_back("Maria Gonzalez")
    gate.says("yes")
    assert not gate.confirms()
    assert not gate.state.transfers()


def test_the_old_amount_is_not_sent_to_somebody_else_either(gate):
    gate.says(PANAMA)
    gate.dollars("Panama", 50)
    gate.reads_back("Maria Gonzalez")
    gate.says("That's wrong", "80 dollars to Juan Perez")
    gate.dollars("Panama", 50)
    gate.reads_back("Juan Perez")
    gate.says("yes")
    assert not gate.confirms()


@pytest.mark.parametrize("kind, coin, first", [("send_coin", "USDT", USDT), ("buy_coin", "BTC", "Buy 50 dollars of bitcoin")])
def test_the_old_coins_are_not_sent_after_a_change(gate, kind, coin, first):
    def quoted():
        gate.tool("get_quote", kind=kind, coin=coin, amount_usd=50)
        gate.reads_back("Maria Gonzalez" if kind == "send_coin" else "")

    gate.says(first)
    quoted()
    gate.says("That's wrong", "80 dollars")
    quoted()
    gate.says("yes")
    assert not gate.confirms()


@pytest.mark.parametrize("since, amount, to", [
    (("That's wrong", "80 dollars"), 80, "Maria Gonzalez"), (("That's wrong", "It's for Juan Perez"), 50, "Juan Perez"),
    (("That's wrong", "No, it's fine"), 50, "Maria Gonzalez"), (("Make it 80", "No, 50 dollars"), 50, "Maria Gonzalez"),
])
def test_the_change_itself_goes_through(gate, since, amount, to):
    gate.says(PANAMA)
    gate.dollars("Panama", 50)
    gate.reads_back("Maria Gonzalez")
    gate.says(*since)
    gate.dollars("Panama", amount)
    gate.reads_back(to)
    gate.says("yes")
    assert gate.confirms()


@pytest.fixture
def sent(gate):
    gate.says(PANAMA)
    gate.dollars("Panama", 50)
    gate.reads_back("Maria Gonzalez")
    gate.says("yes")
    assert gate.confirms()
    return gate


@pytest.mark.parametrize("turn, borrows", [
    ("The same again", True), ("Send her another fifty dollars", True), ("Another 20 dollars to Maria", True), ("20 dollars, same country", True), ("The same for Juan Perez", True),
    ("Send another 20 dollars to Juan Perez", False), ("send another 20 dollars to juan perez", False), ("Another 20 dollars to my sister", False),
    ("Is it there yet?", False), ("Did you send it there?", False), ("How long does it take to get there?", False),
])
def test_the_last_country_only_for_the_same_again(sent, turn, borrows):
    sent.says(turn, "20 dollars")
    assert sent.dollars("Panama", 20)["allowed"] is borrows
    assert borrows or sent.last["reason"] == NO_DESTINATION


def test_a_question_does_not_bring_the_last_country_back(sent):
    sent.says("Send 20 dollars to Juan Perez in Colombia.")
    assert sent.dollars("Colombia", 20)["allowed"]
    sent.says("How long does it take to get there again?", "Make it 30.")
    assert not sent.dollars("Panama", 30)["allowed"]
    assert sent.dollars("Colombia", 30)["allowed"]


def test_send_her_sixty_at_a_coin_read_back_stays_coins(sent):
    sent.says("Send 50 USDT to Priya Shah.")
    sent.tool("get_quote", kind="send_coin", coin="USDT", coin_amount=50)
    sent.reads_back("Priya Shah")
    sent.says("Actually, send her 60.")
    assert sent.state.policy.about == "coins"
    assert sent.tool("get_quote", kind="send_coin", coin="USDT", coin_amount=60)["allowed"]


def test_nothing_waits_for_a_yes_once_it_is_sent(sent):
    policy = sent.state.policy
    assert not (policy.prepared or policy.current_quote or policy.open_quotes)
    sent.tool("get_payment_status", payment_id="PAY-24018")
    sent.says("How long will the money take?", "That's wrong!")
    assert policy.objection == "late"


@pytest.mark.parametrize("known", [False, True])
def test_a_quote_from_before_the_id_is_put_away(known):
    """When it's taken back, and when he knows who they are: then he looks it up again."""
    state = register_call("taken-back-early")
    try:
        gate = Gate(state)
        gate.says("What does it cost to send 50 dollars to Maria Gonzalez in Panama?")
        old = gate.dollars("Panama", 50)["quote_id"]
        if known:
            gate.says("customer 1001 phone 4412")
            gate.tool("verify_caller", customer_id="1001", phone_last4="4412")
            assert state.tool_events[-1]["dropped"], "the page has to put it away"
        else:
            assert state.record_caller("Not Panama!"), "the page has to put it away"
        assert not gate.tool("prepare_transfer", quote_id=old, recipient_name="Maria Gonzalez")["allowed"]
    finally:
        drop_call(state)


def test_the_amount_they_gave_can_still_be_said(gate):
    gate.says("Send 250 dollars to Panama")
    gate.dollars("Panama", 250)
    gate.says("Not Panama!")
    claims = gate.state.guard.claims
    assert not claims.problem("Which country should the 250 dollars go to?")
    assert claims.problem("Which country should the 300 dollars go to?")


async def test_a_question_about_languages_is_answered(google):  # noqa: F811
    _model({"Do you speak Spanish?": "I'm sorry, I only speak English."})
    caller = await _to_the_read_back()
    try:
        await caller.says("Do you speak Spanish?")
        assert ENGLISH in caller.seen("agent")[-1]["text"]
    finally:
        await caller.hang_up()


async def test_an_amount_before_the_id_costs_no_try(google):  # noqa: F811
    _model({"Send money to Panama.": "How much would you like to send?"})
    caller = Caller()
    try:
        await caller.turn()
        await caller.says("Send money to Panama.")
        await caller.says("1800")
        assert ASK_PHONE not in caller.seen("agent")[-1]["text"]
        assert caller.session.policy.verify_failures == 0
    finally:
        await caller.hang_up()


async def test_sent_but_late_then_wrong(google, monkeypatch):  # noqa: F811
    """The transfer went through and the turn broke after it. "Nothing moves" would be untrue."""
    from app.session import CallSession

    whole, broke = CallSession._run_hermes, []

    def run(self, text, live):
        result = whole(self, text, live)
        if self.policy.confirmed_transfer and not broke:
            broke.append(True)
            raise RuntimeError("slow")
        return result

    monkeypatch.setattr(CallSession, "_run_hermes", run)
    _model({})
    caller = await _to_the_read_back()
    try:
        await caller.says("Yes, send it.")
        assert caller.seen("agent")[-1]["text"] == SENT_BUT_LATE
        await caller.says("That's wrong!")
        assert caller.seen("agent")[-1]["text"] == SENT_ALREADY != AFTER_NO
    finally:
        await caller.hang_up()


def test_a_check_that_did_not_run_is_no_wrong_id():
    from app.config import MISHEARD
    from app.script import answer

    messages = [
        {"role": "assistant", "content": ASK_ID}, {"role": "user", "content": "customer 1001 phone 4412"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "x", "function": {"name": "verify_caller"}}]},
        {"role": "tool", "name": "verify_caller", "tool_call_id": "x", "content": '{"error": "the tool failed"}'},
    ]
    assert answer({"messages": messages})["content"] == MISHEARD
