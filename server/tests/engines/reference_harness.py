"""ReferenceHarness: provokes each Scenario on the reference engine, or on a broken variant, by
the text of each turn, as a real engine's harness would prompt its model."""

from collections.abc import Callable

from horkos.engines import SessionSpec, ToolSpec, TurnInput
from horkos.engines.contract import TOOL_RESULT_TEXT, EngineHarness, Scenario, ScenarioSetup
from tests.engines.reference_engine import ReferenceEngine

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

COMMANDS = {
    Scenario.TEXT_REPLY: "reply",
    Scenario.TOOL_CALL: "call lookup",
    Scenario.TOOL_RAISES: "call lookup",
    Scenario.UNKNOWN_TOOL: "call missing",
    Scenario.LONG_TURN: "work until interrupted",
    Scenario.RETRYABLE_FAILURE: "fail retryable",
    Scenario.FATAL_FAILURE: "fail fatal",
    Scenario.START_FAILURE: "reply",
    Scenario.EFFORT_LOWERED: "reply",
    Scenario.RESUME: "remember blue-heron",
}
"""The turn text that provokes each scenario."""
FOLLOW_UPS = {Scenario.LONG_TURN: "reply again", Scenario.RESUME: "what do I remember?"}
REPLY_CONTAINS = {Scenario.TOOL_CALL: TOOL_RESULT_TEXT, Scenario.RESUME: "blue-heron"}


class ReferenceHarness(EngineHarness):
    """Makes a new engine of `engine_class` for each setup. Rules time out after `timeout`."""

    def __init__(
        self, engine_class: Callable[..., ReferenceEngine] = ReferenceEngine, timeout: float = 2.0
    ) -> None:
        self.engine_class = engine_class
        self._timeout = timeout

    @property
    def timeout(self) -> float:
        return self._timeout

    def unsupported(self, scenario: Scenario) -> str | None:
        has_efforts = self.engine_class(fail_start=False).info.has_efforts
        if scenario is Scenario.EFFORT_LOWERED and not has_efforts:
            return "this engine has no effort levels to lower."
        return None

    async def setup(self, scenario: Scenario) -> ScenarioSetup:
        engine = self.engine_class(fail_start=scenario is Scenario.START_FAILURE)
        effort = None
        if engine.info.has_efforts:
            effort = "max" if scenario is Scenario.EFFORT_LOWERED else "medium"
        spec = SessionSpec(
            agent_id="reviewer",
            instructions="Review Acme's change for Dana.",
            model="acme-large",
            effort=effort,
            tools=(LOOKUP,),
        )
        follow_up = FOLLOW_UPS.get(scenario)
        return ScenarioSetup(
            engine=engine,
            spec=spec,
            input=TurnInput(text=COMMANDS[scenario]),
            follow_up=TurnInput(text=follow_up) if follow_up else None,
            reply_contains=REPLY_CONTAINS.get(scenario),
        )
