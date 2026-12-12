"""Each broken engine fails exactly the contract rule it breaks, and passes or skips the rest.

That proves each rule catches what it says, and that no rule fails for a reason that isn't its
own. Each variant runs the whole suite in an inner pytest run, through pytester.
"""

import pytest

from tests.engines.broken_engines import BROKEN

INNER_MODULE = """
import pytest

from horkos.engines.contract import EngineContract, EngineHarness
from tests.engines.broken_engines import BROKEN
from tests.engines.reference_harness import ReferenceHarness


class TestBroken(EngineContract):
    @pytest.fixture
    def harness(self) -> EngineHarness:
        return ReferenceHarness(BROKEN[{name!r}].engine, timeout=0.3)
"""


def rule_name(nodeid: str) -> str:
    """The rule a test id belongs to: its method name, without parameters."""
    return nodeid.split("::")[-1].split("[")[0]


@pytest.mark.parametrize("name", sorted(BROKEN))
def test_broken_engine_fails_only_its_rule(pytester: pytest.Pytester, name: str) -> None:
    pytester.makepyfile(test_broken=INNER_MODULE.format(name=name))
    options = ("-p", "no:asyncio", "-p", "no:cacheprovider")
    # pytest leaves the type of inline_run's `plugins` unknown, so strict mode needs this.
    run = pytester.inline_run(*options)  # pyright: ignore[reportUnknownMemberType]
    reports = run.getreports("pytest_runtest_logreport")
    failed = {rule_name(report.nodeid) for report in reports if report.failed}
    passed = {rule_name(report.nodeid) for report in reports if report.passed}
    assert failed == {BROKEN[name].breaks}, f"{name} {BROKEN[name].how}; failed: {sorted(failed)}"
    assert len(passed) > 20, f"Too few rules passed for {name}: {sorted(passed)}"


def test_a_suite_without_a_harness_fails_every_rule_and_says_why(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        test_forgot="""
from horkos.engines.contract import EngineContract


class TestForgot(EngineContract):
    pass
"""
    )
    result = pytester.runpytest_inprocess("-p", "no:asyncio", "-p", "no:cacheprovider")
    outcomes = result.parseoutcomes()
    assert outcomes.get("errors", 0) > 30, outcomes
    assert "passed" not in outcomes, outcomes
    result.stdout.fnmatch_lines(["*TestForgot must override the harness fixture.*"])
