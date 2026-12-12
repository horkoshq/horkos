"""Tool calls: ToolCall, what the model asked for; ToolResult, what it gets back; ToolHandler,
what runs the call; and call_tool(), which every engine uses to run one safely.

The engine drives each call. When the model calls a tool, the engine emits ToolCallStarted,
awaits the turn's handler, emits ToolCallFinished, and gives the result to the model. The room
never submits results on its own: it only answers the handler's await. ADR-0006 says why.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol, cast

from horkos.engines.spec import ToolSpec
from horkos.engines.values import (
    check_name,
    check_text,
    check_type,
    frozen_json,
    frozen_object,
)
from horkos.json_data import JsonData


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCall:
    """One call the model made: which tool, with what arguments.

    An engine that gets arguments it can't read as a JSON object makes the call with empty
    arguments and lets the handler or the tool's schema check refuse it.
    """

    id: str
    """The call's id, unique in its turn. ToolCallFinished names it, to pair the two."""
    name: str
    """The tool the model called. It may name no tool in the spec: call_tool() handles that."""
    arguments: Mapping[str, JsonData]
    """The arguments, as the JSON object the model wrote."""

    def __post_init__(self) -> None:
        check_name("The tool call's id", self.id)
        check_text("The tool call's name", self.name)
        object.__setattr__(self, "arguments", frozen_object("tool arguments", self.arguments))


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolResult:
    """What a tool call gave back, for the model to read.

    `content` is what the model sees. `data` is the same result as JSON for the room, such as
    the files a search found, and the model may not see it.
    """

    content: str
    """The result as text, for the model. May be empty."""
    is_error: bool = False
    """True when the call failed. `content` then says why, so the model can try another way."""
    data: JsonData = None
    """The result as plain JSON data, for the room and the ledger, or None."""

    def __post_init__(self) -> None:
        check_text("The tool result's content", self.content, blank=True)
        check_type("is_error", self.is_error, bool)
        object.__setattr__(self, "data", frozen_json("tool result's data", self.data))


class ToolHandler(Protocol):
    """Runs one tool call for the room and returns its result. Given to each turn.

    The engine awaits it once per call, in the order the model made the calls. It may raise:
    the engine, through call_tool(), turns any exception into an error result, so a broken tool
    never ends a turn. It may be cancelled when the turn is interrupted or the session stops.
    """

    async def __call__(self, call: ToolCall, /) -> ToolResult:
        """Run `call` and return its result."""
        ...


async def call_tool(handler: ToolHandler, call: ToolCall, tools: Sequence[ToolSpec]) -> ToolResult:
    """Run `call` through `handler`, with the rules every engine must keep:

    - A call to a tool not in `tools` gets an error result, and the handler isn't called.
    - A handler that raises gets an error result holding the exception's message.
    - A handler that returns something other than a ToolResult gets an error result too.

    Cancellation is never caught: if the turn is interrupted, CancelledError goes through.
    """
    names = [tool.name for tool in tools]
    if call.name not in names:
        known = ", ".join(names) or "none"
        return ToolResult(
            content=f"There is no tool named {call.name!r}. The tools are: {known}.",
            is_error=True,
        )
    try:
        result = cast(object, await handler(call))  # A handler may break its type.
    except Exception as error:  # A broken tool must never end the turn: see the docstring.
        return ToolResult(content=str(error) or type(error).__name__, is_error=True)
    if not isinstance(result, ToolResult):
        return ToolResult(
            content=f"The tool {call.name} returned a {type(result).__name__}, not a result.",
            is_error=True,
        )
    return result
