"""What the fake engine's tests share: a spec, a tool handler, and play(), which runs turns."""

import contextlib
from collections.abc import Sequence

from horkos.engines import (
    EngineEvent,
    MessageDone,
    SessionSpec,
    ToolCall,
    ToolResult,
    ToolSpec,
    TurnEnded,
    TurnInput,
    check_turn,
)
from horkos.engines.fake import FakeEngine, FakeScript

LOOKUP = ToolSpec(
    name="lookup",
    description="Look up a word in Acme's glossary.",
    input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
)
SPEC = SessionSpec(
    agent_id="reviewer",
    instructions="Review Acme's change for Dana.",
    model="fake-balanced",
    tools=(LOOKUP,),
)


class Answers:
    """A tool handler that answers every call with its arguments, and records the calls."""

    def __init__(self) -> None:
        self.calls: list[ToolCall] = []

    async def __call__(self, call: ToolCall, /) -> ToolResult:
        self.calls.append(call)
        return ToolResult(content=f"{call.name} found {call.arguments.get('query', 'nothing')}")


type Events = list[EngineEvent]


async def play(
    script: FakeScript | FakeEngine,
    *texts: str,
    spec: SessionSpec = SPEC,
    handler: Answers | None = None,
) -> list[Events]:
    """Run one turn per text in a new session, at time scale 0 unless `script` is an engine
    already, and return each turn's events, checked against the turn rules."""
    engine = script if isinstance(script, FakeEngine) else FakeEngine(script, time_scale=0)
    session = await engine.start(spec)
    turns: list[Events] = []
    try:
        for text in texts:
            stream = session.turn(TurnInput(text=text), handler or Answers())
            async with contextlib.aclosing(stream):
                turns.append([event async for event in stream])
    finally:
        await session.stop()
    for events in turns:
        assert check_turn(events) == ()
    return turns


def replies(events: Sequence[EngineEvent]) -> list[str]:
    """The text of every MessageDone in `events`."""
    return [event.text for event in events if isinstance(event, MessageDone)]


def ended(events: Sequence[EngineEvent]) -> TurnEnded:
    """The turn's last event, which must be a TurnEnded."""
    last = events[-1]
    assert isinstance(last, TurnEnded), f"The turn ended with {last!r}."
    return last
