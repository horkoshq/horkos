"""The broken variants of the reference engine, one class per bug.

Each overrides one small method of the reference engine or session, the way a real engine gets
one thing wrong. broken_engines.py names the rule each one breaks.
"""

import asyncio
import contextlib
from collections.abc import AsyncGenerator
from typing import cast

from horkos.engines import (
    AppliedSettings,
    EngineError,
    EngineEvent,
    EngineInfo,
    MessageDone,
    SessionBusy,
    SessionSpec,
    StopReason,
    ToolCall,
    ToolCallFinished,
    ToolCallStarted,
    ToolHandler,
    ToolResult,
    TurnEnded,
    TurnFailed,
    Usage,
    call_tool,
)
from horkos.engines.contract.handler import HandlerError
from tests.engines.reference_engine import (
    ALL_FEATURES,
    ReferenceEngine,
    ReferenceSession,
    Stream,
)

type Script = AsyncGenerator[EngineEvent]


def engine_with(session: type[ReferenceSession], info: EngineInfo = ALL_FEATURES) -> type:
    """A reference engine whose sessions are `session`, and whose info is `info`."""
    return type(f"{session.__name__}Engine", (ReferenceEngine,), {"SESSION": session, "INFO": info})


class IdAfterFirstTurn(ReferenceSession):
    @property
    def id(self) -> str:
        return self._id if not self._first_turn else ""


class WrongModel(ReferenceEngine):
    def applied_for(self, spec: SessionSpec) -> AppliedSettings:
        return AppliedSettings(model="acme-small", effort=super().applied_for(spec).effort)


class SilentEffortCap(ReferenceSession):
    def notices(self) -> list[EngineEvent]:
        self._first_turn = False
        return []


class NoEffortCheck(ReferenceEngine):
    INFO = EngineInfo(kind="reference", has_efforts=False, can_resume=True, can_interrupt=True)

    def refuse(self, spec: SessionSpec) -> None:
        if spec.resume_from is not None and spec.resume_from not in self.histories:
            super().refuse(spec)


class NoResumeCheck(ReferenceEngine):
    INFO = EngineInfo(kind="reference", has_efforts=True, can_resume=False, can_interrupt=True)

    def refuse(self, spec: SessionSpec) -> None:
        """Accepts any resume id, and runs the session as a new one."""


class ForgetfulResume(ReferenceSession):
    def __init__(self, engine: ReferenceEngine, spec: SessionSpec, session_id: str) -> None:
        super().__init__(engine, spec, session_id)
        self._history = []


class StopTwiceFails(ReferenceSession):
    async def stop(self) -> None:
        if self._closed:
            raise RuntimeError("The session is already stopped.")
        await super().stop()


class TurnAfterStop(ReferenceSession):
    def check_can_turn(self) -> None:
        self._closed = False
        super().check_can_turn()


class NoBusyCheck(ReferenceSession):
    def check_can_turn(self) -> None:
        self._running = None
        super().check_can_turn()


class EngineWideLock(ReferenceSession):
    def check_can_turn(self) -> None:
        super().check_can_turn()
        engine = cast(LockingEngine, self.engine)
        if engine.holder not in (None, self):
            raise SessionBusy("Another session of this engine is running a turn.")
        engine.holder = self

    def free(self, stop_early: asyncio.Event) -> None:
        super().free(stop_early)
        engine = cast(LockingEngine, self.engine)
        if engine.holder is self and self._running is None:
            engine.holder = None


class LockingEngine(ReferenceEngine):
    SESSION = EngineWideLock
    holder: ReferenceSession | None = None


class StopIgnoresTurn(ReferenceSession):
    async def stop(self) -> None:
        self._closed = True


class StopLeaksTask(ReferenceSession):
    def __init__(self, engine: ReferenceEngine, spec: SessionSpec, session_id: str) -> None:
        super().__init__(engine, spec, session_id)
        self.heartbeat = asyncio.ensure_future(asyncio.Event().wait())


class YieldsNonEvent(ReferenceSession):
    async def script(self, text: str, tools: ToolHandler, stop_early: asyncio.Event) -> Script:
        if text == "reply":
            yield cast(EngineEvent, "debug: replying")
        async for event in super().script(text, tools, stop_early):
            yield event


class TwoFinals(ReferenceSession):
    async def script(self, text: str, tools: ToolHandler, stop_early: asyncio.Event) -> Script:
        async for event in super().script(text, tools, stop_early):
            yield event
            if text == "call missing" and isinstance(event, TurnEnded):
                yield TurnEnded(stop_reason="completed", usage=Usage())


class DeltasMismatch(ReferenceSession):
    def say(self, text: str) -> list[EngineEvent]:
        events = super().say(text)
        return [*events[:-2], events[-1]] if len(events) > 2 else events


class EndsWithLimit(ReferenceSession):
    def end(self, reason: StopReason, said: str) -> TurnEnded:
        limit = said == "Hello from the reference engine." and reason == "completed"
        return super().end("limit" if limit else reason, said)


class ToolTurn(ReferenceSession):
    """A base for the tool variants: the reference tool call, with one step to override."""

    def arguments(self) -> dict[str, object]:
        return {"query": "acme"}

    async def run_call(self, call: ToolCall, tools: ToolHandler) -> ToolResult:
        return await call_tool(tools, call, self.spec.tools)

    def finished(self, call: ToolCall, result: ToolResult) -> list[EngineEvent]:
        return [ToolCallStarted(call=call), ToolCallFinished(call_id=call.id, result=result)]

    def said(self, result: ToolResult) -> str:
        return f"The tool said: {result.content}"

    async def tool_call(self, name: str, tools: ToolHandler) -> Script:
        call = ToolCall(id="call-1", name=name, arguments=cast(dict[str, None], self.arguments()))
        result = await self.run_call(call, tools)
        for event in self.finished(call, result):
            yield event
        for event in self.say(self.said(result)):
            yield event
        yield self.end("completed", self.said(result))


class NoFinalOnToolResult(ToolTurn):
    async def tool_call(self, name: str, tools: ToolHandler) -> Script:
        result_ok = False
        async for event in super().tool_call(name, tools):
            if isinstance(event, ToolCallFinished):
                result_ok = not event.result.is_error
            if not (isinstance(event, TurnEnded) and result_ok):
                yield event


class MangledArguments(ToolTurn):
    def arguments(self) -> dict[str, object]:
        return {"query": 42}


class RewritesResult(ToolTurn):
    def finished(self, call: ToolCall, result: ToolResult) -> list[EngineEvent]:
        changed = ToolResult(content=result.content, is_error=result.is_error)
        return super().finished(call, changed)


class ResultNotGivenBack(ToolTurn):
    def said(self, result: ToolResult) -> str:
        return "Done."


class FinishBeforeStart(ToolTurn):
    def finished(self, call: ToolCall, result: ToolResult) -> list[EngineEvent]:
        return list(reversed(super().finished(call, result)))


class HandlerErrorFailsTurn(ToolTurn):
    async def run_call(self, call: ToolCall, tools: ToolHandler) -> ToolResult:
        if self.spec.tool(call.name) is None:
            return await super().run_call(call, tools)
        return await tools(call)  # The bug: a raising handler escapes to tool_call below.

    async def tool_call(self, name: str, tools: ToolHandler) -> Script:
        try:
            async with contextlib.aclosing(super().tool_call(name, tools)) as events:
                async for event in events:
                    yield event
        except HandlerError as error:
            call = ToolCall(id="call-1", name=name, arguments={"query": "acme"})
            failed = ToolResult(content=str(error), is_error=True)
            for event in self.finished(call, failed):
                yield event
            crashed = EngineError(kind="crashed", message=str(error), retryable=False)
            yield TurnFailed(error=crashed)


class UnknownToolReachesHandler(ToolTurn):
    async def run_call(self, call: ToolCall, tools: ToolHandler) -> ToolResult:
        if self.spec.tool(call.name) is None:
            return await tools(call)
        return await super().run_call(call, tools)


class RaisesOnRetryable(ReferenceSession):
    def failure(self, *, retryable: bool) -> TurnFailed:
        if retryable:
            raise ConnectionError("The rate limit was reached.")
        return super().failure(retryable=retryable)


class FatalMarkedRetryable(ReferenceSession):
    def failure(self, *, retryable: bool) -> TurnFailed:
        return super().failure(retryable=True)


class InterruptIgnored(ReferenceSession):
    async def interrupt(self) -> None:
        """Does nothing: the running turn goes on."""

    async def stop(self) -> None:
        self._closed = True
        if self._running is not None:
            self._running.set()


class IdleInterruptSticks(ReferenceSession):
    pending = False

    async def interrupt(self) -> None:
        self.pending = self._running is None
        await super().interrupt()

    def end(self, reason: StopReason, said: str) -> TurnEnded:
        reason, self.pending = ("interrupted" if self.pending else reason), False
        return super().end(reason, said)


class AcloseLeaksTask(ReferenceSession):
    async def script(self, text: str, tools: ToolHandler, stop_early: asyncio.Event) -> Script:
        watcher = asyncio.ensure_future(asyncio.Event().wait())
        async for event in super().script(text, tools, stop_early):
            yield event
        watcher.cancel()


class UnstartedCloseKeepsBusy(ReferenceSession):
    def stream(self, events: AsyncGenerator[EngineEvent], stop_early: asyncio.Event) -> Stream:
        return cast(Stream, events)


class SwallowsCancel(ReferenceSession):
    async def script(self, text: str, tools: ToolHandler, stop_early: asyncio.Event) -> Script:
        try:
            async for event in super().script(text, tools, stop_early):
                yield event
        except asyncio.CancelledError:  # The bug: cancelling becomes a failed turn.
            error = EngineError(kind="crashed", message="The turn was cancelled.", retryable=True)
            yield MessageDone(text="Working")
            yield TurnFailed(error=error)


class UsageMissing(ReferenceSession):
    def end(self, reason: StopReason, said: str) -> TurnEnded:
        if said != "Hello from the reference engine.":
            return super().end(reason, said)
        event = TurnEnded(stop_reason=reason, usage=Usage())
        object.__setattr__(event, "usage", None)
        return event


class UsageNotSummed(ReferenceSession):
    def end(self, reason: StopReason, said: str) -> TurnEnded:
        event = super().end(reason, said)
        self._usage = event.usage
        return event


class StartNeverFails(ReferenceEngine):
    def __init__(self, *, fail_start: bool = False) -> None:
        super().__init__(fail_start=False)


class StartRaisesOther(ReferenceEngine):
    async def start(self, spec: SessionSpec) -> ReferenceSession:
        if self.fail_start:
            raise PermissionError("The sign-in has expired.")
        return await super().start(spec)
