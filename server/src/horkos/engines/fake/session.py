"""FakeSession: one agent's session on a FakeEngine, playing the engine's script turn by turn.

Each turn runs the actions the script chooses for it, in order, and ends with exactly one final
event: the one an action ends it with, TurnEnded(interrupted) when interrupt() or stop() came
first, or TurnEnded(completed) when the actions ran out. It starts no task of its own, so
nothing is left running when a turn or the session ends.
"""

import contextlib
from collections.abc import AsyncGenerator
from typing import TYPE_CHECKING

from horkos.engines.errors import SessionBusy, SessionClosed
from horkos.engines.events import FINAL_TYPES, EngineEvent, Notice, TurnEnded
from horkos.engines.fake.transcript import (
    InputReceived,
    SessionStopped,
    ToolReturned,
    TranscriptRecord,
    TurnInterrupted,
)
from horkos.engines.fake.turn import FakeTurn
from horkos.engines.spec import AppliedSettings, SessionSpec, TurnInput
from horkos.engines.stream import TurnStream
from horkos.engines.tools import ToolCall, ToolHandler, ToolResult
from horkos.engines.usage import Usage

if TYPE_CHECKING:
    from horkos.engines.fake.engine import FakeEngine


class FakeSession:
    """A session that FakeEngine.start() made. Use it through the Session protocol."""

    def __init__(
        self,
        engine: "FakeEngine",
        spec: SessionSpec,
        *,
        session_id: str,
        applied: AppliedSettings,
        history: list[str],
        notice: Notice | None,
    ) -> None:
        self._engine = engine
        self._spec = spec
        self._id = session_id
        self._applied = applied
        self._history = history
        """The input of every turn of this conversation, resumed sessions' included."""
        self._notice = notice
        """The Notice the first turn begins with, or None."""
        self._usage = Usage()
        self._running: FakeTurn | None = None
        self._closed = False

    @property
    def id(self) -> str:
        """The session's id, such as fake-1. Pass it as resume_from to continue it."""
        return self._id

    @property
    def applied(self) -> AppliedSettings:
        """The spec's model, and its effort lowered to the engine's effort_cap, if one is set."""
        return self._applied

    @property
    def usage(self) -> Usage:
        """The sum of the usage of every TurnEnded so far."""
        return self._usage

    def turn(self, input: TurnInput, tools: ToolHandler) -> TurnStream:
        """Start a turn: the script chooses its actions when the stream is first read."""
        if self._closed:
            raise SessionClosed("This session was stopped: start a new one.")
        if self._running is not None:
            raise SessionBusy("A turn is running: wait for it to end, or interrupt it.")
        turn = FakeTurn(
            agent=self._spec.agent_id,
            instructions=self._spec.instructions,
            model=self._applied.model,
            input=input.text,
            number=len(self._history) + 1,
            tools=tools,
            tool_specs=self._spec.tools,
            time_scale=self._engine.time_scale,
            on_tool_result=self._tool_returned,
        )
        self._running = turn
        return TurnStream(self._run(turn), lambda: self._free(turn))

    async def interrupt(self) -> None:
        """End the running turn at the next chance, as interrupted. Nothing without one."""
        turn = self._running
        if turn is not None and not turn.interrupted.is_set():
            self._record(TurnInterrupted(session=self._id, agent=self._spec.agent_id))
            turn.interrupted.set()

    async def stop(self) -> None:
        """Close the session, ending a running turn as interrupted. Safe to call again."""
        if self._closed:
            return
        self._closed = True
        self._record(SessionStopped(session=self._id, agent=self._spec.agent_id))
        if self._running is not None:
            self._running.interrupted.set()

    async def _run(self, turn: FakeTurn) -> AsyncGenerator[EngineEvent]:
        try:
            self._history.append(turn.input)
            self._record(InputReceived(session=self._id, agent=turn.agent, text=turn.input))
            if self._notice is not None:
                notice, self._notice = self._notice, None
                yield notice
            script = self._engine.script
            fired = self._engine.rule_fires
            actions = script.choose(fired, agent=turn.agent, text=turn.input, turn=turn.number)
            for action in actions:
                async with contextlib.aclosing(action.events(turn)) as events:
                    async for event in events:
                        if isinstance(event, FINAL_TYPES):
                            yield self._ended(event)
                            return
                        yield event
                if turn.interrupted.is_set():
                    break
            yield self._ended(turn.end("interrupted" if turn.interrupted.is_set() else "completed"))
        finally:
            self._free(turn)

    def _ended[T: EngineEvent](self, final: T) -> T:
        """`final`, after adding its usage to the session's, if it's a TurnEnded."""
        if isinstance(final, TurnEnded):
            self._usage += final.usage
        return final

    def _free(self, turn: FakeTurn) -> None:
        if self._running is turn:
            self._running = None

    def _tool_returned(self, call: ToolCall, result: ToolResult) -> None:
        agent = self._spec.agent_id
        self._record(ToolReturned(session=self._id, agent=agent, call=call, result=result))

    def _record(self, record: TranscriptRecord) -> None:
        self._engine.transcript.append(record)
