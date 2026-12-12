"""Rules for usage: every ended turn reports it, and a session's usage is their sum."""

from typing import cast

import pytest

from horkos.engines.contract.harness import EngineHarness, Scenario
from horkos.engines.contract.running import (
    handler_for,
    open_session,
    prepare,
    run_rule,
    run_turn,
    scenario_turn,
)
from horkos.engines.contract.turns import NORMAL
from horkos.engines.usage import Usage


class UsageRules:
    """The usage rules. EngineContract runs them with the harness fixture."""

    @pytest.mark.parametrize("scenario", NORMAL)
    def test_usage_on_every_turn_ended(self, harness: EngineHarness, scenario: Scenario) -> None:
        """Every TurnEnded reports the turn's usage as a Usage, with no negative number."""

        async def rule() -> None:
            _, turn, _ = await scenario_turn(harness, scenario)
            assert not (found := turn.broken("usage")), " ".join(found)

        run_rule(harness, rule)

    def test_session_usage_is_the_sum(self, harness: EngineHarness) -> None:
        """A session's usage starts at zero, and after each turn is the sum of the usage its
        TurnEnded events reported."""

        async def rule() -> None:
            setup = await prepare(harness, Scenario.TEXT_REPLY)
            handler = handler_for(Scenario.TEXT_REPLY)
            async with open_session(harness, setup) as session:
                assert session.usage == Usage(), f"A new session's usage is {session.usage!r}."
                total = Usage()
                for number in (1, 2):
                    turn = await run_turn(session, setup.input, handler)
                    reported = cast(object, turn.ended.usage if turn.ended else None)
                    if isinstance(reported, Usage):  # The usage rule judges a missing one.
                        total += reported
                    assert session.usage == total, (
                        f"After turn {number}, session.usage is {session.usage!r}, but its "
                        f"turns reported {total!r} in all."
                    )

        run_rule(harness, rule)
