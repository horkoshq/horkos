"""The transcript: a record of everything a fake engine's sessions received or did, in order.

Tests in later units read it to check what the room told an agent: "the reviewer was started
with these instructions", "the answer tool returned this". Each record is frozen and names its
session and agent. Transcript is a list, so index, slice and compare it as one; for_agent() and
inputs() are the two questions tests ask most.
"""

from dataclasses import dataclass

from horkos.engines.tools import ToolCall, ToolResult


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionStarted:
    """start() made a session: what it was told to run."""

    session: str
    """The session's id."""
    agent: str
    """The agent's id, from the spec."""
    model: str
    """The model the spec asked for."""
    effort: str | None
    """The effort the session runs at, after any effort_cap, or None."""
    tools: tuple[str, ...]
    """The names of the spec's tools, in order."""
    instructions: str
    """The spec's instructions, whole."""
    resumed_from: str | None = None
    """The id of the session it continues, or None for a new conversation."""


@dataclass(frozen=True, slots=True, kw_only=True)
class InputReceived:
    """A turn began with this input."""

    session: str
    agent: str
    text: str
    """The turn's input text."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolReturned:
    """A tool call the script made came back, with the result the agent read."""

    session: str
    agent: str
    call: ToolCall
    """The call, as the handler got it."""
    result: ToolResult
    """What came back: the handler's result, or the error result call_tool() made."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnInterrupted:
    """interrupt() was called while a turn ran."""

    session: str
    agent: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionStopped:
    """stop() was called, for the first time, on the session."""

    session: str
    agent: str


type TranscriptRecord = (
    SessionStarted | InputReceived | ToolReturned | TurnInterrupted | SessionStopped
)
"""Any record in a transcript."""


class Transcript(list[TranscriptRecord]):
    """Every record of a fake engine's sessions, in the order they happened."""

    def for_agent(self, agent: str) -> "Transcript":
        """The records of `agent`'s sessions only, in order."""
        return Transcript(record for record in self if record.agent == agent)

    def inputs(self) -> list[str]:
        """The text of every turn's input, in order."""
        return [record.text for record in self if isinstance(record, InputReceived)]
