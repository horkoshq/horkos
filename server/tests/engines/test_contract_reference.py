"""The reference engine passes the whole contract suite, so every rule can be kept.

Two more runs show what the rules allow: an engine without the optional features skips each
feature rule with its reason, and is held to refusing those features instead; an engine that
stops its session when a stream is closed early passes too.
"""

import asyncio
from collections.abc import AsyncGenerator

import pytest

from horkos.engines import EngineEvent, EngineInfo, TurnStream
from horkos.engines.contract import (
    DEFAULT_TIMEOUT,
    EngineContract,
    EngineHarness,
    Scenario,
    ScenarioSetup,
)
from tests.engines.reference_engine import ReferenceEngine, ReferenceSession
from tests.engines.reference_harness import ReferenceHarness


class TestReferenceEngine(EngineContract):
    @pytest.fixture
    def harness(self) -> EngineHarness:
        return ReferenceHarness()


class PlainEngine(ReferenceEngine):
    """The reference engine with no effort levels, no resume and no interrupt."""

    INFO = EngineInfo(kind="plain", has_efforts=False, can_resume=False, can_interrupt=False)


class TestPlainEngine(EngineContract):
    @pytest.fixture
    def harness(self) -> EngineHarness:
        return ReferenceHarness(PlainEngine)


class StopOnCloseSession(ReferenceSession):
    """Stops the whole session when a turn's stream is closed early, which the rules allow."""

    def stream(self, events: AsyncGenerator[EngineEvent], stop_early: asyncio.Event) -> TurnStream:
        def free() -> None:
            if self._running is stop_early:
                self._closed = True
            self.free(stop_early)

        return TurnStream(events, free)


class StopOnCloseEngine(ReferenceEngine):
    SESSION = StopOnCloseSession


class TestStopOnCloseEngine(EngineContract):
    @pytest.fixture
    def harness(self) -> EngineHarness:
        return ReferenceHarness(StopOnCloseEngine)


class OnlySetup(EngineHarness):
    async def setup(self, scenario: Scenario) -> ScenarioSetup:
        raise NotImplementedError


def test_a_harness_inherits_the_defaults() -> None:
    assert OnlySetup().timeout == DEFAULT_TIMEOUT
    assert OnlySetup().unsupported(Scenario.RESUME) is None
