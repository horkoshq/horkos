"""ThreadStatus, Thread and ThreadBook: what a thread is, and every thread at once.

Each is a frozen value, built by evolve (horkos.threads.evolve) from the ledger's thread events,
and by nothing else. A room's main thread is the one exception: it's a rule, not a record, so it's
never stored and has no event. ThreadBook.thread builds it from the room on each read: open, with
no tags, the room's `created` stamp, the seq of its room.created as its revision, and
threads.main_title as its title, so every room has one, rooms opened before threads included, and
changing main_title retitles every main at once.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from horkos.rooms import Room, RoomBook, Stamp
from horkos.threads.text import MAIN


class ThreadStatus(StrEnum):
    """open: it takes messages. completed: its topic is done; it's kept, can be read, renamed and
    tagged, and takes no message until it's reopened."""

    OPEN = "open"
    COMPLETED = "completed"


ALREADY = {ThreadStatus.OPEN: "{} is open already.",
           ThreadStatus.COMPLETED: "{} is completed already."}  # fmt: skip
"""How an unchanged change of status is said: R-2/checkout-api is completed already."""


@dataclass(frozen=True, slots=True)
class Thread:
    """One thread of one room. `id` is unique in its room forever; `tags` are sorted and unique.
    `created` says who opened it; `changed` is its last change of status, opening included.
    `revision` is the seq of its latest lifecycle event, its ETag: messages don't move it."""

    room: str
    id: str
    title: str
    status: ThreadStatus
    tags: tuple[str, ...]
    created: Stamp
    changed: Stamp
    revision: int

    @property
    def ref(self) -> str:
        """How the thread is named outside its room: R-2/checkout-api."""
        return f"{self.room}/{self.id}"

    @property
    def main(self) -> bool:
        return self.id == MAIN


def main_of(room: Room, title: str) -> Thread:
    """`room`'s main thread, by the rule: never stored, the same for every room."""
    return Thread(room.id, MAIN, title, ThreadStatus.OPEN, (), room.created, room.created,
                  room.created_seq)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Opened:
    """What a creation key opened, and as what: a retry is told from a different request by its
    room, title and tags as first sent, after the thread is renamed or retagged too."""

    room: str
    thread: str
    title: str
    tags: tuple[str, ...]


_NONE: Mapping[Any, Any] = MappingProxyType({})


@dataclass(frozen=True, slots=True)
class ThreadBook:
    """Every stored thread, by (room, id), main excluded; and the creation keys seen, each with
    what it opened. Build a new book with `with_thread` and `with_key`; never change one."""

    threads: Mapping[tuple[str, str], Thread] = field(default_factory=lambda: _NONE)
    keys: Mapping[str, Opened] = field(default_factory=lambda: _NONE)

    def with_thread(self, thread: Thread) -> "ThreadBook":
        threads = MappingProxyType({**self.threads, (thread.room, thread.id): thread})
        return ThreadBook(threads, self.keys)

    def with_key(self, key: str, opened: Opened) -> "ThreadBook":
        return ThreadBook(self.threads, MappingProxyType({**self.keys, key: opened}))

    def in_room(self, room: str) -> list[Thread]:
        """The stored threads of `room`, main excluded, in the order they were opened."""
        return sorted((t for t in self.threads.values() if t.room == room),
                      key=lambda thread: (thread.created.at, thread.id))  # fmt: skip

    def thread(self, rooms: RoomBook, room: str, thread: str, main_title: str) -> Thread | None:
        """The thread `thread` of the room with id `room`: main built from the room, a stored
        thread, or None. `thread` is an id in any case, since ids are lowercase."""
        found = rooms.rooms.get(room)
        if found is None:
            return None
        wanted = thread.lower()
        if wanted == MAIN:
            return main_of(found, main_title)
        return self.threads.get((room, wanted))

    def counts(self) -> dict[str, int]:
        """How many stored threads are open and completed: {"open": 3, "completed": 9}."""
        found = [thread.status for thread in self.threads.values()]
        return {str(status): found.count(status) for status in ThreadStatus}


EMPTY = ThreadBook()
"""The book before any thread event."""
