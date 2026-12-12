"""Rules for the shape of every turn: event types, the one final event, and messages."""

import pytest

from horkos.engines.contract.harness import EngineHarness, Scenario
from horkos.engines.contract.running import run_rule, scenario_turn
from horkos.engines.events import TurnEnded

NORMAL = (Scenario.TEXT_REPLY, Scenario.TOOL_CALL, Scenario.TOOL_RAISES, Scenario.UNKNOWN_TOOL)
"""The scenarios whose turns end on their own, without a failure: each shape rule runs on all."""


class TurnRules:
    """The turn shape rules. EngineContract runs them with the harness fixture."""

    @pytest.mark.parametrize("scenario", NORMAL)
    def test_events_are_engine_events(self, harness: EngineHarness, scenario: Scenario) -> None:
        """Every event a turn yields is one of the EngineEvent types."""

        async def rule() -> None:
            _, turn, _ = await scenario_turn(harness, scenario)
            assert not (found := turn.broken("event_type")), " ".join(found)

        run_rule(harness, rule)

    @pytest.mark.parametrize("scenario", NORMAL)
    def test_one_final_event_last(self, harness: EngineHarness, scenario: Scenario) -> None:
        """A turn's last event is TurnEnded or TurnFailed, and there is exactly one."""

        async def rule() -> None:
            _, turn, _ = await scenario_turn(harness, scenario)
            found = turn.broken("final_event")
            if turn.raised is not None:
                found.append(f"The stream raised {turn.raised!r} instead of ending.")
            assert not found, " ".join(found)

        run_rule(harness, rule)

    @pytest.mark.parametrize("scenario", NORMAL)
    def test_deltas_join_to_message(self, harness: EngineHarness, scenario: Scenario) -> None:
        """A message's text deltas, joined, equal its MessageDone text, and every delta is
        followed by the MessageDone of its message."""

        async def rule() -> None:
            _, turn, _ = await scenario_turn(harness, scenario)
            assert not (found := turn.broken("message")), " ".join(found)

        run_rule(harness, rule)

    def test_reply_ends_completed(self, harness: EngineHarness) -> None:
        """A turn that replies and ends on its own ends with TurnEnded, stop_reason completed,
        and its reply in a MessageDone."""

        async def rule() -> None:
            _, turn, _ = await scenario_turn(harness, Scenario.TEXT_REPLY)
            assert turn.reply.strip(), "The turn has no MessageDone with the reply."
            last = turn.last
            assert isinstance(last, TurnEnded), f"The turn ended with {last!r}, not TurnEnded."
            assert last.stop_reason == "completed", f"stop_reason is {last.stop_reason}."

        run_rule(harness, rule)
