"""The interface every engine implements: Engine, which starts sessions, and Session, one agent's
running conversation. EngineInfo says what an engine supports; TurnEvents is a turn's stream.

They're Protocols: an engine implements them by shape and never imports a base class, so an
engine package depends on horkos.engines for its value types only. The rules behind each method
are tested by the contract suite in horkos.engines.contract.
"""

import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from horkos.engines.events import EngineEvent
from horkos.engines.spec import AppliedSettings, SessionSpec, TurnInput
from horkos.engines.tools import ToolHandler
from horkos.engines.usage import Usage
from horkos.engines.values import check_type

KIND = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
"""An engine kind: lowercase words joined by hyphens, such as claude-code."""


@dataclass(frozen=True, slots=True, kw_only=True)
class EngineInfo:
    """What an engine is and what it supports. The room reads it before using an optional
    feature, and the contract suite skips the rules of a feature an engine lacks."""

    kind: str
    """The engine's kind, as `engine.kind` in horkos.yaml names it, such as fake."""
    has_efforts: bool
    """Whether the engine runs at effort levels. If not, start() refuses a spec with an effort."""
    can_resume: bool
    """Whether a session can continue an earlier one, through SessionSpec.resume_from. If not,
    start() refuses a spec with a resume id."""
    can_interrupt: bool
    """Whether interrupt() can end a running turn early. If not, interrupt() does nothing, and
    a turn always runs to its end or until stop()."""

    def __post_init__(self) -> None:
        check_type("kind", self.kind, str)
        if not KIND.fullmatch(self.kind):
            raise ValueError(
                f"kind must be lowercase words joined by hyphens, such as fake, got {self.kind!r}."
            )
        for name in ("has_efforts", "can_resume", "can_interrupt"):
            check_type(name, getattr(self, name), bool)


class TurnEvents(AsyncIterator[EngineEvent], Protocol):
    """A turn's stream of events: iterate it with `async for`, and close it early with aclose().

    An async generator is one. The turn runs while the stream is open: it ends with the stream's
    final event, or when aclose() is called, which ends the turn and frees the session at once,
    even if no event was read. A consumer that stops early must close it, best with
    contextlib.aclosing().
    """

    async def aclose(self) -> None:
        """End the turn now, without a final event, and free the session for the next turn."""
        ...


@runtime_checkable
class Session(Protocol):
    """One agent's running conversation, made by Engine.start().

    One turn at a time: turn() while a turn runs raises SessionBusy. After stop(), turn() raises
    SessionClosed. Both are the caller's bugs, not engine failures. isinstance() against this
    protocol checks the names only, not their types.
    """

    @property
    def id(self) -> str:
        """The engine's own id for this session, known from start(). Pass it as
        SessionSpec.resume_from to continue the session later."""
        ...

    @property
    def applied(self) -> AppliedSettings:
        """The model and effort this session really runs at. When they differ from the spec's,
        the first turn begins with a Notice that says so."""
        ...

    @property
    def usage(self) -> Usage:
        """The total so far: the sum of the usage of every TurnEnded this session yielded."""
        ...

    def turn(self, input: TurnInput, tools: ToolHandler) -> TurnEvents:
        """Start one turn: send `input`, and return the stream of what happens.

        It raises SessionClosed after stop() and SessionBusy while another turn runs, at once,
        before any event. The stream ends with exactly one TurnEnded or TurnFailed, its last
        event; an engine problem is a TurnFailed, never an exception from the stream. When the
        model calls a tool, the engine awaits `tools` for the result, as horkos.engines.tools
        describes.
        """
        ...

    async def interrupt(self) -> None:
        """End the running turn early: its stream ends with TurnEnded(stop_reason="interrupted"),
        and the session stays usable. Pausing all agents (P1.11-4) relies on it. With no turn
        running, it does nothing. It returns without waiting for the turn to end."""
        ...

    async def stop(self) -> None:
        """End the session and free everything it holds: processes, connections and tasks. A
        running turn ends as interrupt() ends it. Safe to call more than once."""
        ...


@runtime_checkable
class Engine(Protocol):
    """Runs agents' sessions. Made once per room, from the engine's own settings passed to its
    constructor: an engine never reads config, the environment or files itself."""

    @property
    def info(self) -> EngineInfo:
        """What this engine is and supports. It never changes."""
        ...

    async def start(self, spec: SessionSpec) -> Session:
        """Start one agent's session as `spec` says, and return it.

        It raises SpecRefused for a spec this engine can't run: an effort when info.has_efforts
        is false, or a resume id when info.can_resume is false. It raises StartFailed, never
        another exception, when the engine or its provider fails. An engine that lowers the
        effort says so in the session's applied settings and in a Notice.
        """
        ...
