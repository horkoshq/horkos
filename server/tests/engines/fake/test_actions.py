from decimal import Decimal

import pytest

from horkos.engines import (
    EngineError,
    MessageDone,
    Notice,
    TextDelta,
    ToolCall,
    ToolCallFinished,
    ToolCallStarted,
    ToolResult,
    TurnEnded,
    TurnFailed,
    Usage,
)
from horkos.engines.fake import (
    RETRYABLE_BY_KIND,
    CallTool,
    Fail,
    FakeScript,
    Notify,
    Say,
    Silent,
    Wait,
    WorkUntilInterrupted,
)
from horkos.engines.fake.actions import chunks
from tests.engines.fake.helpers import Answers, play


def usage(input_tokens: int, output_tokens: int) -> Usage:
    """A first turn's usage on fake-balanced, at $2 in and $8 out per million tokens."""
    cost = (input_tokens * 2 + output_tokens * 8) / Decimal(1_000_000)
    return Usage(
        input_tokens=input_tokens, output_tokens=output_tokens, model="fake-balanced", cost_usd=cost
    )


INPUT_TOKENS = 13
"""ceil((30 + 21) / 4): the spec's instructions and the input "Please review it now.", over 4."""


@pytest.mark.asyncio
async def test_say_streams_words_then_the_message() -> None:
    [events] = await play(FakeScript(default=(Say("Looks good to me."),)), "Please review it now.")
    assert events == [
        TextDelta(text="Looks"),
        TextDelta(text=" good"),
        TextDelta(text=" to"),
        TextDelta(text=" me."),
        MessageDone(text="Looks good to me."),
        TurnEnded(stop_reason="completed", usage=usage(INPUT_TOKENS, 5)),
    ]


@pytest.mark.asyncio
async def test_say_fills_its_placeholders() -> None:
    script = FakeScript(default=(Say("{agent} got {input} on turn {turn}", chunk="whole"),))
    [events] = await play(script, "Please review it now.")
    assert events[:2] == [
        TextDelta(text="reviewer got Please review it now. on turn 1"),
        MessageDone(text="reviewer got Please review it now. on turn 1"),
    ]


@pytest.mark.parametrize(
    ("text", "chunking", "pieces"),
    [
        ("one  two\nthree ", "word", ["one", "  two", "\nthree "]),
        ("one\ntwo\n", "line", ["one\n", "two\n"]),
        ("one\ntwo", "line", ["one\n", "two"]),
        ("one two", "whole", ["one two"]),
        ("   ", "word", ["   "]),
        ("", "word", []),
        ("", "whole", []),
    ],
)
def test_chunks_join_back_to_the_text(text: str, chunking: str, pieces: list[str]) -> None:
    assert chunks(text, chunking) == pieces  # pyright: ignore[reportArgumentType]
    assert "".join(pieces) == text


@pytest.mark.asyncio
async def test_an_empty_filled_text_is_a_message_with_no_deltas() -> None:
    [events] = await play(FakeScript(default=(Say("{last_result}"),)), "hi")
    assert events[0] == MessageDone(text="")


@pytest.mark.asyncio
async def test_call_tool_awaits_the_handler_and_sets_last_result() -> None:
    script = FakeScript(
        default=(CallTool("lookup", {"query": "{input}", "n": [1, "{turn}"]}), Say("{last_result}"))
    )
    handler = Answers()
    [events] = await play(script, "merge", handler=handler)
    call = ToolCall(id="call-1", name="lookup", arguments={"query": "merge", "n": [1, "1"]})
    assert handler.calls == [call]
    assert events[:2] == [
        ToolCallStarted(call=call),
        ToolCallFinished(call_id="call-1", result=ToolResult(content="lookup found merge")),
    ]
    assert events[-2] == MessageDone(text="lookup found merge")


@pytest.mark.asyncio
async def test_a_tool_not_in_the_spec_gets_an_error_result() -> None:
    [events] = await play(FakeScript(default=(CallTool("deploy"),)), "go")
    finished = events[1]
    assert isinstance(finished, ToolCallFinished)
    assert finished.result.is_error
    assert finished.result.content == "There is no tool named 'deploy'. The tools are: lookup."


@pytest.mark.asyncio
async def test_call_ids_count_up_in_a_turn() -> None:
    [events] = await play(FakeScript(default=(CallTool("lookup"), CallTool("lookup"))), "go")
    started = [event.call.id for event in events if isinstance(event, ToolCallStarted)]
    assert started == ["call-1", "call-2"]


@pytest.mark.asyncio
async def test_wait_yields_nothing() -> None:
    [events] = await play(FakeScript(default=(Wait(5), Say("done"))), "go")
    assert [type(event) for event in events] == [TextDelta, MessageDone, TurnEnded]


@pytest.mark.asyncio
async def test_notify_yields_a_notice() -> None:
    [events] = await play(FakeScript(default=(Notify("warning", "Slow today."),)), "go")
    assert events[0] == Notice(level="warning", text="Slow today.")
    assert isinstance(events[1], TurnEnded)


@pytest.mark.asyncio
async def test_fail_ends_the_turn_and_nothing_after_it_runs() -> None:
    script = FakeScript(default=(Fail("rate_limited", "Too many requests."), Say("never")))
    [events] = await play(script, "go")
    error = EngineError(kind="rate_limited", message="Too many requests.", retryable=True)
    assert events == [TurnFailed(error=error)]


@pytest.mark.parametrize(("kind", "retryable"), RETRYABLE_BY_KIND.items())
def test_fail_is_retryable_by_its_kind(kind: str, retryable: bool) -> None:
    assert Fail(kind, "It failed.").error.retryable is retryable  # pyright: ignore[reportArgumentType]


def test_fail_takes_retryable_and_retry_after() -> None:
    error = Fail("unknown", "It failed.", retryable=True, retry_after=2).error
    assert (error.retryable, error.retry_after) == (True, 2)


@pytest.mark.asyncio
async def test_silent_ends_the_turn_with_no_message() -> None:
    [events] = await play(FakeScript(default=(Silent(), Say("never"))), "Please review it now.")
    assert events == [TurnEnded(stop_reason="completed", usage=usage(INPUT_TOKENS, 0))]


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda: Say(" "), "A say's text must not be empty."),
        (lambda: Say("hi", chunk="char"), "chunk must be word, line or whole, got 'char'."),  # pyright: ignore[reportArgumentType]
        (lambda: Say("{nope}"), "{nope} isn't a placeholder"),
        (lambda: CallTool(""), "A call's tool name must not be empty."),
        (lambda: CallTool("x", {"q": "{nope}"}), "{nope} isn't a placeholder"),
        (lambda: CallTool("x", {"q": float("nan")}), "can't represent"),
        (lambda: Wait(-1), "A wait's seconds must be 0 or more, got -1."),
        (lambda: Wait(float("inf")), "A wait's seconds must be 0 or more, got inf."),
        (lambda: Wait("2"), "A wait's seconds must be an int or float, got a str."),  # pyright: ignore[reportArgumentType]
        (lambda: Notify("loud", "hi"), "level must be info or warning, got 'loud'."),  # pyright: ignore[reportArgumentType]
        (lambda: Fail("broken", "x"), "kind must be one of auth_expired,"),  # pyright: ignore[reportArgumentType]
        (lambda: Fail("unknown", "x", retryable="yes"), "retryable must be a bool, got a str."),  # pyright: ignore[reportArgumentType]
        (lambda: Fail("auth_expired", "x", retry_after=1), "retry_after is set, but the error"),
        (lambda: WorkUntilInterrupted(""), "The text of work_until_interrupted must not be"),
    ],
)
def test_an_action_refuses_a_bad_value(make: object, message: str) -> None:
    with pytest.raises((ValueError, TypeError)) as raised:
        make()  # pyright: ignore[reportCallIssue]
    assert message in str(raised.value)
