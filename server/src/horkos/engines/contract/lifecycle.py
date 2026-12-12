"""Rules for a session's life: start, one turn at a time, sessions side by side, and stop."""

import contextlib

import pytest

from horkos.engines.contract.harness import EngineHarness, Scenario
from horkos.engines.contract.running import (
    Reader,
    follow_up,
    handler_for,
    open_session,
    prepare,
    run_rule,
    run_turn,
    running_tasks,
    settle,
)
from horkos.engines.errors import EngineError, SessionBusy, SessionClosed, StartFailed
from horkos.engines.events import TurnEnded


class LifecycleRules:
    """The lifecycle rules. EngineContract runs them with the harness fixture."""

    def test_start_gives_session_id(self, harness: EngineHarness) -> None:
        """start() returns a session whose id is a non-empty string, known before any turn."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.TEXT_REPLY)
            async with open_session(harness, setup) as session:
                found: object = session.id
                assert isinstance(found, str), f"The session's id is a {type(found).__name__}."
                assert found.strip(), f"The session's id is {found!r}: it must not be empty."

        run_rule(harness, rule)

    def test_start_failure_raises_start_failed(self, harness: EngineHarness) -> None:
        """When the engine can't start a session, start() raises StartFailed holding an
        EngineError, never another exception."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.START_FAILURE)
            try:
                session = await setup.engine.start(setup.spec)
            except Exception as error:  # The rule judges which exception it was.
                raised: Exception = error
            else:
                with contextlib.suppress(Exception):
                    await session.stop()
                pytest.fail("start() started a session in the start_failure scenario.")
            assert isinstance(raised, StartFailed), f"start() raised {raised!r}, not StartFailed."
            assert isinstance(raised.error, EngineError), "StartFailed holds no EngineError."

        run_rule(harness, rule)

    def test_stop_twice_is_harmless(self, harness: EngineHarness) -> None:
        """stop() can be called twice: the second call returns and raises nothing."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.TEXT_REPLY)
            async with open_session(harness, setup) as session:
                await session.stop()
                await session.stop()

        run_rule(harness, rule)

    def test_turn_after_stop_raises_closed(self, harness: EngineHarness) -> None:
        """After stop(), turn() raises SessionClosed at once, before any event."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.TEXT_REPLY)
            async with open_session(harness, setup) as session:
                await session.stop()
                with pytest.raises(SessionClosed):
                    await session.turn(setup.input, handler_for(Scenario.TEXT_REPLY)).aclose()

        run_rule(harness, rule)

    def test_second_turn_raises_busy(self, harness: EngineHarness) -> None:
        """While a turn runs, turn() on the same session raises SessionBusy at once."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.LONG_TURN)
            handler = handler_for(Scenario.LONG_TURN)
            async with open_session(harness, setup) as session:
                reader = Reader(session.turn(setup.input, handler))
                await reader.started()
                with pytest.raises(SessionBusy):
                    await session.turn(follow_up(setup, Scenario.LONG_TURN), handler).aclose()
                await reader.abandon()

        run_rule(harness, rule)

    def test_sessions_run_independently(self, harness: EngineHarness) -> None:
        """Two sessions of one engine run turns at the same time: one's running turn never
        blocks the other's."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.LONG_TURN)
            handler = handler_for(Scenario.LONG_TURN)
            async with open_session(harness, setup) as first, open_session(harness, setup) as other:
                reader = Reader(first.turn(setup.input, handler))
                await reader.started()
                turn = await run_turn(other, follow_up(setup, Scenario.LONG_TURN), handler)
                assert turn.ended, f"The other session's turn didn't end well: {turn.last!r}."
                await reader.abandon()

        run_rule(harness, rule)

    def test_stop_ends_running_turn(self, harness: EngineHarness) -> None:
        """stop() during a turn ends it: its stream ends with TurnEnded, stop_reason
        interrupted, as its last event."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.LONG_TURN)
            async with open_session(harness, setup) as session:
                reader = Reader(session.turn(setup.input, handler_for(Scenario.LONG_TURN)))
                await reader.started()
                await session.stop()
                turn = await reader.finished()
            last = turn.last
            assert isinstance(last, TurnEnded), f"The stopped turn ended with {last!r}."
            assert last.stop_reason == "interrupted", f"Its stop_reason is {last.stop_reason}."

        run_rule(harness, rule)

    def test_stop_frees_everything(self, harness: EngineHarness) -> None:
        """After stop() returns, no task the session started is still running."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.TEXT_REPLY)
            before = running_tasks()
            async with open_session(harness, setup) as session:
                await run_turn(session, setup.input, handler_for(Scenario.TEXT_REPLY))
                await session.stop()
                await settle()
                left = running_tasks() - before
                assert not left, f"After stop(), these tasks still run: {sorted(map(str, left))}."

        run_rule(harness, rule)
