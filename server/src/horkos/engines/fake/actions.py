"""The actions a fake engine's script runs, in order, in a turn: each a frozen dataclass that says
what to do, and whose events() yields what it does.

- Say: stream a message.
- CallTool: call a tool and wait for its result.
- Wait: pause, as a slow agent does.
- Notify: show the operator a notice.
- Fail: end the turn with TurnFailed.
- Silent: end the turn with no message.
- WorkUntilInterrupted: say something, then keep working until interrupt() or stop().

Fail, Silent and WorkUntilInterrupted end the turn, and nothing after them runs. When a turn's
actions run out with no ending, the turn ends with TurnEnded(completed).
"""

import re
from collections.abc import AsyncGenerator, Mapping
from dataclasses import KW_ONLY, dataclass, field
from typing import Literal, cast, get_args

from horkos.engines.errors import EngineError, ErrorKind
from horkos.engines.events import (
    EngineEvent,
    MessageDone,
    Notice,
    NoticeLevel,
    TextDelta,
    ToolCallFinished,
    ToolCallStarted,
    TurnFailed,
)
from horkos.engines.fake.placeholders import (
    check_json_placeholders,
    check_placeholders,
    fill,
    fill_json,
)
from horkos.engines.fake.turn import PACE, FakeTurn
from horkos.engines.tools import ToolCall, call_tool
from horkos.engines.values import check_text, check_type, frozen_object
from horkos.json_data import JsonData

type Chunking = Literal["word", "line", "whole"]
"""How Say streams its text: a word at a time, a line at a time, or all at once."""
CHUNKINGS: tuple[Chunking, ...] = get_args(Chunking.__value__)

RETRYABLE_BY_KIND: dict[ErrorKind, bool] = {
    "auth_expired": False,
    "rate_limited": True,
    "overloaded": True,
    "network": True,
    "timeout": True,
    "invalid_request": False,
    "crashed": False,
    "unknown": False,
}
"""Whether a Fail of each kind is retryable when the script doesn't say: yes for the kinds that
waiting can fix, as ErrorKind describes them, and no for the rest."""


def chunks(text: str, chunking: Chunking) -> list[str]:
    """`text` in the pieces Say streams it in. They join back to `text` exactly."""
    if chunking == "whole" or not text.strip():
        return [text] if text else []
    if chunking == "line":
        return text.splitlines(keepends=True)
    pieces = re.findall(r"\s*\S+", text)
    pieces[-1] += text[len("".join(pieces)) :]
    return pieces


async def stream(turn: FakeTurn, text: str, chunking: Chunking) -> AsyncGenerator[EngineEvent]:
    """Say `text` as one message, a PACE before each piece. An interrupt cuts it short: the
    message ends with what was said so far, or isn't sent if nothing was."""
    sent = ""
    for piece in chunks(text, chunking):
        await turn.pause(PACE)
        if turn.interrupted.is_set():
            break
        sent += piece
        yield TextDelta(text=piece)
    if sent or not turn.interrupted.is_set():
        turn.said.append(sent)
        yield MessageDone(text=sent)


@dataclass(frozen=True, slots=True)
class Say:
    """Say `text` as one message: TextDelta pieces, then MessageDone. YAML: {say: "..."}, with
    chunk: word, line or whole beside it. `text` may hold placeholders, such as {input}."""

    text: str
    """What to say. Not blank: use Silent() for no message."""
    _: KW_ONLY
    chunk: Chunking = "word"
    """How the text streams: word (the default), line or whole, all in one TextDelta."""

    def __post_init__(self) -> None:
        check_text("A say's text", self.text)
        check_placeholders(self.text)
        if self.chunk not in CHUNKINGS:
            raise ValueError(f"chunk must be word, line or whole, got {self.chunk!r}.")

    async def events(self, turn: FakeTurn) -> AsyncGenerator[EngineEvent]:
        async for event in stream(turn, fill(self.text, turn.values), self.chunk):
            yield event


@dataclass(frozen=True, slots=True)
class CallTool:
    """Call the tool `name` with `arguments`, and wait for the room's handler: ToolCallStarted,
    then ToolCallFinished with the result, which {last_result} then holds. YAML: {call: name,
    arguments: {...}}. A name the session's spec doesn't declare gets an error result, as on
    every engine. String arguments may hold placeholders."""

    name: str
    """The tool to call, such as lookup."""
    arguments: Mapping[str, JsonData] = field(default_factory=dict[str, JsonData])
    """The call's arguments, a JSON object. Empty by default."""

    def __post_init__(self) -> None:
        check_text("A call's tool name", self.name)
        arguments = frozen_object(f"arguments of the call to {self.name}", self.arguments)
        check_json_placeholders(cast(JsonData, arguments))
        object.__setattr__(self, "arguments", arguments)

    async def events(self, turn: FakeTurn) -> AsyncGenerator[EngineEvent]:
        arguments = fill_json(cast(JsonData, self.arguments), turn.values)
        call = ToolCall(
            id=turn.next_call_id(), name=self.name, arguments=cast(dict[str, JsonData], arguments)
        )
        yield ToolCallStarted(call=call)
        result = await call_tool(turn.tools, call, turn.tool_specs)
        turn.last_result = result.content
        turn.on_tool_result(call, result)
        yield ToolCallFinished(call_id=call.id, result=result)


@dataclass(frozen=True, slots=True)
class Wait:
    """Pause for `seconds`, times the engine's time_scale, as a slow agent does. YAML: {wait: 2}.
    An interrupt during the wait ends the turn at once."""

    seconds: float
    """How long to pause at time_scale 1. 0 or more."""

    def __post_init__(self) -> None:
        check_type("A wait's seconds", self.seconds, (int, float))
        if not 0 <= self.seconds < float("inf"):
            raise ValueError(f"A wait's seconds must be 0 or more, got {self.seconds}.")

    async def events(self, turn: FakeTurn) -> AsyncGenerator[EngineEvent]:
        await turn.pause(self.seconds)
        return
        yield  # pragma: no cover - unreachable: it makes this an async generator, like the rest


@dataclass(frozen=True, slots=True)
class Notify:
    """Show the operator a Notice. YAML: {notify: "...", level: warning}; level is info when
    left out."""

    level: NoticeLevel
    """info or warning."""
    text: str
    """What to tell the operator, in a sentence."""

    def __post_init__(self) -> None:
        Notice(level=self.level, text=self.text)

    async def events(self, turn: FakeTurn) -> AsyncGenerator[EngineEvent]:
        yield Notice(level=self.level, text=self.text)


@dataclass(frozen=True, slots=True)
class Fail:
    """End the turn with TurnFailed, as a provider error would. YAML: {fail: rate_limited,
    message: "..."}, with retryable and retry_after beside it when wanted. Nothing after it
    runs."""

    kind: ErrorKind
    """What went wrong: one of the ErrorKind values, such as rate_limited."""
    message: str
    """What happened, for the operator."""
    _: KW_ONLY
    retryable: bool | None = None
    """Whether retrying could help. None takes the kind's default from RETRYABLE_BY_KIND."""
    retry_after: float | None = None
    """Seconds to wait before retrying, on a retryable failure, or None."""

    def __post_init__(self) -> None:
        if self.kind not in RETRYABLE_BY_KIND:
            raise ValueError(f"kind must be one of {', '.join(RETRYABLE_BY_KIND)}.")
        if self.retryable is not None:
            check_type("retryable", self.retryable, bool)
        _ = self.error

    @property
    def error(self) -> EngineError:
        """The EngineError the turn fails with."""
        retryable = RETRYABLE_BY_KIND[self.kind] if self.retryable is None else self.retryable
        return EngineError(
            kind=self.kind,
            message=self.message,
            retryable=retryable,
            retry_after=self.retry_after,
        )

    async def events(self, turn: FakeTurn) -> AsyncGenerator[EngineEvent]:
        yield TurnFailed(error=self.error)


@dataclass(frozen=True, slots=True)
class Silent:
    """End the turn with TurnEnded and no message, as an agent that doesn't answer. YAML:
    silent. Nothing after it runs."""

    async def events(self, turn: FakeTurn) -> AsyncGenerator[EngineEvent]:
        yield turn.end("completed")


@dataclass(frozen=True, slots=True)
class WorkUntilInterrupted:
    """Say `text`, then keep working until interrupt() or stop(), and end as interrupted.
    YAML: work_until_interrupted, or {work_until_interrupted: "..."} for other words. It plays
    a long task, such as for testing pause and stop."""

    text: str = "Working"
    """What to say before working on."""

    def __post_init__(self) -> None:
        check_text("The text of work_until_interrupted", self.text)

    async def events(self, turn: FakeTurn) -> AsyncGenerator[EngineEvent]:
        async for event in stream(turn, self.text, "word"):
            yield event
        await turn.wait_for_interrupt()
        yield turn.end("interrupted")


type Action = Say | CallTool | Wait | Notify | Fail | Silent | WorkUntilInterrupted
"""Any action a script runs."""
ACTION_TYPES: tuple[type, ...] = get_args(Action.__value__)
"""Every action class, for isinstance checks."""
