"""A small, correct engine that keeps every contract rule, scripted by the text of each turn.

It reads each turn's text as a command, as a real engine's model reads a prompt: `reply`, `call
lookup`, `work until interrupted`, `fail retryable` and so on. ReferenceHarness provokes each
Scenario with those commands. broken_engines.py subclasses it, each variant breaking one rule by
overriding one small method.
"""

import asyncio
import contextlib
from collections.abc import AsyncGenerator, Callable
from decimal import Decimal
from itertools import count

from horkos.engines import (
    AppliedSettings,
    EngineError,
    EngineEvent,
    EngineInfo,
    MessageDone,
    Notice,
    SessionBusy,
    SessionClosed,
    SessionSpec,
    SpecRefused,
    StartFailed,
    StopReason,
    TextDelta,
    ToolCall,
    ToolCallFinished,
    ToolCallStarted,
    ToolHandler,
    TurnEnded,
    TurnFailed,
    TurnInput,
    Usage,
    call_tool,
)

EFFORTS = ("low", "medium", "high", "max")
CAP = "high"
"""The highest effort the reference engine runs at: it lowers max to high."""
SIGN_IN_EXPIRED = EngineError(
    kind="auth_expired", message="The sign-in has expired.", retryable=False
)
ALL_FEATURES = EngineInfo(kind="reference", has_efforts=True, can_resume=True, can_interrupt=True)


class Stream:
    """A turn's event stream that frees its session when closed, even before its first event,
    which a bare async generator can't do: closing one that never started runs no code."""

    def __init__(self, events: AsyncGenerator[EngineEvent], free: Callable[[], None]) -> None:
        self._events = events
        self._free = free

    def __aiter__(self) -> "Stream":
        return self

    async def __anext__(self) -> EngineEvent:
        return await anext(self._events)

    async def aclose(self) -> None:
        await self._events.aclose()
        self._free()


class ReferenceSession:
    """One scripted session. Its histories live in the engine, so a later session can resume."""

    def __init__(self, engine: "ReferenceEngine", spec: SessionSpec, session_id: str) -> None:
        self.engine = engine
        self.spec = spec
        self._id = session_id
        self._history = engine.histories.setdefault(session_id, [])
        self._applied = engine.applied_for(spec)
        self._usage = Usage()
        self._closed = False
        self._running: asyncio.Event | None = None
        """Set to end the running turn early; None when no turn runs."""
        self._first_turn = True

    @property
    def id(self) -> str:
        return self._id

    @property
    def applied(self) -> AppliedSettings:
        return self._applied

    @property
    def usage(self) -> Usage:
        return self._usage

    def turn(self, input: TurnInput, tools: ToolHandler) -> Stream:
        self.check_can_turn()
        stop_early = asyncio.Event()
        self._running = stop_early
        return self.stream(self._run(input.text, tools, stop_early), stop_early)

    def check_can_turn(self) -> None:
        if self._closed:
            raise SessionClosed("This session was stopped: start a new one.")
        if self._running is not None:
            raise SessionBusy("A turn is running: wait for it to end, or interrupt it.")

    def stream(self, events: AsyncGenerator[EngineEvent], stop_early: asyncio.Event) -> Stream:
        return Stream(events, lambda: self.free(stop_early))

    def free(self, stop_early: asyncio.Event) -> None:
        """End the turn that `stop_early` belongs to, if it's still the running one."""
        if self._running is stop_early:
            self._running = None

    async def interrupt(self) -> None:
        if self._running is not None:
            self._running.set()

    async def stop(self) -> None:
        self._closed = True
        await self.interrupt()

    async def _run(
        self, text: str, tools: ToolHandler, stop_early: asyncio.Event
    ) -> AsyncGenerator[EngineEvent]:
        try:
            for notice in self.notices():
                yield notice
            self._history.append(text)
            async with contextlib.aclosing(self.script(text, tools, stop_early)) as events:
                async for event in events:
                    yield event
        finally:
            self.free(stop_early)

    def notices(self) -> list[EngineEvent]:
        first, self._first_turn = self._first_turn, False
        if not first or self.applied.effort == self.spec.effort:
            return []
        text = f"The effort was lowered from {self.spec.effort} to {self.applied.effort}."
        return [Notice(level="warning", text=text)]

    async def script(
        self, text: str, tools: ToolHandler, stop_early: asyncio.Event
    ) -> AsyncGenerator[EngineEvent]:
        """The scripted model: what it does for each command."""
        if text in ("call lookup", "call missing"):
            name = self.spec.tools[0].name if text == "call lookup" else "no_such_tool"
            async for event in self.tool_call(name, tools):
                yield event
            return
        if text == "work until interrupted":
            yield TextDelta(text="Working")
            await stop_early.wait()
            yield MessageDone(text="Working")
            yield self.end("interrupted", "Working")
            return
        if text in ("fail retryable", "fail fatal"):
            yield self.failure(retryable=text == "fail retryable")
            return
        for event in self.say(self.answer(text)):
            yield event
        yield self.end("completed", self.answer(text))

    def answer(self, text: str) -> str:
        if text.startswith("remember "):
            return f"I will remember {text.removeprefix('remember ')}."
        if text == "what do I remember?":
            asked = [each for each in self._history if each.startswith("remember ")]
            return f"You asked me to {asked[-1]}." if asked else "Nothing yet."
        return "Hello from the reference engine."

    async def tool_call(self, name: str, tools: ToolHandler) -> AsyncGenerator[EngineEvent]:
        call = ToolCall(id="call-1", name=name, arguments={"query": "acme"})
        yield ToolCallStarted(call=call)
        result = await call_tool(tools, call, self.spec.tools)
        yield ToolCallFinished(call_id=call.id, result=result)
        said = f"The tool said: {result.content}"
        for event in self.say(said):
            yield event
        yield self.end("completed", said)

    def say(self, text: str) -> list[EngineEvent]:
        words = text.split(" ")
        deltas: list[EngineEvent] = [
            TextDelta(text=f" {word}" if i else word) for i, word in enumerate(words)
        ]
        return [*deltas, MessageDone(text=text)]

    def end(self, reason: StopReason, said: str) -> TurnEnded:
        output = len(said.split())
        usage = Usage(
            input_tokens=12,
            output_tokens=output,
            cached_input_tokens=4,
            model=self.applied.model,
            cost_usd=Decimal("0.0001") * output,
        )
        self._usage += usage
        return TurnEnded(stop_reason=reason, usage=usage)

    def failure(self, *, retryable: bool) -> TurnFailed:
        if retryable:
            error = EngineError(
                kind="rate_limited",
                message="The rate limit was reached.",
                retryable=True,
                retry_after=0.01,
            )
        else:
            error = SIGN_IN_EXPIRED
        return TurnFailed(error=error)


class ReferenceEngine:
    """The reference engine. `fail_start` makes start() fail as an expired sign-in would."""

    INFO = ALL_FEATURES
    SESSION = ReferenceSession

    def __init__(self, *, fail_start: bool = False) -> None:
        self.fail_start = fail_start
        self.histories: dict[str, list[str]] = {}
        self._numbers = count(1)

    @property
    def info(self) -> EngineInfo:
        return self.INFO

    async def start(self, spec: SessionSpec) -> ReferenceSession:
        if self.fail_start:
            error = SIGN_IN_EXPIRED
            raise StartFailed(error)
        self.refuse(spec)
        session_id = spec.resume_from or f"session-{next(self._numbers)}"
        return self.SESSION(self, spec, session_id)

    def refuse(self, spec: SessionSpec) -> None:
        if spec.effort is not None and not self.info.has_efforts:
            raise SpecRefused("This engine has no effort levels: leave effort unset.")
        if spec.resume_from is not None:
            if not self.info.can_resume:
                raise SpecRefused("This engine can't resume a session: leave resume_from unset.")
            if spec.resume_from not in self.histories:
                raise SpecRefused(f"There is no session {spec.resume_from} to resume.")

    def applied_for(self, spec: SessionSpec) -> AppliedSettings:
        effort = spec.effort
        if effort is not None and EFFORTS.index(effort) > EFFORTS.index(CAP):
            effort = CAP
        return AppliedSettings(model=spec.model, effort=effort)
