"""Books for the decide tests: three rooms, one in each status, made through the real service on
a real ledger, so the book under test is one evolve built, never one written by hand.

    R-1  active   Room 1
    R-2  paused   Room 2
    R-3  ended    Room 3
"""

from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from horkos.ledger import NewEvent
from horkos.rooms import Decision, Refused, RoomService, Unchanged, Write, decide
from horkos.rooms.actions import RoomAction
from tests.rooms import kit

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC).astimezone(kit.ZONE)
"""START as the server's pinned local time: still 9 Dec 2026 in kit.ZONE."""


@contextmanager
def three_rooms(folder: Path) -> Generator[RoomService]:
    """A service holding R-1 active, R-2 paused and R-3 ended, with max_active 1."""
    with kit.service_in(folder) as service:
        service.handle(kit.create())
        service.handle(kit.create(paused=True))
        service.handle(kit.create(paused=True))
        service.handle(kit.end("R-3", reason="Done"))
        yield service


def decided(service: RoomService, action: RoomAction, **fields: Any) -> Decision:
    """What decide makes of `action` on the service's book, with `fields` as the settings."""
    return decide(service.book, action, kit.settings(**fields), NOW)


def refusal(decision: Decision) -> tuple[str, int, str]:
    """A refusal's code, status and message; fails the test for anything else."""
    assert isinstance(decision, Refused), decision
    return decision.error.code, decision.error.status, decision.error.what


def unchanged(decision: Decision) -> str:
    assert isinstance(decision, Unchanged), decision
    return decision.message


def written_type(decision: Decision) -> str:
    """The type of the event a Write would write; fails the test for anything else."""
    assert isinstance(decision, Write), decision
    assert isinstance(decision.event, NewEvent), "a change, not an opening"
    return decision.event.type
