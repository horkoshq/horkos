"""Rules for what a session runs at: the applied model and effort, effort levels, and resume."""

import contextlib
import dataclasses

import pytest

from horkos.engines.contract.harness import EngineHarness, Scenario, ScenarioSetup
from horkos.engines.contract.running import (
    follow_up,
    handler_for,
    open_session,
    prepare,
    run_rule,
    run_turn,
)
from horkos.engines.errors import SpecRefused
from horkos.engines.events import Notice
from horkos.engines.spec import SessionSpec


async def _refuses(setup: ScenarioSetup, spec: SessionSpec) -> None:
    """start(spec) raises SpecRefused. A session it starts anyway is stopped before failing."""
    try:
        session = await setup.engine.start(spec)
    except SpecRefused:
        return
    with contextlib.suppress(Exception):
        await session.stop()
    pytest.fail("start() accepted the spec instead of raising SpecRefused.")


class SettingsRules:
    """The settings rules. EngineContract runs them with the harness fixture."""

    def test_applied_settings_match_spec(self, harness: EngineHarness) -> None:
        """A session's applied model and effort are the spec's, unless its first turn has a
        Notice that explains the difference."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.TEXT_REPLY)
            async with open_session(harness, setup) as session:
                applied = session.applied
                turn = await run_turn(session, setup.input, handler_for(Scenario.TEXT_REPLY))
            wanted = (setup.spec.model, setup.spec.effort)
            if (applied.model, applied.effort) != wanted and not turn.of_type(Notice):
                pytest.fail(
                    f"The session runs {applied.model} at effort {applied.effort}, but the spec "
                    f"asked for {wanted[0]} at {wanted[1]}, and no Notice says why."
                )

        run_rule(harness, rule)

    def test_lowered_effort_is_shown(self, harness: EngineHarness) -> None:
        """When the engine lowers the effort, applied shows the level it really runs at, and
        the first turn has a Notice saying so."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.EFFORT_LOWERED)
            if not setup.engine.info.has_efforts:
                pytest.skip("The engine has no effort levels (info.has_efforts is false).")
            async with open_session(harness, setup) as session:
                applied = session.applied
                turn = await run_turn(session, setup.input, handler_for(Scenario.EFFORT_LOWERED))
            assert applied.effort != setup.spec.effort, (
                f"applied.effort is {applied.effort}, the spec's, but the engine lowers it: "
                "applied must show the level the session really runs at."
            )
            assert turn.of_type(Notice), "The effort was lowered, but no Notice says so."

        run_rule(harness, rule)

    def test_effort_refused_without_levels(self, harness: EngineHarness) -> None:
        """An engine with no effort levels refuses, with SpecRefused, a spec that sets one."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.TEXT_REPLY)
            if setup.engine.info.has_efforts:
                pytest.skip("The engine has effort levels (info.has_efforts is true).")
            await _refuses(setup, dataclasses.replace(setup.spec, effort="high"))

        run_rule(harness, rule)

    def test_resume_refused_without_support(self, harness: EngineHarness) -> None:
        """An engine that can't resume refuses, with SpecRefused, a spec with a resume id."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.TEXT_REPLY)
            if setup.engine.info.can_resume:
                pytest.skip("The engine can resume (info.can_resume is true).")
            async with open_session(harness, setup) as earlier:
                await run_turn(earlier, setup.input, handler_for(Scenario.TEXT_REPLY))
                earlier_id = earlier.id
            resumed = dataclasses.replace(setup.spec, resume_from=earlier_id)
            await _refuses(setup, resumed)

        run_rule(harness, rule)

    def test_resume_continues_session(self, harness: EngineHarness) -> None:
        """A session started with resume_from set to an earlier session's id continues it: its
        turn ends with TurnEnded, and its reply shows what the earlier session was told."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.RESUME)
            if not setup.engine.info.can_resume:
                pytest.skip("The engine can't resume (info.can_resume is false).")
            handler = handler_for(Scenario.RESUME)
            async with open_session(harness, setup) as earlier:
                await run_turn(earlier, setup.input, handler)
                earlier_id = earlier.id
            resumed = dataclasses.replace(setup.spec, resume_from=earlier_id)
            async with open_session(harness, setup, resumed) as session:
                turn = await run_turn(session, follow_up(setup, Scenario.RESUME), handler)
            assert turn.ended, f"The resumed turn didn't end with TurnEnded: {turn.last!r}."
            if setup.reply_contains is not None:
                assert setup.reply_contains in turn.reply, (
                    f"The resumed reply {turn.reply!r} doesn't contain {setup.reply_contains!r}."
                )

        run_rule(harness, rule)
