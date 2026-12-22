"""Numbers that come in pieces while he checks who's calling, and slow recognition."""

from app.script import ASK_PHONE
from app.session import _the_callers
from tests.test_backup import Caller, google  # noqa: F401
from tests.test_endings import _model


async def test_id_alone_gets_the_phone_question_without_a_model_guess(google):
    asked = _model({"1001": "I didn't catch that."})
    caller = Caller()
    try:
        await caller.turn()
        await caller.says("1001")
        assert "1001" not in asked
        assert caller.seen("agent")[-1]["text"] == ASK_PHONE
        assert not caller.seen("tool")
        await caller.says("4412")
        assert caller.session.policy.verified
        assert [step["name"] for step in caller.seen("tool")] == ["verify_caller"]
    finally:
        await caller.hang_up()


def test_only_the_echo_of_the_phone_prompt_is_removed():
    assert _the_callers("last four", ASK_PHONE, 1) == ""
    assert _the_callers("last four 4412", ASK_PHONE, 1) == "4412"
    assert _the_callers("last four", "Who is it for?", 1) == "last four"
    assert _the_callers("No, wait!", ASK_PHONE, 1) == "No, wait!"
