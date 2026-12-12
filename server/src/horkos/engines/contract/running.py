"""How every rule runs: in its own event loop, under the harness's timeout, with each session it
starts stopped afterwards, even when the rule fails.

Rules are plain test methods that call run_rule(), so the suite needs pytest and nothing else:
no async plugin. Each rule gets a new loop from asyncio.run(), which works the same on Linux,
macOS and Windows.
"""

import asyncio
import contextlib
from collections.abc import AsyncGenerator, Callable, Coroutine, Sequence
from dataclasses import dataclass, field

import pytest

from horkos.engines.contract.handler import RecordingHandler
from horkos.engines.contract.harness import EngineHarness, Scenario, ScenarioSetup
from horkos.engines.events import FINAL_TYPES, MessageDone, TurnEnded
from horkos.engines.protocol import Session, TurnEvents
from horkos.engines.spec import SessionSpec, TurnInput
from horkos.engines.tools import ToolHandler
from horkos.engines.turn_check import Finding, TurnRule, check_turn

type Rule = Callable[[], Coroutine[None, None, None]]


def run_rule(harness: EngineHarness, rule: Rule) -> None:
    """Run `rule` in a new event loop, and fail it if it takes longer than harness.timeout."""

    async def guarded() -> None:
        scope = asyncio.timeout(harness.timeout)
        try:
            async with scope:
                await rule()
        except TimeoutError:
            if not scope.expired():
                raise
            pytest.fail(
                f"The rule didn't finish within {harness.timeout} s: the engine hung, or a turn "
                "that should have ended didn't."
            )

    asyncio.run(guarded())


async def prepare(harness: EngineHarness, scenario: Scenario) -> ScenarioSetup:
    """The harness's setup for `scenario`, or a skip with its reason when it can't provoke it."""
    if reason := harness.unsupported(scenario):
        pytest.skip(f"{scenario.value}: {reason}")
    return await harness.setup(scenario)


@contextlib.asynccontextmanager
async def open_session(
    harness: EngineHarness, setup: ScenarioSetup, spec: SessionSpec | None = None
) -> AsyncGenerator[Session]:
    """Start a session from `spec`, or the setup's own, and stop it on the way out, whatever
    happened. A failing stop() here is ignored: the stop rules test stop() itself."""
    session = await setup.engine.start(spec or setup.spec)
    try:
        yield session
    finally:
        with contextlib.suppress(Exception):
            async with asyncio.timeout(harness.timeout):
                await session.stop()


@dataclass(frozen=True, slots=True)
class Turn:
    """What one turn gave: its events in order, and the exception that escaped it, if one did."""

    events: Sequence[object]
    raised: Exception | None = None
    findings: tuple[Finding, ...] = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "findings", check_turn(self.events))

    def broken(self, rule: TurnRule) -> list[str]:
        """The checker's findings for `rule`, as sentences."""
        return [found.message for found in self.findings if found.rule == rule]

    @property
    def last(self) -> object | None:
        """The last event, or None when there was none."""
        return self.events[-1] if self.events else None

    @property
    def ended(self) -> TurnEnded | None:
        """The TurnEnded event, when the turn has one."""
        return next((each for each in self.events if isinstance(each, TurnEnded)), None)

    @property
    def finals(self) -> list[object]:
        """Every final event, in order."""
        return [each for each in self.events if isinstance(each, FINAL_TYPES)]

    @property
    def reply(self) -> str:
        """Every MessageDone's text, joined with newlines."""
        return "\n".join(each.text for each in self.events if isinstance(each, MessageDone))

    def of_type[T](self, kind: type[T]) -> list[T]:
        """Every event of type `kind`, in order."""
        return [each for each in self.events if isinstance(each, kind)]


async def collect(stream: TurnEvents) -> Turn:
    """Read `stream` to its end and close it. An exception from it is kept, not raised."""
    events: list[object] = []
    async with contextlib.aclosing(stream):
        try:
            async for event in stream:
                events.append(event)
        except Exception as error:  # The rules judge it; collecting must not stop at it.
            return Turn(events, error)
    return Turn(events)


async def run_turn(session: Session, turn_input: TurnInput, tools: ToolHandler) -> Turn:
    """Run one turn of `session` to its end."""
    return await collect(session.turn(turn_input, tools))


def handler_for(scenario: Scenario) -> RecordingHandler:
    """The handler a scenario's turn gets: one that raises for TOOL_RAISES."""
    return RecordingHandler(raises=scenario is Scenario.TOOL_RAISES)


async def scenario_turn(
    harness: EngineHarness, scenario: Scenario
) -> tuple[ScenarioSetup, Turn, RecordingHandler]:
    """Start a session for `scenario`, run its input to the end, and stop the session."""
    setup = await prepare(harness, scenario)
    handler = handler_for(scenario)
    async with open_session(harness, setup) as session:
        turn = await run_turn(session, setup.input, handler)
    return setup, turn, handler


def follow_up(setup: ScenarioSetup, scenario: Scenario) -> TurnInput:
    """The setup's follow-up input, which the harness must give for `scenario`."""
    if setup.follow_up is None:
        pytest.fail(f"The harness gave no follow_up for {scenario.value}, which needs one.")
    return setup.follow_up


def running_tasks() -> set[asyncio.Task[object]]:
    """The tasks of this loop still running, other than the current one."""
    return {task for task in asyncio.all_tasks() if task is not asyncio.current_task()}


async def settle() -> None:
    """Let every task that was told to finish, such as a cancelled one, run to its end."""
    for _ in range(10):
        await asyncio.sleep(0)


class Reader:
    """Reads a turn's stream in a task of its own, as the room does, so the rule's own task can
    interrupt, stop or cancel it meanwhile."""

    def __init__(self, stream: TurnEvents) -> None:
        self.events: list[object] = []
        """Every event read so far, in order."""
        self.first = asyncio.Event()
        """Set once the first event is read."""
        self.task = asyncio.create_task(self._read(stream))
        """The task reading the stream. It ends when the stream does."""

    async def _read(self, stream: TurnEvents) -> None:
        async with contextlib.aclosing(stream):
            async for event in stream:
                self.events.append(event)
                self.first.set()

    async def started(self) -> None:
        """Wait for the first event, or for the stream to end without one."""
        waiting = asyncio.ensure_future(self.first.wait())
        await asyncio.wait({waiting, self.task}, return_when=asyncio.FIRST_COMPLETED)
        waiting.cancel()
        if not self.first.is_set():
            await self.task
            pytest.fail("The long turn ended before it yielded any event.")

    async def finished(self) -> Turn:
        """Wait for the stream to end, and return the turn it gave."""
        await self.task
        return Turn(self.events)

    async def abandon(self) -> None:
        """Stop reading: cancel the task and wait for it to end."""
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)
