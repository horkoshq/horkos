"""turn_check.py: check_turn() passes a sound turn and names each broken rule."""

from collections.abc import Sequence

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
    check_turn,
)

CALL = ToolCall(id="call-1", name="lookup", arguments={"query": "acme"})
STARTED = ToolCallStarted(call=CALL)
FINISHED = ToolCallFinished(call_id="call-1", result=ToolResult(content="found"))
ENDED = TurnEnded(stop_reason="completed", usage=Usage(input_tokens=3, output_tokens=2))
FAILED = TurnFailed(error=EngineError(kind="network", message="Dropped.", retryable=True))


def deltas(*texts: str) -> list[object]:
    return [TextDelta(text=text) for text in texts]


def broken(events: Sequence[object]) -> list[tuple[str, int | None, str]]:
    return [(found.rule, found.index, found.message) for found in check_turn(events)]


@pytest.mark.parametrize(
    "events",
    [
        [
            Notice(level="info", text="Started."),
            *deltas("Hel", "lo"),
            MessageDone(text="Hello"),
            ENDED,
        ],
        [STARTED, FINISHED, MessageDone(text="Done."), ENDED],
        [MessageDone(text="No deltas, no streaming."), ENDED],
        [*deltas("a"), MessageDone(text="a"), *deltas("b"), MessageDone(text="b"), ENDED],
        [FAILED],
    ],
)
def test_a_sound_turn_has_no_findings(events: list[object]) -> None:
    assert check_turn(events) == ()


def test_an_object_that_isnt_an_event() -> None:
    assert broken(["hello", ENDED]) == [("event_type", 0, "A str isn't an event.")]


def test_no_final_event() -> None:
    assert broken([MessageDone(text="Hi")]) == [
        (
            "final_event",
            None,
            "The turn has no final event: it must end with TurnEnded or TurnFailed.",
        )
    ]


def test_two_final_events() -> None:
    assert broken([ENDED, FAILED]) == [
        ("final_event", 1, "The turn has 2 final events, at 0, 1: it must have one.")
    ]


def test_an_event_after_the_final_one() -> None:
    assert broken([ENDED, MessageDone(text="late")]) == [
        (
            "final_event",
            1,
            "A MessageDone comes after the final event: the final event must be the last.",
        )
    ]


def test_deltas_that_dont_join_to_their_message() -> None:
    assert broken([*deltas("Hel", "lo"), MessageDone(text="Help"), ENDED]) == [
        ("message", 2, "MessageDone has 'Help', but its deltas join to 'Hello'.")
    ]


def test_deltas_left_without_a_message() -> None:
    events = [MessageDone(text="a"), *deltas("b", "c"), ENDED]
    assert broken(events) == [
        ("message", 1, "These deltas have no MessageDone: every message must end with one.")
    ]


def test_a_finish_before_its_start() -> None:
    assert broken([FINISHED, STARTED, ENDED]) == [
        ("tool_call", 0, "Tool call call-1 finishes, but no open call has that id."),
        ("tool_call", 1, "Tool call call-1 never finishes: every started call needs a result."),
    ]


def test_a_call_id_used_twice() -> None:
    assert broken([STARTED, FINISHED, STARTED, FINISHED, ENDED]) == [
        ("tool_call", 2, "Tool call call-1 starts twice: each call needs its own id.")
    ]


def test_a_call_left_open() -> None:
    assert broken([STARTED, FAILED]) == [
        ("tool_call", 0, "Tool call call-1 never finishes: every started call needs a result.")
    ]


def test_a_turn_ended_without_usage() -> None:
    ended = TurnEnded(stop_reason="completed", usage=Usage())
    object.__setattr__(ended, "usage", None)
    assert broken([ended]) == [
        ("usage", 0, "TurnEnded has no Usage: every ended turn reports what it used.")
    ]


def test_a_negative_usage() -> None:
    usage = Usage(input_tokens=3)
    object.__setattr__(usage, "output_tokens", -2)
    assert broken([TurnEnded(stop_reason="completed", usage=usage)]) == [
        ("usage", 0, "TurnEnded's usage has a negative output_tokens.")
    ]
