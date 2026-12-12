"""Interrupt and stop, mid-turn: during a Wait, a streamed message, WorkUntilInterrupted and a
tool call. A turn runs in a task of its own, as the room reads it, and a patched sleep says when
the turn is inside a wait, so no test depends on how fast the machine is."""

import asyncio
import contextlib

import pytest

from horkos.engines import (
    EngineEvent,
    MessageDone,
    SessionClosed,
    TextDelta,
    ToolCall,
    ToolCallFinished,
    ToolCallStarted,
    ToolResult,
    TurnEnded,
    TurnEvents,
    TurnInput,
    check_turn,
)
from horkos.engines.fake import (
    CallTool,
    FakeEngine,
    FakeScript,
    InputReceived,
    Say,
    SessionStopped,
    TurnInterrupted,
    Wait,
    WorkUntilInterrupted,
)
from horkos.engines.fake import turn as turn_module
from tests.engines.fake.helpers import SPEC, Answers, ended


class Turn:
    """Reads a turn's stream in a task of its own."""

    def __init__(self, stream: TurnEvents) -> None:
        self.events: list[EngineEvent] = []
        self.task = asyncio.create_task(self._read(stream))

    async def _read(self, stream: TurnEvents) -> None:
        async with contextlib.aclosing(stream):
            async for event in stream:
                self.events.append(event)

    async def finished(self) -> list[EngineEvent]:
        async with asyncio.timeout(5):
            await self.task
        assert check_turn(self.events) == ()
        return self.events


@pytest.fixture
def sleeping(monkeypatch: pytest.MonkeyPatch) -> asyncio.Event:
    """Set each time the turn starts a wait. The wait itself is real, and interruptible."""
    started = asyncio.Event()
    real = turn_module.sleep

    async def sleep(seconds: float, interrupted: asyncio.Event) -> None:
        started.set()
        await real(seconds, interrupted)

    monkeypatch.setattr(turn_module, "sleep", sleep)
    return started


async def start(script: FakeScript) -> tuple[FakeEngine, object]:
    engine = FakeEngine(script, time_scale=1)
    return engine, await engine.start(SPEC)


@pytest.mark.asyncio
async def test_an_interrupt_during_a_wait_ends_the_turn_at_once(sleeping: asyncio.Event) -> None:
    engine = FakeEngine(FakeScript(default=(Wait(3600), Say("never"))), time_scale=1)
    session = await engine.start(SPEC)
    turn = Turn(session.turn(TurnInput(text="go"), Answers()))
    await sleeping.wait()
    await session.interrupt()
    events = await turn.finished()
    assert [type(event) for event in events] == [TurnEnded]
    assert ended(events[:1]).stop_reason == "interrupted"
    assert isinstance(engine.transcript[-1], TurnInterrupted)


@pytest.mark.asyncio
async def test_an_interrupt_mid_message_ends_it_with_what_was_said(sleeping: asyncio.Event) -> None:
    engine = FakeEngine(FakeScript(default=(Say("one two three"),)), time_scale=1)
    session = await engine.start(SPEC)
    turn = Turn(session.turn(TurnInput(text="go"), Answers()))
    while not turn.events:
        sleeping.clear()
        await sleeping.wait()
    await session.interrupt()
    events = await turn.finished()
    assert events[:2] == [TextDelta(text="one"), MessageDone(text="one")]
    assert ended(events).stop_reason == "interrupted"


@pytest.mark.asyncio
async def test_an_interrupt_ends_work_until_interrupted() -> None:
    engine = FakeEngine(FakeScript(default=(WorkUntilInterrupted("Thinking"),)), time_scale=0)
    session = await engine.start(SPEC)
    turn = Turn(session.turn(TurnInput(text="go"), Answers()))
    while not any(isinstance(event, MessageDone) for event in turn.events):
        await asyncio.sleep(0)
    await session.interrupt()
    await session.interrupt()  # A second one while the first takes effect changes nothing.
    events = await turn.finished()
    assert events[:2] == [TextDelta(text="Thinking"), MessageDone(text="Thinking")]
    assert ended(events).stop_reason == "interrupted"
    assert [type(record) for record in engine.transcript].count(TurnInterrupted) == 1


@pytest.mark.asyncio
async def test_an_interrupt_during_a_tool_call_ends_the_turn_after_it() -> None:
    called, release = asyncio.Event(), asyncio.Event()

    async def slow(call: ToolCall, /) -> ToolResult:
        called.set()
        await release.wait()
        return ToolResult(content="late")

    engine = FakeEngine(FakeScript(default=(CallTool("lookup"), Say("never"))), time_scale=0)
    session = await engine.start(SPEC)
    turn = Turn(session.turn(TurnInput(text="go"), slow))
    await called.wait()
    await session.interrupt()
    release.set()
    events = await turn.finished()
    assert [type(event) for event in events] == [ToolCallStarted, ToolCallFinished, TurnEnded]
    assert ended(events).stop_reason == "interrupted"


@pytest.mark.asyncio
async def test_stop_mid_turn_ends_it_and_closes_the_session(sleeping: asyncio.Event) -> None:
    engine = FakeEngine(FakeScript(default=(Wait(3600),)), time_scale=1)
    session = await engine.start(SPEC)
    turn = Turn(session.turn(TurnInput(text="go"), Answers()))
    await sleeping.wait()
    await session.stop()
    await session.stop()
    events = await turn.finished()
    assert ended(events).stop_reason == "interrupted"
    assert [type(record) for record in engine.transcript][-1:] == [SessionStopped]
    with pytest.raises(SessionClosed):
        session.turn(TurnInput(text="again"), Answers())


@pytest.mark.asyncio
async def test_a_turn_closed_before_it_starts_receives_nothing() -> None:
    engine = FakeEngine(time_scale=0)
    session = await engine.start(SPEC)
    await session.turn(TurnInput(text="never read"), Answers()).aclose()
    stream = session.turn(TurnInput(text="read"), Answers())
    async with contextlib.aclosing(stream):
        events = [event async for event in stream]
    assert events[-2] == MessageDone(text="(fake) reviewer received: read")
    assert engine.transcript.inputs() == ["read"]
    assert not any(
        isinstance(record, InputReceived) and record.text == "never read"
        for record in engine.transcript
    )


@pytest.mark.asyncio
async def test_an_interrupt_before_the_turn_is_read_says_nothing() -> None:
    engine = FakeEngine(FakeScript(default=(Say("never"),)), time_scale=0)
    session = await engine.start(SPEC)
    stream = session.turn(TurnInput(text="go"), Answers())
    await session.interrupt()
    async with contextlib.aclosing(stream):
        events = [event async for event in stream]
    assert [type(event) for event in events] == [TurnEnded]
    assert ended(events).stop_reason == "interrupted"
