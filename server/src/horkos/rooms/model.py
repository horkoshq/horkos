"""Status, Stamp, Room and RoomBook: what a room is, and every room at once.

Each is a frozen value. Nothing here is stored: evolve (horkos.rooms.evolve) builds them from the
ledger's room events, and is the only code that does. RoomBook copies its mappings on each change,
which is fine at the scale of rooms, hundreds at most: a reader just takes the current book, and
no lock is needed to read one.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any

MAX_NUMBER_DIGITS = 19
"""A room's number fits SQLite's integer: at most 19 digits."""


class Status(StrEnum):
    """A room's status. active: work happens here. paused: nothing runs here until you resume
    it, and everything is kept. ended: finished for good, kept to read."""

    ACTIVE = "active"
    PAUSED = "paused"
    ENDED = "ended"


STATUS_ORDER = (Status.ACTIVE, Status.PAUSED, Status.ENDED)
"""The order rooms are listed in, and their counts given."""
ALREADY = {
    Status.ACTIVE: "{} is active already.",
    Status.PAUSED: "{} is paused already.",
    Status.ENDED: "{} has ended already.",
}
"""How an unchanged change of status is said, by the room's status: R-3 is paused already."""


@dataclass(frozen=True, slots=True)
class Stamp:
    """When, by whom, how and why something was done.

    `at` is microseconds since the epoch, UTC, as the ledger counts. `by` is the operator's handle
    for a request with the access token or a browser session, which only the operator holds
    (ADR-0009), and horkos for what the server does itself; from P4.14-2, with named operators, the
    person. `via` is how they were signed in: token, session:<8 hex> as the access step labels a
    browser session, or horkos. It never holds a credential. `reason` is the text given, or None.
    """

    at: int
    by: str
    via: str
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class Room:
    """One room. `id` is the prefix, a hyphen and `number`, which only goes up and is never
    reused. `created` says who opened it; `changed` is the last change of status, creation
    included. `revision` is the seq of its latest event, renames included: its ETag.
    `created_seq` is the seq of its room.created, which never moves: the revision of its main
    thread (horkos.threads). It isn't in the room's JSON."""

    id: str
    number: int
    title: str
    status: Status
    created: Stamp
    changed: Stamp
    revision: int
    created_seq: int = 0


@dataclass(frozen=True, slots=True)
class Opened:
    """What a creation key made: the room, and the title and status it was opened with, so a
    retry can be told from a different request after the room is renamed or paused."""

    room: str
    title: str
    status: Status


def _frozen[K, V](items: Mapping[K, V] | None = None) -> Mapping[K, V]:
    return MappingProxyType(dict(items or {}))


_NONE: Mapping[Any, Any] = MappingProxyType({})


@dataclass(frozen=True, slots=True)
class RoomBook:
    """Every room, by id; an index by number; and the creation keys seen, each with what it
    opened, for retries. Build a new book with `with_room` and `with_key`; never change one."""

    rooms: Mapping[str, Room] = field(default_factory=lambda: _NONE)
    numbers: Mapping[int, str] = field(default_factory=lambda: _NONE)
    keys: Mapping[str, Opened] = field(default_factory=lambda: _NONE)

    def with_room(self, room: Room) -> "RoomBook":
        """This book with `room` added or replaced."""
        rooms = _frozen({**self.rooms, room.id: room})
        return RoomBook(rooms, _frozen({**self.numbers, room.number: room.id}), self.keys)

    def with_key(self, key: str, opened: Opened) -> "RoomBook":
        return RoomBook(self.rooms, self.numbers, _frozen({**self.keys, key: opened}))

    def find(self, reference: str) -> Room | None:
        """The room `reference` names: its exact id (R-3), its id in any case (r-3), or its number
        alone (3). These can't name two rooms, since numbers are unique. Anything else is None:
        there's no fuzzy match. Changing the prefix keeps old ids working, since they're stored."""
        found = self.rooms.get(reference) or self.rooms.get(reference.upper())
        if found is not None:
            return found
        digits = reference.isascii() and reference.isdigit()
        if digits and len(reference) <= MAX_NUMBER_DIGITS and str(int(reference)) == reference:
            room = self.numbers.get(int(reference))
            return self.rooms[room] if room is not None else None
        return None

    def with_status(self, status: Status) -> list[Room]:
        return [room for room in self.rooms.values() if room.status is status]

    def counts(self) -> dict[str, int]:
        """How many rooms have each status: {"active": 1, "paused": 0, "ended": 2}."""
        return {str(each): len(self.with_status(each)) for each in STATUS_ORDER}

    @property
    def last_number(self) -> int:
        return max(self.numbers, default=0)


EMPTY = RoomBook()
"""The book before any room event."""
