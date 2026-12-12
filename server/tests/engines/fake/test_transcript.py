from horkos.engines import ToolCall, ToolResult
from horkos.engines.fake import (
    InputReceived,
    SessionStarted,
    SessionStopped,
    ToolReturned,
    Transcript,
    TurnInterrupted,
)

STARTED = SessionStarted(
    session="fake-1",
    agent="reviewer",
    model="fake-deep",
    effort="high",
    tools=("lookup",),
    instructions="Review it.",
)
CALL = ToolCall(id="call-1", name="lookup", arguments={})
TRANSCRIPT = Transcript(
    [
        STARTED,
        InputReceived(session="fake-1", agent="reviewer", text="first"),
        InputReceived(session="fake-2", agent="builder", text="build"),
        ToolReturned(session="fake-1", agent="reviewer", call=CALL, result=ToolResult(content="")),
        TurnInterrupted(session="fake-1", agent="reviewer"),
        InputReceived(session="fake-1", agent="reviewer", text="second"),
        SessionStopped(session="fake-1", agent="reviewer"),
    ]
)


def test_for_agent_keeps_one_agents_records_in_order() -> None:
    mine = TRANSCRIPT.for_agent("reviewer")
    assert isinstance(mine, Transcript)
    assert [type(record) for record in mine] == [
        SessionStarted,
        InputReceived,
        ToolReturned,
        TurnInterrupted,
        InputReceived,
        SessionStopped,
    ]


def test_inputs_are_every_turns_text_in_order() -> None:
    assert TRANSCRIPT.inputs() == ["first", "build", "second"]
    assert TRANSCRIPT.for_agent("reviewer").inputs() == ["first", "second"]


def test_a_transcript_is_a_list() -> None:
    assert TRANSCRIPT[0] == STARTED
    assert Transcript([STARTED]) == [STARTED]
    assert STARTED.resumed_from is None
