"""The recipes in docs/reference/fake-scripts/: each one reads, and does what its page says."""

import asyncio
import contextlib
from pathlib import Path, PurePath

import pytest

from horkos.config import read_fake_script
from horkos.engines import Notice, SessionSpec, TextDelta, ToolCallFinished, TurnFailed, TurnInput
from horkos.engines.fake import FakeEngine, FakeScript
from horkos.engines.fake import turn as fake_turn
from tests.engines.fake.helpers import Answers, ended, play, replies

RECIPES = Path(__file__).resolve().parents[4] / "docs" / "reference" / "fake-scripts"


def recipe(name: str) -> FakeScript:
    """The recipe `name`, read as horkos config validate reads a script."""
    return read_fake_script(RECIPES / name, shown_as=PurePath(name))


def test_every_recipe_on_the_page_is_a_file_here() -> None:
    page = (RECIPES.parent / "fake-engine.md").read_text(encoding="utf-8")
    files = sorted(path.name for path in RECIPES.glob("*.yaml"))
    assert len(files) == 5
    assert all(f"](fake-scripts/{name})" in page for name in files)


@pytest.mark.asyncio
async def test_never_answers() -> None:
    [events] = await play(recipe("never-answers.yaml"), "Ship it.")
    assert replies(events) == []
    assert ended(events).stop_reason == "completed"


@pytest.mark.asyncio
async def test_slow_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    pauses: list[float] = []

    async def recorded(seconds: float, interrupted: asyncio.Event) -> None:
        pauses.append(seconds)

    monkeypatch.setattr(fake_turn, "sleep", recorded)
    [events] = await play(FakeEngine(recipe("slow-agent.yaml"), time_scale=1), "Ship it.")
    assert pauses[0] == 3
    assert replies(events) == ["Sorry for the wait. Done: Ship it."]


@pytest.mark.asyncio
async def test_rate_limit_then_recover() -> None:
    first, second = await play(recipe("rate-limit-then-recover.yaml"), "Ship it.", "Ship it.")
    [failed] = first
    assert isinstance(failed, TurnFailed)
    assert (failed.error.kind, failed.error.retryable, failed.error.retry_after) == (
        "rate_limited",
        True,
        2,
    )
    assert replies(second) == ["Back to work on: Ship it."]


@pytest.mark.asyncio
async def test_tool_and_quote() -> None:
    handler = Answers()
    [events] = await play(recipe("tool-and-quote.yaml"), "Look up merge", handler=handler)
    assert [call.arguments for call in handler.calls] == [{"query": "Look up merge"}]
    assert [e.result.content for e in events if isinstance(e, ToolCallFinished)] == [
        "lookup found Look up merge"
    ]
    assert replies(events) == ["Let me check.", "The lookup says: lookup found Look up merge"]


@pytest.mark.asyncio
async def test_two_turn_conversation() -> None:
    first, second = await play(recipe("two-turn-conversation.yaml"), "Hi.", "change 18")
    assert replies(first) == ["Hello Dana. Which change should I review?"]
    assert [e.text for e in second if isinstance(e, Notice)] == [
        "The reviewer is reading the change."
    ]
    assert replies(second) == ["Reviewing change 18 now. It looks good to me."]


@pytest.mark.asyncio
async def test_two_turn_conversation_answers_another_agent_by_default() -> None:
    engine = FakeEngine(recipe("two-turn-conversation.yaml"), time_scale=0)
    session = await engine.start(SessionSpec(agent_id="builder", instructions="Build.", model="m"))
    stream = session.turn(TurnInput(text="Hi."), Answers())
    async with contextlib.aclosing(stream):
        text = "".join([e.text async for e in stream if isinstance(e, TextDelta)])
    await session.stop()
    assert text == "(fake) builder received: Hi."
