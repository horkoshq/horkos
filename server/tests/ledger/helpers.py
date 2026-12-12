"""Helpers for the ledger tests: a clock that moves only when told, and events to append."""

from horkos.ledger import JsonData, LedgerStore, NewEvent, StoredEvent

START = 1_796_893_200_000_000
"""2026-12-10T09:00:00Z, in microseconds."""


class FakeClock:
    """Starts at START and moves a millisecond each time it's read, or as a test sets it."""

    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> int:
        self.now += 1000
        return self.now


def event(
    number: int = 1,
    *,
    stream: str = "room:R-1",
    type_: str = "ask.created",
    actor: str = "dana",
    key: str | None = None,
    **payload: JsonData,
) -> NewEvent:
    """An event with `number` in its payload, so each one differs."""
    return NewEvent(stream, type_, actor, {"n": number, **payload}, key=key)


def fill(store: LedgerStore, count: int, **fields: str) -> list[StoredEvent]:
    """Append `count` events in one batch, numbered from 1."""
    return store.append_many([event(n, **fields) for n in range(1, count + 1)])
