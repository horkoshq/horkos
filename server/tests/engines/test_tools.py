"""tools.py: ToolCall and ToolResult's checks, and call_tool()'s rules for every engine."""

import asyncio
from typing import Any

import pytest

from horkos.engines import ToolCall, ToolResult, ToolSpec, call_tool

LOOKUP = ToolSpec(name="lookup", description="Look up a word.", input_schema={"type": "object"})
CALL = ToolCall(id="call-1", name="lookup", arguments={"query": "acme"})


def test_a_call_keeps_its_own_copy_of_the_arguments() -> None:
    arguments: dict[str, Any] = {"query": ["acme"]}
    made = ToolCall(id="call-1", name="lookup", arguments=arguments)
    arguments["query"].append("dana")
    assert made.arguments == {"query": ["acme"]}


@pytest.mark.parametrize(
    ("fields", "problem", "message"),
    [
        ({"id": ""}, ValueError, "tool call's id must not be empty"),
        ({"name": ""}, ValueError, "tool call's name must not be empty"),
        ({"arguments": '{"query": "acme"}'}, TypeError, "tool arguments must be a dict"),
        ({"arguments": {"n": float("nan")}}, ValueError, "can't represent"),
    ],
)
def test_a_bad_call_is_refused(
    fields: dict[str, Any], problem: type[Exception], message: str
) -> None:
    values: dict[str, Any] = {"id": "call-1", "name": "lookup", "arguments": {}}
    with pytest.raises(problem, match=message):
        ToolCall(**(values | fields))


def test_a_result_may_be_empty_and_carry_data() -> None:
    result = ToolResult(content="", data=[1, "two", None])
    assert (result.content, result.is_error, result.data) == ("", False, [1, "two", None])
    with pytest.raises(TypeError, match="is_error must be a bool"):
        ToolResult(content="x", is_error="yes")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="tool result's data has a key that isn't a string"):
        ToolResult(content="x", data={1: "one"})  # type: ignore[dict-item]


@pytest.mark.asyncio
async def test_call_tool_returns_the_handlers_result() -> None:
    async def handler(call: ToolCall) -> ToolResult:
        return ToolResult(content=f"found {call.arguments['query']}")

    assert await call_tool(handler, CALL, [LOOKUP]) == ToolResult(content="found acme")


@pytest.mark.asyncio
async def test_a_raising_handler_gives_an_error_result() -> None:
    async def handler(call: ToolCall) -> ToolResult:
        raise OSError("the disk is full")

    result = await call_tool(handler, CALL, [LOOKUP])
    assert (result.is_error, result.content) == (True, "the disk is full")


@pytest.mark.asyncio
async def test_an_error_with_no_message_is_named_by_its_type() -> None:
    async def handler(call: ToolCall) -> ToolResult:
        raise KeyError

    assert (await call_tool(handler, CALL, [LOOKUP])).content == "KeyError"


@pytest.mark.asyncio
async def test_an_unknown_tool_never_reaches_the_handler() -> None:
    called: list[ToolCall] = []

    async def handler(call: ToolCall) -> ToolResult:
        called.append(call)
        return ToolResult(content="")

    unknown = ToolCall(id="call-2", name="delete_all", arguments={})
    result = await call_tool(handler, unknown, [LOOKUP])
    assert result.is_error
    assert result.content == "There is no tool named 'delete_all'. The tools are: lookup."
    assert (await call_tool(handler, unknown, [])).content.endswith("The tools are: none.")
    assert called == []


@pytest.mark.asyncio
async def test_a_handler_returning_the_wrong_type_gives_an_error_result() -> None:
    async def handler(call: ToolCall) -> ToolResult:
        return "found"  # type: ignore[return-value]

    result = await call_tool(handler, CALL, [LOOKUP])
    assert result == ToolResult(
        content="The tool lookup returned a str, not a result.", is_error=True
    )


@pytest.mark.asyncio
async def test_cancellation_goes_through() -> None:
    async def handler(call: ToolCall) -> ToolResult:
        await asyncio.Event().wait()
        raise AssertionError("not reached")

    task = asyncio.ensure_future(call_tool(handler, CALL, [LOOKUP]))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
