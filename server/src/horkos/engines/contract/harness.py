"""EngineHarness, what an engine's tests implement to run the contract suite, and Scenario, the
situations the suite asks a harness to provoke.

A harness knows how to make its engine do each thing: a scripted engine is told to, a real one
is given a prompt or a recorded fixture. The suite only says what situation it needs, then
checks what the engine did.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from horkos.engines.protocol import Engine
from horkos.engines.spec import SessionSpec, TurnInput

DEFAULT_TIMEOUT = 10.0
"""Seconds each rule may take before it fails as hung, unless a harness says otherwise."""


class Scenario(StrEnum):
    """A situation the harness provokes. Each says what the engine's model must do in the
    turn that ScenarioSetup.input starts."""

    TEXT_REPLY = "text_reply"
    """Reply with text and no tool call, then end the turn on its own."""
    TOOL_CALL = "tool_call"
    """Call one of the spec's tools with arguments valid against its schema, then reply."""
    TOOL_RAISES = "tool_raises"
    """Call one of the spec's tools, as TOOL_CALL. The suite's handler raises this time."""
    UNKNOWN_TOOL = "unknown_tool"
    """Call a tool whose name isn't in the spec."""
    LONG_TURN = "long_turn"
    """Yield at least one event, then keep working until interrupted or stopped. Needs a
    follow_up input that ends on its own."""
    RETRYABLE_FAILURE = "retryable_failure"
    """Fail in a way that retrying later could fix, such as a rate limit."""
    FATAL_FAILURE = "fatal_failure"
    """Fail in a way that retrying can't fix, such as an expired sign-in."""
    START_FAILURE = "start_failure"
    """Fail in start() itself, such as with an expired sign-in."""
    EFFORT_LOWERED = "effort_lowered"
    """Start from a spec whose effort the engine lowers, such as above its model's highest."""
    RESUME = "resume"
    """Run `input` in a session, then, in a new session resumed from it, run `follow_up`, whose
    reply shows it remembers the first turn."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ScenarioSetup:
    """What the suite needs to run one scenario: a new engine, the spec to start, and the input
    that provokes it."""

    engine: Engine
    """A new engine, used by this rule only."""
    spec: SessionSpec
    """The spec to start the session with. Give the tool scenarios at least one tool."""
    input: TurnInput
    """The turn that provokes the scenario."""
    follow_up: TurnInput | None = None
    """A second turn: for LONG_TURN, one that ends on its own; for RESUME, the resumed turn."""
    reply_contains: str | None = None
    """Text the reply must contain, when the harness can promise it: for RESUME, what the
    first turn said; for TOOL_CALL, TOOL_RESULT_TEXT, when the reply repeats the result."""


class EngineHarness(Protocol):
    """What an engine's tests give the contract suite. Subclass it to inherit the defaults of
    `unsupported` and `timeout`, and write `setup`."""

    async def setup(self, scenario: Scenario) -> ScenarioSetup:
        """A new engine and what it needs to provoke `scenario`. Called once or more per rule."""
        ...

    def unsupported(self, scenario: Scenario) -> str | None:
        """Why this engine can't provoke `scenario`, or None when it can. The rules that need
        it skip, and print the reason."""
        return None

    @property
    def timeout(self) -> float:
        """Seconds each rule may take before it fails as hung: a hanging engine fails its rule
        instead of freezing the run."""
        return DEFAULT_TIMEOUT
