"""Rules for failures and early ends: failed turns, interrupt, closing a stream, cancelling."""

import asyncio

import pytest

from horkos.engines.contract.harness import EngineHarness, Scenario
from horkos.engines.contract.running import (
    Reader,
    Turn,
    follow_up,
    handler_for,
    open_session,
    prepare,
    run_rule,
    run_turn,
    running_tasks,
    scenario_turn,
    settle,
)
from horkos.engines.errors import SessionClosed
from horkos.engines.events import TurnEnded, TurnFailed
from horkos.engines.protocol import Session
from horkos.engines.spec import TurnInput
from horkos.engines.tools import ToolHandler


def _failed_as_event(turn: Turn, retryable: bool) -> None:
    """The turn ended with one TurnFailed whose error is `retryable`, and nothing escaped."""
    assert turn.raised is None, f"The stream raised {turn.raised!r} instead of TurnFailed."
    assert not turn.findings, " ".join(found.message for found in turn.findings)
    last = turn.last
    assert isinstance(last, TurnFailed), f"The failing turn ended with {last!r}, not TurnFailed."
    assert last.error.retryable is retryable, f"The error's retryable is {last.error.retryable}."


async def _next_turn_works(session: Session, turn_input: TurnInput, tools: ToolHandler) -> None:
    """The session's next turn ends with TurnEnded, or raises SessionClosed if it was stopped."""
    try:
        turn = await run_turn(session, turn_input, tools)
    except SessionClosed:
        return
    assert turn.ended, f"The next turn didn't end with TurnEnded, but {turn.last!r}."


class FailureRules:
    """The failure and early-end rules. EngineContract runs them with the harness fixture."""

    def test_retryable_failure_is_an_event(self, harness: EngineHarness) -> None:
        """A failure that retrying could fix ends the turn with TurnFailed, retryable set, as
        its one final event: never an exception, never silence."""

        async def rule() -> None:
            _, turn, _ = await scenario_turn(harness, Scenario.RETRYABLE_FAILURE)
            _failed_as_event(turn, retryable=True)

        run_rule(harness, rule)

    def test_fatal_failure_is_an_event(self, harness: EngineHarness) -> None:
        """A failure that retrying can't fix ends the turn with TurnFailed, retryable not set,
        as its one final event: never an exception, never silence."""

        async def rule() -> None:
            _, turn, _ = await scenario_turn(harness, Scenario.FATAL_FAILURE)
            _failed_as_event(turn, retryable=False)

        run_rule(harness, rule)

    def test_interrupt_ends_turn(self, harness: EngineHarness) -> None:
        """interrupt() during a turn ends it within the timeout, with TurnEnded and stop_reason
        interrupted as its last event, and the session's next turn works."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.LONG_TURN)
            if not setup.engine.info.can_interrupt:
                pytest.skip("The engine can't interrupt a turn (info.can_interrupt is false).")
            handler = handler_for(Scenario.LONG_TURN)
            async with open_session(harness, setup) as session:
                reader = Reader(session.turn(setup.input, handler))
                await reader.started()
                await session.interrupt()
                turn = await reader.finished()
                last = turn.last
                assert isinstance(last, TurnEnded), f"The interrupted turn ended with {last!r}."
                assert last.stop_reason == "interrupted", f"Its stop_reason is {last.stop_reason}."
                await _next_turn_works(session, follow_up(setup, Scenario.LONG_TURN), handler)

        run_rule(harness, rule)

    def test_interrupt_without_turn_is_harmless(self, harness: EngineHarness) -> None:
        """interrupt() with no turn running returns and changes nothing: the next turn isn't
        cut short by it."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.TEXT_REPLY)
            async with open_session(harness, setup) as session:
                await session.interrupt()
                turn = await run_turn(session, setup.input, handler_for(Scenario.TEXT_REPLY))
            ended = turn.ended
            assert ended, f"The turn after an idle interrupt() ended with {turn.last!r}."
            assert ended.stop_reason != "interrupted", "An idle interrupt() cut the next turn."

        run_rule(harness, rule)

    def test_closing_stream_early_frees_session(self, harness: EngineHarness) -> None:
        """Closing a turn's stream with aclose() after its first event ends the turn: no task it
        started keeps running, and the next turn works, or raises SessionClosed."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.LONG_TURN)
            handler = handler_for(Scenario.LONG_TURN)
            async with open_session(harness, setup) as session:
                before = running_tasks()
                stream = session.turn(setup.input, handler)
                await anext(stream)
                await stream.aclose()
                await settle()
                left = running_tasks() - before
                for task in left:
                    task.cancel()
                assert not left, f"After aclose(), these tasks still run: {sorted(map(str, left))}."
                await _next_turn_works(session, follow_up(setup, Scenario.LONG_TURN), handler)

        run_rule(harness, rule)

    def test_closing_unstarted_stream_frees_session(self, harness: EngineHarness) -> None:
        """Closing a turn's stream before reading any event ends the turn too: the next turn
        works, or raises SessionClosed, and never SessionBusy."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.LONG_TURN)
            handler = handler_for(Scenario.LONG_TURN)
            async with open_session(harness, setup) as session:
                await session.turn(setup.input, handler).aclose()
                await _next_turn_works(session, follow_up(setup, Scenario.LONG_TURN), handler)

        run_rule(harness, rule)

    def test_cancelling_reader_propagates(self, harness: EngineHarness) -> None:
        """Cancelling the task that reads a turn raises CancelledError in it, never a
        TurnFailed in its place, and the session's next turn works."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.LONG_TURN)
            handler = handler_for(Scenario.LONG_TURN)
            async with open_session(harness, setup) as session:
                reader = Reader(session.turn(setup.input, handler))
                await reader.started()
                reader.task.cancel()
                outcome = (await asyncio.gather(reader.task, return_exceptions=True))[0]
                assert isinstance(outcome, asyncio.CancelledError), (
                    f"The cancelled reader ended with {outcome!r}, after reading "
                    f"{reader.events[1:]!r}: the engine swallowed the cancellation."
                )
                await _next_turn_works(session, follow_up(setup, Scenario.LONG_TURN), handler)

        run_rule(harness, rule)
