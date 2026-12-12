"""Rules for tool calls: they pair up, reach the handler, return its result, and survive errors."""

import pytest

from horkos.engines.contract.handler import HANDLER_ERROR_TEXT, TOOL_RESULT
from horkos.engines.contract.harness import EngineHarness, Scenario
from horkos.engines.contract.running import run_rule, scenario_turn
from horkos.engines.contract.schema_check import schema_problems
from horkos.engines.events import ToolCallFinished, ToolCallStarted

TOOL_SCENARIOS = (Scenario.TOOL_CALL, Scenario.TOOL_RAISES, Scenario.UNKNOWN_TOOL)


class ToolRules:
    """The tool call rules. EngineContract runs them with the harness fixture."""

    @pytest.mark.parametrize("scenario", TOOL_SCENARIOS)
    def test_tool_calls_pair_up(self, harness: EngineHarness, scenario: Scenario) -> None:
        """Each ToolCallFinished follows the ToolCallStarted with its id, and every started call
        finishes before the turn ends."""

        async def rule() -> None:
            _, turn, _ = await scenario_turn(harness, scenario)
            assert turn.of_type(ToolCallStarted), "The model called no tool in this scenario."
            assert not (found := turn.broken("tool_call")), " ".join(found)

        run_rule(harness, rule)

    def test_tool_call_reaches_handler(self, harness: EngineHarness) -> None:
        """When the model calls a tool, the handler gets that very call, with a name the spec
        declares and arguments valid against the tool's input schema."""

        async def rule() -> None:
            setup, turn, handler = await scenario_turn(harness, Scenario.TOOL_CALL)
            started = [event.call for event in turn.of_type(ToolCallStarted)]
            assert started, "The model called no tool in the tool_call scenario."
            assert handler.calls == started, (
                f"The handler got {handler.calls!r}, but the turn started {started!r}."
            )
            for call in handler.calls:
                tool = setup.spec.tool(call.name)
                assert tool is not None, f"The handler got a call to {call.name}, not in the spec."
                problems = schema_problems(dict(call.arguments), tool.input_schema)
                assert not problems, f"Call {call.id} to {call.name}: {' '.join(problems)}"

        run_rule(harness, rule)

    def test_tool_result_goes_back(self, harness: EngineHarness) -> None:
        """The handler's result goes back unchanged: ToolCallFinished carries exactly it, and
        the reply shows it when the harness says the model repeats it."""

        async def rule() -> None:
            setup, turn, _ = await scenario_turn(harness, Scenario.TOOL_CALL)
            finished = turn.of_type(ToolCallFinished)
            assert finished, "No tool call finished in the tool_call scenario."
            for event in finished:
                assert event.result == TOOL_RESULT, (
                    f"Call {event.call_id} finished with {event.result!r}, not the handler's "
                    f"result {TOOL_RESULT!r}."
                )
            if setup.reply_contains is not None:
                assert setup.reply_contains in turn.reply, (
                    f"The reply {turn.reply!r} doesn't show the tool's result."
                )

        run_rule(harness, rule)

    def test_raising_handler_gives_error_result(self, harness: EngineHarness) -> None:
        """A handler that raises gives the model an error result holding the exception's
        message, and the turn goes on to end with TurnEnded."""

        async def rule() -> None:
            _, turn, handler = await scenario_turn(harness, Scenario.TOOL_RAISES)
            assert handler.calls, "The handler was never called in the tool_raises scenario."
            for event in turn.of_type(ToolCallFinished):
                result = event.result
                assert result.is_error, f"Call {event.call_id}'s result isn't an error."
                assert HANDLER_ERROR_TEXT in result.content, (
                    f"The error result {result.content!r} doesn't hold the handler's message."
                )
            assert turn.raised is None, f"The stream raised {turn.raised!r}."
            assert turn.ended, f"The turn didn't end with TurnEnded, but {turn.last!r}."

        run_rule(harness, rule)

    def test_unknown_tool_gives_error_result(self, harness: EngineHarness) -> None:
        """A call to a tool the spec doesn't declare gets an error result without reaching the
        handler, and the turn goes on to end with TurnEnded."""

        async def rule() -> None:
            setup, turn, handler = await scenario_turn(harness, Scenario.UNKNOWN_TOOL)
            unknown = {
                event.call.id
                for event in turn.of_type(ToolCallStarted)
                if setup.spec.tool(event.call.name) is None
            }
            assert unknown, "The model called no unknown tool in the unknown_tool scenario."
            reached = [call.name for call in handler.calls if call.id in unknown]
            assert not reached, f"The handler got calls to unknown tools: {reached}."
            for event in turn.of_type(ToolCallFinished):
                if event.call_id in unknown:
                    assert event.result.is_error, f"Unknown call {event.call_id} got no error."
            assert turn.ended, f"The turn didn't end with TurnEnded, but {turn.last!r}."

        run_rule(harness, rule)
