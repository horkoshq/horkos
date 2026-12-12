"""The fake engine passes the whole contract suite, every scenario provoked by a script of its own.

FakeHarness writes, for each Scenario, the script that plays it: the fake engine is told what
its model would do, so it supports every scenario and the harness declares none unsupported.
"""

import pytest

from horkos.engines import EngineError, SessionSpec, ToolSpec, TurnInput
from horkos.engines.contract import (
    TOOL_RESULT_TEXT,
    EngineContract,
    EngineHarness,
    Scenario,
    ScenarioSetup,
)
from horkos.engines.fake import (
    CallTool,
    Fail,
    FakeEngine,
    FakeScript,
    Match,
    Rule,
    Say,
    WorkUntilInterrupted,
)

LOOKUP = ToolSpec(
    name="lookup",
    description="Look up a word in Acme's glossary.",
    input_schema={
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
        "additionalProperties": False,
    },
)
QUOTE_RESULT = (CallTool("lookup", {"query": "{input}"}), Say("The tool said: {last_result}"))

SCRIPTS: dict[Scenario, FakeScript] = {
    Scenario.TEXT_REPLY: FakeScript(),
    Scenario.TOOL_CALL: FakeScript(default=QUOTE_RESULT),
    Scenario.TOOL_RAISES: FakeScript(default=QUOTE_RESULT),
    Scenario.UNKNOWN_TOOL: FakeScript(default=(CallTool("no_such_tool"), Say("{last_result}"))),
    Scenario.LONG_TURN: FakeScript(
        rules=(Rule(when=Match(text_contains="work"), then=(WorkUntilInterrupted(),)),)
    ),
    Scenario.RETRYABLE_FAILURE: FakeScript(
        default=(Fail("rate_limited", "The rate limit was reached.", retry_after=0.01),)
    ),
    Scenario.FATAL_FAILURE: FakeScript(default=(Fail("auth_expired", "The sign-in expired."),)),
    Scenario.START_FAILURE: FakeScript(),
    Scenario.EFFORT_LOWERED: FakeScript(),
    Scenario.RESUME: FakeScript(
        rules=(
            Rule(when=Match(turn=1), then=(Say("Noted."),)),
            Rule(when=Match(turn=2), then=(Say("You asked me to {input} blue-heron."),)),
        )
    ),
}
"""The script that plays each scenario. RESUME's second reply names blue-heron only on turn 2,
which a resumed session reaches only if it continues the first session's conversation."""
INPUTS = {
    Scenario.LONG_TURN: ("work until interrupted", "reply again"),
    Scenario.RESUME: ("remember blue-heron", "remember"),
}
"""The input, and follow-up, of the scenarios whose script reads them."""
REPLY_CONTAINS = {Scenario.TOOL_CALL: TOOL_RESULT_TEXT, Scenario.RESUME: "blue-heron"}
SIGN_IN_EXPIRED = EngineError(kind="auth_expired", message="The sign-in expired.", retryable=False)


class FakeHarness(EngineHarness):
    """A new fake engine, at time scale 0, playing each scenario's script."""

    async def setup(self, scenario: Scenario) -> ScenarioSetup:
        engine = FakeEngine(
            SCRIPTS[scenario],
            time_scale=0,
            effort_cap="low" if scenario is Scenario.EFFORT_LOWERED else None,
            start_failure=SIGN_IN_EXPIRED if scenario is Scenario.START_FAILURE else None,
        )
        spec = SessionSpec(
            agent_id="reviewer",
            instructions="Review Acme's change for Dana.",
            model="fake-balanced",
            effort="high" if scenario is Scenario.EFFORT_LOWERED else "medium",
            tools=(LOOKUP,),
        )
        text, follow_up = INPUTS.get(scenario, ("Please review the change.", None))
        return ScenarioSetup(
            engine=engine,
            spec=spec,
            input=TurnInput(text=text),
            follow_up=TurnInput(text=follow_up) if follow_up else None,
            reply_contains=REPLY_CONTAINS.get(scenario),
        )


class TestFakeEngine(EngineContract):
    @pytest.fixture
    def harness(self) -> EngineHarness:
        return FakeHarness()


def test_the_harness_supports_every_scenario() -> None:
    assert set(SCRIPTS) == set(Scenario)
    assert all(FakeHarness().unsupported(scenario) is None for scenario in Scenario)
