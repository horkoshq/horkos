"""What a turn yields: the EngineEvent union, seven frozen event types.

The class is the discriminator: match on it, as `case TextDelta(text=text):`. The room renders,
records and reacts to these, and never sees a provider's own message types.

Every turn's stream ends with exactly one final event, TurnEnded or TurnFailed, as its last.
An engine problem becomes TurnFailed, never an exception out of the stream. The retry logic
(P1.11-5) and the room rely on both: see horkos.engines.turn_check for the full rules.
"""

from dataclasses import dataclass
from typing import Literal, get_args

from horkos.engines.errors import EngineError
from horkos.engines.tools import ToolCall, ToolResult
from horkos.engines.usage import Usage
from horkos.engines.values import check_name, check_text, check_type

type StopReason = Literal["completed", "interrupted", "limit"]
"""Why a turn ended well: the agent finished (completed), interrupt() or stop() ended it early
(interrupted), or the engine's own limit on turns or tokens ended it (limit)."""
STOP_REASONS: tuple[StopReason, ...] = get_args(StopReason.__value__)

type NoticeLevel = Literal["info", "warning"]
"""How much a notice matters: info to read when convenient, warning to act on."""
NOTICE_LEVELS: tuple[NoticeLevel, ...] = get_args(NoticeLevel.__value__)


@dataclass(frozen=True, slots=True, kw_only=True)
class TextDelta:
    """A piece of the agent's reply, as it streams. The pieces of one message, joined, are
    that message's MessageDone text."""

    text: str
    """The new text. Never empty."""

    def __post_init__(self) -> None:
        check_text("A text delta", self.text, blank=True)
        if not self.text:
            raise ValueError("A text delta must not be empty.")


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageDone:
    """One whole message from the agent. Its text equals its deltas joined, when it had any: an
    engine that can't stream sends MessageDone alone."""

    text: str
    """The whole message."""

    def __post_init__(self) -> None:
        check_text("A message", self.text, blank=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCallStarted:
    """The model called a tool, and the engine is about to await the turn's handler."""

    call: ToolCall
    """The call, exactly as the handler will get it."""

    def __post_init__(self) -> None:
        check_type("call", self.call, ToolCall)


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCallFinished:
    """A tool call ended, and its result goes back to the model. Comes after the ToolCallStarted
    with the same call id, and every started call gets one before the turn ends."""

    call_id: str
    """The id of the call it finishes."""
    result: ToolResult
    """What the model gets back: the handler's result, or an error result."""

    def __post_init__(self) -> None:
        check_name("The finished call's id", self.call_id)
        check_type("result", self.result, ToolResult)


@dataclass(frozen=True, slots=True, kw_only=True)
class Notice:
    """Something the operator should see, that isn't the agent's reply, such as "The effort was
    lowered from max to high: this model's highest level is high."."""

    level: NoticeLevel
    """info or warning."""
    text: str
    """What happened, in a sentence for the operator."""

    def __post_init__(self) -> None:
        if self.level not in NOTICE_LEVELS:
            raise ValueError(f"level must be info or warning, got {self.level!r}.")
        check_text("A notice", self.text)


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnEnded:
    """The turn finished, completely or early. A final event: always the last of its turn."""

    stop_reason: StopReason
    """completed, interrupted or limit."""
    usage: Usage
    """What this turn used. The session's usage is the sum over its turns."""

    def __post_init__(self) -> None:
        if self.stop_reason not in STOP_REASONS:
            raise ValueError(f"stop_reason must be one of {', '.join(STOP_REASONS)}.")
        check_type("usage", self.usage, Usage)


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnFailed:
    """The turn couldn't finish. A final event: always the last of its turn."""

    error: EngineError
    """What went wrong, and whether retrying could help."""

    def __post_init__(self) -> None:
        check_type("error", self.error, EngineError)


type EngineEvent = (
    TextDelta | MessageDone | ToolCallStarted | ToolCallFinished | Notice | TurnEnded | TurnFailed
)
"""Any event a turn yields."""
type FinalEvent = TurnEnded | TurnFailed
"""The event that ends a turn."""

EVENT_TYPES: tuple[type, ...] = get_args(EngineEvent.__value__)
"""Every event class, for isinstance checks."""
FINAL_TYPES: tuple[type, ...] = get_args(FinalEvent.__value__)
"""The final event classes, for isinstance checks."""
