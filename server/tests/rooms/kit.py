"""Helpers for the rooms tests: settings, a pinned time zone, a fake clock, a service on a real
ledger in a temporary folder, and actions with the operator's handle and the token's label.

Every test pins its time zone with ZONE, a fixed offset, so {date} is the same on every machine
and every system: a fixed offset needs no tz database, which Windows lacks.
"""

from collections.abc import Generator
from contextlib import contextmanager
from datetime import timedelta, timezone
from pathlib import Path
from typing import Any

from horkos.config import RoomsSection
from horkos.ledger import EventFilter, LedgerStore, StoredEvent
from horkos.rooms import Create, End, Pause, Rename, Resume, RoomService, load_book
from tests.ledger.helpers import START, FakeClock

ZONE = timezone(timedelta(hours=-10))
"""The pinned time zone: 2026-12-10T09:00Z, START, is 2026-12-09 here, so a test sees whether
{date} is the local day or the UTC one."""
LOCAL_DAY = "2026-12-09"
"""START's day in ZONE."""
WHO: dict[str, str] = {"by": "dana", "via": "token"}

__all__ = ["LOCAL_DAY", "START", "WHO", "ZONE", "FakeClock"]


def settings(**fields: Any) -> RoomsSection:
    """The rooms section with `fields` set, checked as the config loader checks it."""
    return RoomsSection.model_validate(fields)


def create(**fields: Any) -> Create:
    return Create(**WHO, **fields)


def rename(room: str, title: str, **fields: Any) -> Rename:
    return Rename(**WHO, room=room, title=title, **fields)


def pause(room: str, **fields: Any) -> Pause:
    return Pause(**WHO, room=room, **fields)


def resume(room: str, **fields: Any) -> Resume:
    return Resume(**WHO, room=room, **fields)


def end(room: str, **fields: Any) -> End:
    return End(**WHO, room=room, **fields)


@contextmanager
def service_in(folder: Path, **fields: Any) -> Generator[RoomService]:
    """A service on a new ledger in `folder`, with `fields` as its settings, the fake clock for
    both, and ZONE. No first room: tests that want one call open_first or start_rooms."""
    clock = FakeClock()
    store = LedgerStore.create(folder / "ledger.db", clock=clock)
    try:
        yield RoomService(store, settings(**fields), clock, ZONE, load_book(store.reader))
    finally:
        store.close()


def room_events(store: LedgerStore) -> list[StoredEvent]:
    """Every event in the ledger, oldest first."""
    found: list[StoredEvent] = []
    after = 0
    while True:
        page = store.page(EventFilter(after_seq=after), 1000, newest_first=False)
        found += page.events
        if page.cursor is None:
            return found
        after = page.cursor
