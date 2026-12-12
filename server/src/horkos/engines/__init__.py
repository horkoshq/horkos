"""Engines: what runs an agent's session, behind one interface the room uses for all of them.

An Engine is made once per room from its own settings. Its `info` says what it supports, and
`start(spec)` starts one agent's Session from a SessionSpec of plain values: instructions, model,
effort, tools and working folder. Each `session.turn(input, tools)` streams EngineEvents: text as
it comes, whole messages, tool calls, notices, and exactly one final event, TurnEnded or
TurnFailed. When the model calls a tool, the engine awaits the room's ToolHandler and gives the
result back. Failures arrive as TurnFailed with a provider-neutral EngineError, never as an
exception, so the room never cares which engine runs underneath. A TurnStream is the easy way
to return a turn's stream that frees its session however it ends. See
docs/adr/0006-engine-interface.md and docs/reference/engines.md.

This package is the standard library only. The contract suite that tests an engine against these
rules is horkos.engines.contract; it imports pytest, so this package never imports it. Import
from this package, never from its modules.
"""

from horkos.engines.errors import (
    ERROR_KINDS,
    EngineError,
    ErrorKind,
    SessionBusy,
    SessionClosed,
    SpecRefused,
    StartFailed,
)
from horkos.engines.events import (
    EVENT_TYPES,
    FINAL_TYPES,
    NOTICE_LEVELS,
    STOP_REASONS,
    EngineEvent,
    FinalEvent,
    MessageDone,
    Notice,
    NoticeLevel,
    StopReason,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
    TurnEnded,
    TurnFailed,
)
from horkos.engines.protocol import Engine, EngineInfo, Session, TurnEvents
from horkos.engines.spec import AppliedSettings, SessionSpec, ToolSpec, TurnInput
from horkos.engines.stream import TurnStream
from horkos.engines.tools import ToolCall, ToolHandler, ToolResult, call_tool
from horkos.engines.turn_check import Finding, TurnRule, check_turn
from horkos.engines.usage import Usage

__all__ = [
    "ERROR_KINDS",
    "EVENT_TYPES",
    "FINAL_TYPES",
    "NOTICE_LEVELS",
    "STOP_REASONS",
    "AppliedSettings",
    "Engine",
    "EngineError",
    "EngineEvent",
    "EngineInfo",
    "ErrorKind",
    "FinalEvent",
    "Finding",
    "MessageDone",
    "Notice",
    "NoticeLevel",
    "Session",
    "SessionBusy",
    "SessionClosed",
    "SessionSpec",
    "SpecRefused",
    "StartFailed",
    "StopReason",
    "TextDelta",
    "ToolCall",
    "ToolCallFinished",
    "ToolCallStarted",
    "ToolHandler",
    "ToolResult",
    "ToolSpec",
    "TurnEnded",
    "TurnEvents",
    "TurnFailed",
    "TurnInput",
    "TurnRule",
    "TurnStream",
    "Usage",
    "call_tool",
    "check_turn",
]
