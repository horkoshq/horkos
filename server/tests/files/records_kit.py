"""Helpers for the file records tests: rooms and files on a real ledger in a temporary folder, with
the fake clock and the pinned zone, and Stored values made without the store, since decide and
the service read only what Stored says. Every book under test is one evolve built."""

import hashlib
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from horkos.config import FilesSection
from horkos.files import FileService, FileStore, Record, Settings, Stored, load_files, upload_key
from horkos.ledger import LedgerStore
from horkos.rooms import RoomService, load_book
from tests.ledger.helpers import FakeClock
from tests.rooms import kit as rooms_kit
from tests.threads.kit import WHO

__all__ = ["WHO", "Books", "books_in", "record", "services", "stored"]


def stored(content: str, name: str = "bug.png", existed: bool = False) -> Stored:
    """A PNG as the store would describe it: `content` stands for its bytes, one byte a letter."""
    data = content.encode()
    return Stored(hashlib.sha256(data).hexdigest(), len(data), "image", "image/png", name, existed)


def record(room: str, file: Stored, key: str | None = None) -> Record:
    return Record(**WHO, room=room, stored=file, key=key and upload_key(key))


@dataclass
class Books:
    """The rooms, and the files deciding under their lock, on one ledger."""

    rooms: RoomService
    files: FileService
    ledger: LedgerStore
    folder: Path


def services(ledger: LedgerStore, folder: Path, quota: int, clock: FakeClock) -> Books:
    """Both services, their books read from `ledger`, the store in `folder` opened, no sweep."""
    rooms = RoomService(ledger, rooms_kit.settings(max_active=9), clock, rooms_kit.ZONE,
                        load_book(ledger.reader))  # fmt: skip
    store = FileStore.open(folder, FilesSection())
    book = load_files(ledger.reader, rooms.book, "F")
    return Books(rooms, FileService(ledger, rooms, store, Settings(quota, "F"), book), ledger,
                 folder)  # fmt: skip


@contextmanager
def books_in(folder: Path, quota: int = 1000) -> Generator[Books]:
    """Both services on a new ledger in `folder`, each room allowed `quota` bytes."""
    clock = FakeClock()
    ledger = LedgerStore.create(folder / "ledger.db", clock=clock)
    try:
        yield services(ledger, folder, quota, clock)
    finally:
        ledger.close()
