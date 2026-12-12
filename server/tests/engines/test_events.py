"""events.py and protocol.py: what each event and EngineInfo accept, and the protocols' shape."""

from typing import Any

import pytest

from horkos.engines import (
    EVENT_TYPES,
    FINAL_TYPES,
    Engine,
    EngineError,
    EngineInfo,
    MessageDone,
    Notice,
    Session,
    TextDelta,
    ToolCall,
    ToolCallFinished,
    ToolCallStarted,
    ToolResult,
    TurnEnded,
    TurnFailed,
    Usage,
)
from horkos.engines.contract import Scenario
from tests.engines.reference_engine import ReferenceEngine
from tests.engines.reference_harness import ReferenceHarness

CALL = ToolCall(id="call-1", name="lookup", arguments={})


def test_the_union_and_the_finals() -> None:
    assert len(EVENT_TYPES) == 7
    assert (TurnEnded, TurnFailed) == FINAL_TYPES


def test_events_match_by_class() -> None:
    event: object = TextDelta(text="Hel")
    match event:
        case TextDelta(text=text):
            assert text == "Hel"
        case _:
            pytest.fail("TextDelta didn't match its class pattern.")


@pytest.mark.parametrize(
    ("event", "fields", "problem", "message"),
    [
        (TextDelta, {"text": ""}, ValueError, "text delta must not be empty"),
        (MessageDone, {"text": None}, TypeError, "message must be a string"),
        (ToolCallStarted, {"call": "lookup"}, TypeError, "call must be a ToolCall"),
        (
            ToolCallFinished,
            {"call_id": "", "result": ToolResult(content="")},
            ValueError,
            "finished call's id must not be empty",
        ),
        (
            ToolCallFinished,
            {"call_id": "call-1", "result": "ok"},
            TypeError,
            "result must be a ToolResult",
        ),
        (Notice, {"level": "error", "text": "x"}, ValueError, "level must be info or warning"),
        (Notice, {"level": "info", "text": ""}, ValueError, "notice must not be empty"),
        (TurnEnded, {"stop_reason": "done", "usage": Usage()}, ValueError, "stop_reason must"),
        (TurnEnded, {"stop_reason": "completed", "usage": None}, TypeError, "usage must be"),
        (TurnFailed, {"error": "boom"}, TypeError, "error must be an EngineError"),
    ],
)
def test_a_bad_event_is_refused(
    event: type, fields: dict[str, Any], problem: type[Exception], message: str
) -> None:
    with pytest.raises(problem, match=message):
        event(**fields)


def test_valid_events() -> None:
    error = EngineError(kind="network", message="The connection dropped.", retryable=True)
    assert MessageDone(text="").text == ""
    assert ToolCallStarted(call=CALL).call is CALL
    assert TurnFailed(error=error).error is error
    assert Notice(level="warning", text="The effort was lowered.").level == "warning"


@pytest.mark.parametrize(
    ("fields", "problem", "message"),
    [
        ({"kind": "Acme_Engine"}, ValueError, "lowercase words joined by hyphens"),
        ({"kind": 3}, TypeError, "kind must be a str"),
        ({"can_resume": "yes"}, TypeError, "can_resume must be a bool"),
    ],
)
def test_a_bad_info_is_refused(
    fields: dict[str, Any], problem: type[Exception], message: str
) -> None:
    values: dict[str, Any] = {
        "kind": "acme-engine",
        "has_efforts": True,
        "can_resume": False,
        "can_interrupt": True,
    }
    with pytest.raises(problem, match=message):
        EngineInfo(**(values | fields))


@pytest.mark.asyncio
async def test_the_protocols_match_by_shape() -> None:
    engine = ReferenceEngine()
    assert isinstance(engine, Engine)
    setup = await ReferenceHarness().setup(Scenario.TEXT_REPLY)
    session = await engine.start(setup.spec)
    assert isinstance(session, Session)
    assert not isinstance(object(), Engine)
    await session.stop()
