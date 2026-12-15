"""Helpers for the threads tests: settings, both services on a real ledger in a temporary folder
with the fake clock and the pinned zone, and actions with the operator's handle and the token's
label. Every test writes through the real services, so every book under test is one evolve built.
"""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from horkos.config import MessagesSection, ThreadsSection
from horkos.files import FileBook
from horkos.ledger import EventFilter, LedgerStore, StoredEvent
from horkos.rooms import RoomService, load_book
from horkos.threads import (
    Complete,
    OpenThread,
    Post,
    RenameThread,
    Reopen,
    Settings,
    TagThread,
    ThreadService,
    load_threads,
)
from tests.ledger.helpers import FakeClock
from tests.rooms import kit as rooms_kit


class Who(TypedDict):
    by: str
    via: str


WHO: Who = {"by": "dana", "via": "token"}
NO_FILES = FileBook()


def no_files() -> FileBook:
    """The file book of a ledger with no file in it, for a thread service's file_book."""
    return NO_FILES


def settings(messages: dict[str, Any] | None = None, **threads: Any) -> Settings:
    """Both sections, with `threads` and `messages` set, checked as the loader checks them."""
    return Settings(ThreadsSection.model_validate(threads),
                    MessagesSection.model_validate(messages or {}))  # fmt: skip


@dataclass
class Books:
    """Both services on one ledger: the rooms, and the threads deciding under their lock."""

    rooms: RoomService
    threads: ThreadService
    store: LedgerStore
    clock: FakeClock


@contextmanager
def books_in(
    folder: Path,
    rooms: dict[str, Any] | None = None,
    messages: dict[str, Any] | None = None,
    **threads: Any,
) -> Generator[Books]:
    """Both services on a new ledger in `folder`, with the fake clock and the pinned zone."""
    clock = FakeClock()
    store = LedgerStore.create(folder / "ledger.db", clock=clock)
    try:
        room_service = RoomService(store, rooms_kit.settings(**(rooms or {"max_active": 5})), clock,
                                   rooms_kit.ZONE, load_book(store.reader))  # fmt: skip
        found = load_threads(store.reader, room_service.book)
        thread_service = ThreadService(store, room_service, settings(messages, **threads), clock,
                                       found, file_book=no_files)  # fmt: skip
        yield Books(room_service, thread_service, store, clock)
    finally:
        store.close()


def open_thread(room: str, title: str, **fields: Any) -> OpenThread:
    return OpenThread(**WHO, room=room, title=title, **fields)


def rename(room: str, thread: str, title: str, **fields: Any) -> RenameThread:
    return RenameThread(**WHO, room=room, thread=thread, title=title, **fields)


def tag(room: str, thread: str, **fields: Any) -> TagThread:
    return TagThread(**WHO, room=room, thread=thread, **fields)


def complete(room: str, thread: str, **fields: Any) -> Complete:
    return Complete(**WHO, room=room, thread=thread, **fields)


def reopen(room: str, thread: str, **fields: Any) -> Reopen:
    return Reopen(**WHO, room=room, thread=thread, **fields)


def post(room: str, thread: str, text: str, **fields: Any) -> Post:
    return Post(**WHO, room=room, thread=thread, text=text, **fields)


def every_event(store: LedgerStore) -> list[StoredEvent]:
    """Every event in the ledger, oldest first."""
    found: list[StoredEvent] = []
    after = 0
    while True:
        page = store.page(EventFilter(after_seq=after), 1000, newest_first=False)
        found += page.events
        if page.cursor is None:
            return found
        after = page.cursor
