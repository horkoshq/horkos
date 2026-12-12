"""TurnStream: the turn stream any engine can return from Session.turn().

A turn runs from the turn() call until its stream ends or is closed, and the session must be free
for its next turn as soon as either happens. A bare async generator can't promise that: closing
one that never started runs none of its code, so its `finally` never frees the session. A
TurnStream wraps the generator and calls `free` on aclose(), whether or not any event was read.
"""

from collections.abc import AsyncGenerator, Callable

from horkos.engines.events import EngineEvent


class TurnStream:
    """A turn's events, from an async generator, that frees its session when closed.

    Make one in turn(), after the SessionBusy and SessionClosed checks, from the generator that
    runs the turn and a `free` callback that marks the session idle. The generator should free
    the session in its own `finally` too, for a turn that runs to its end: `free` must be safe to
    call twice.
    """

    def __init__(self, events: AsyncGenerator[EngineEvent], free: Callable[[], None]) -> None:
        self._events = events
        self._free = free

    def __aiter__(self) -> "TurnStream":
        return self

    async def __anext__(self) -> EngineEvent:
        return await anext(self._events)

    async def aclose(self) -> None:
        """End the turn now: close the generator, then free the session, even if no event was
        read."""
        try:
            await self._events.aclose()
        finally:
            self._free()
