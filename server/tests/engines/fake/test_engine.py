import dataclasses
import re

import pytest

from horkos.config import CAPABILITIES, engine_facts
from horkos.engines import (
    AppliedSettings,
    Engine,
    EngineError,
    Notice,
    SpecRefused,
    StartFailed,
    ToolCall,
    ToolResult,
)
from horkos.engines.fake import (
    FAKE_EFFORTS,
    CallTool,
    Fail,
    FakeEngine,
    FakeScript,
    InputReceived,
    Match,
    Notify,
    Rule,
    Say,
    SessionStarted,
    Silent,
    ToolReturned,
    Wait,
)
from tests.engines.fake.helpers import SPEC, play, replies


def test_the_engine_supports_every_optional_feature() -> None:
    engine = FakeEngine()
    assert isinstance(engine, Engine)
    info = engine.info
    assert (info.kind, info.has_efforts, info.can_resume, info.can_interrupt) == (
        "fake",
        True,
        True,
        True,
    )


def test_its_efforts_are_the_capability_tables() -> None:
    assert tuple(engine_facts(CAPABILITIES, "fake").efforts) == FAKE_EFFORTS


@pytest.mark.asyncio
async def test_any_model_is_accepted() -> None:
    session = await FakeEngine().start(dataclasses.replace(SPEC, model="acme-anything"))
    assert session.applied == AppliedSettings(model="acme-anything", effort=None)


@pytest.mark.asyncio
async def test_an_effort_outside_low_medium_high_is_refused() -> None:
    with pytest.raises(SpecRefused, match="efforts are low, medium and high: not max"):
        await FakeEngine().start(dataclasses.replace(SPEC, effort="max"))


@pytest.mark.parametrize(
    ("effort", "cap", "applied"),
    [
        ("high", "medium", "medium"),
        ("high", "low", "low"),
        ("low", "medium", "low"),
        ("medium", "medium", "medium"),
        (None, "low", None),
        ("high", None, "high"),
    ],
)
@pytest.mark.asyncio
async def test_effort_cap_lowers_a_higher_effort(
    effort: str | None, cap: str | None, applied: str | None
) -> None:
    engine = FakeEngine(effort_cap=cap, time_scale=0)
    spec = dataclasses.replace(SPEC, effort=effort)
    session = await engine.start(spec)
    assert session.applied == AppliedSettings(model=SPEC.model, effort=applied)
    started = engine.transcript[0]
    assert isinstance(started, SessionStarted)
    assert started.effort == applied


@pytest.mark.asyncio
async def test_a_lowered_effort_is_noticed_on_the_first_turn_only() -> None:
    engine = FakeEngine(effort_cap="low", time_scale=0)
    first, second = await play(engine, "one", "two", spec=dataclasses.replace(SPEC, effort="high"))
    text = "The effort was lowered from high to low: the fake engine's effort_cap is low."
    assert first[0] == Notice(level="warning", text=text)
    assert not any(isinstance(event, Notice) for event in second)


@pytest.mark.asyncio
async def test_start_failure_raises_start_failed() -> None:
    error = EngineError(kind="auth_expired", message="The sign-in expired.", retryable=False)
    engine = FakeEngine(start_failure=error)
    with pytest.raises(StartFailed) as raised:
        await engine.start(SPEC)
    assert raised.value.error is error
    assert engine.transcript == []


@pytest.mark.asyncio
async def test_resume_continues_the_conversation() -> None:
    script = FakeScript(rules=(Rule(when=Match(turn=3), then=(Say("Turn three."),)),))
    engine = FakeEngine(script, time_scale=0)
    earlier = await engine.start(SPEC)
    await play(engine, "one", "two")
    assert engine.histories == {"fake-1": [], "fake-2": ["one", "two"]}
    resumed = dataclasses.replace(SPEC, resume_from="fake-2")
    [events] = await play(engine, "three", spec=resumed)
    assert replies(events) == ["Turn three."]
    assert engine.histories["fake-3"] == ["one", "two", "three"]
    assert engine.histories["fake-2"] == ["one", "two"]
    started = engine.transcript[-3]
    assert isinstance(started, SessionStarted)
    assert (started.session, started.resumed_from) == ("fake-3", "fake-2")
    await earlier.stop()


@pytest.mark.asyncio
async def test_an_unknown_resume_id_is_refused() -> None:
    with pytest.raises(SpecRefused, match=r"There is no session fake-9 to resume\."):
        await FakeEngine().start(dataclasses.replace(SPEC, resume_from="fake-9"))


@pytest.mark.asyncio
async def test_the_transcript_records_what_sessions_received_and_did() -> None:
    engine = FakeEngine(
        FakeScript(default=(CallTool("lookup", {"query": "{input}"}),)), time_scale=0
    )
    await play(engine, "merge")
    assert engine.transcript == [
        SessionStarted(
            session="fake-1",
            agent="reviewer",
            model="fake-balanced",
            effort=None,
            tools=("lookup",),
            instructions=SPEC.instructions,
        ),
        InputReceived(session="fake-1", agent="reviewer", text="merge"),
        ToolReturned(
            session="fake-1",
            agent="reviewer",
            call=ToolCall(id="call-1", name="lookup", arguments={"query": "merge"}),
            result=ToolResult(content="lookup found merge"),
        ),
        engine.transcript[-1],
    ]
    assert type(engine.transcript[-1]).__name__ == "SessionStopped"


EVERYTHING = FakeScript(
    rules=(
        Rule(when=Match(turn=1), then=(Notify("info", "Starting."), Say("Hello {agent}."))),
        Rule(when=Match(text_contains="tool"), then=(CallTool("lookup", {"query": "{turn}"}),)),
        Rule(when=Match(text_matches="^fail"), then=(Fail("overloaded", "Busy."),), times=1),
    ),
    default=(Wait(1), Say("line one\nline two", chunk="line"), Silent()),
)


@pytest.mark.asyncio
async def test_the_same_script_and_inputs_give_the_same_events_and_transcript() -> None:
    inputs = ("hi", "use the tool", "fail now", "fail again", "anything")
    engines = [FakeEngine(EVERYTHING, time_scale=0) for _ in range(2)]
    events = [await play(engine, *inputs) for engine in engines]
    assert events[0] == events[1]
    assert engines[0].transcript == engines[1].transcript
    assert engines[0].rule_fires == engines[1].rule_fires == {0: 1, 1: 1, 2: 1}


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"time_scale": -1}, "time_scale must be 0 or more, got -1."),
        ({"time_scale": float("nan")}, "time_scale must be 0 or more, got nan."),
        ({"time_scale": "1"}, "time_scale must be an int or float, got a str."),
        ({"effort_cap": "max"}, "effort_cap must be low, medium or high, got 'max'."),
        ({"start_failure": "auth"}, "start_failure must be an EngineError, got a str."),
        ({"script": "hello"}, "script must be a FakeScript, got a str."),
    ],
)
def test_bad_settings_are_refused(options: dict[str, object], message: str) -> None:
    with pytest.raises((ValueError, TypeError), match=re.escape(message)):
        FakeEngine(**options)  # pyright: ignore[reportArgumentType]
