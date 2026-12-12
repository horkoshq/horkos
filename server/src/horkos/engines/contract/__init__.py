"""The contract suite: the shared tests that prove an engine implements horkos.engines correctly.

Every rule is one test method whose docstring states the rule. To run them against an engine,
write a harness that makes the engine provoke each Scenario, and subclass EngineContract in a
test module with a `harness` fixture that returns it:

    import pytest
    from horkos.engines.contract import EngineContract, EngineHarness

    class TestAcmeEngine(EngineContract):
        @pytest.fixture
        def harness(self) -> EngineHarness:
            return AcmeHarness()

pytest then runs every rule against the engine. A rule whose scenario the harness declares
unsupported, or whose feature the engine's info says it lacks, skips with the reason. Each rule
runs in its own event loop under the harness's timeout, and stops every session it starts.

This package imports pytest, so only tests may import it: horkos.engines never does. It needs no
async test plugin. See docs/reference/engines.md for a full example.
"""

import pytest

from horkos.engines.contract.failures import FailureRules
from horkos.engines.contract.handler import HANDLER_ERROR_TEXT, TOOL_RESULT_TEXT
from horkos.engines.contract.harness import (
    DEFAULT_TIMEOUT,
    EngineHarness,
    Scenario,
    ScenarioSetup,
)
from horkos.engines.contract.lifecycle import LifecycleRules
from horkos.engines.contract.settings_rules import SettingsRules
from horkos.engines.contract.tool_rules import ToolRules
from horkos.engines.contract.turns import TurnRules
from horkos.engines.contract.usage_rules import UsageRules


class EngineContract(LifecycleRules, SettingsRules, TurnRules, ToolRules, FailureRules, UsageRules):
    """Every contract rule, as a test class. Subclass it, as a class whose name starts with
    Test, and override the `harness` fixture."""

    @pytest.fixture
    def harness(self) -> EngineHarness:
        """The harness for the engine under test. Every subclass overrides it."""
        pytest.fail(f"{type(self).__name__} must override the harness fixture.")


__all__ = [
    "DEFAULT_TIMEOUT",
    "HANDLER_ERROR_TEXT",
    "TOOL_RESULT_TEXT",
    "EngineContract",
    "EngineHarness",
    "Scenario",
    "ScenarioSetup",
]
