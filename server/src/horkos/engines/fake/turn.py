"""FakeTurn: what an action sees and does while one turn of a fake session runs.

It holds the turn's placeholders, its tools, what it has said so far and whether it was
interrupted, and it makes the paced, interruptible waits. Every wait goes through `sleep`, the
one place the fake engine lets time pass, so a test can patch it and count the seconds.
"""

import asyncio
import contextlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

from horkos.engines.events import StopReason, TurnEnded
from horkos.engines.fake.placeholders import PlaceholderValues
from horkos.engines.fake.usage import turn_usage
from horkos.engines.spec import ToolSpec
from horkos.engines.tools import ToolCall, ToolHandler, ToolResult

PACE: Final = 0.03
"""Seconds before each streamed chunk of text, at time_scale 1: natural streaming, so a demo
feels alive. time_scale multiplies it, and 0 makes it instant."""


async def sleep(seconds: float, interrupted: asyncio.Event) -> None:
    """Wait `seconds`, or until `interrupted` is set, whichever comes first. Cancelling the task
    that waits cancels the wait: CancelledError goes through."""
    with contextlib.suppress(TimeoutError):
        async with asyncio.timeout(seconds):
            await interrupted.wait()


@dataclass(kw_only=True)
class FakeTurn:
    """One running turn, as its actions see it."""

    agent: str
    """The agent's id."""
    instructions: str
    """The session's instructions, for usage."""
    model: str
    """The model the session runs, for usage."""
    input: str
    """The turn's input text."""
    number: int
    """The session's turn number, from 1."""
    tools: ToolHandler
    """The room's handler, which runs each tool call."""
    tool_specs: tuple[ToolSpec, ...]
    """The spec's tools: a call to any other gets an error result."""
    time_scale: float
    """Multiplies every wait and PACE. 0 is instant."""
    on_tool_result: Callable[[ToolCall, ToolResult], None]
    """Called with each finished call and its result, for the transcript."""
    interrupted: asyncio.Event = field(default_factory=asyncio.Event)
    """Set by interrupt() or stop(): the turn ends, as interrupted, at the next chance."""
    last_result: str = ""
    """The content of the last tool result in this turn, for {last_result}."""
    said: list[str] = field(default_factory=list[str])
    """Every message the turn said so far, whole or cut short."""
    calls: int = 0
    """How many tool calls the turn made so far."""

    @property
    def values(self) -> PlaceholderValues:
        """What each placeholder stands for right now."""
        return PlaceholderValues(
            agent=self.agent, input=self.input, turn=self.number, last_result=self.last_result
        )

    def next_call_id(self) -> str:
        """A new tool call id, unique in this turn: call-1, call-2 and so on."""
        self.calls += 1
        return f"call-{self.calls}"

    async def pause(self, seconds: float) -> None:
        """Wait `seconds` times time_scale, or less if the turn is interrupted meanwhile. No
        wait at all at time_scale 0, or when the turn is already interrupted."""
        scaled = seconds * self.time_scale
        if scaled > 0 and not self.interrupted.is_set():
            await sleep(scaled, self.interrupted)

    async def wait_for_interrupt(self) -> None:
        """Wait, however long it takes, until interrupt() or stop()."""
        await self.interrupted.wait()

    def end(self, reason: StopReason) -> TurnEnded:
        """The TurnEnded that ends this turn for `reason`, with its usage."""
        usage = turn_usage(
            instructions=self.instructions,
            input=self.input,
            said="".join(self.said),
            turn=self.number,
            model=self.model,
        )
        return TurnEnded(stop_reason=reason, usage=usage)
