"""FileService: the one writer of file events, and the owner of the file store.

It holds the current FileBook, the LedgerStore, the FileStore it was started with, the settings,
the room service and the listeners. It has no lock of its own: every Record decides under
rooms.serialized(), the room service's re-entrant lock (ADR-0011), so the room's status and its
usage it reads can't change before its event is written: no file is recorded after its room's
room.ended, and no two uploads racing for a room's last space are both recorded. For each Record,
under that lock, it:
1. decides against rooms.book and the current FileBook (horkos.files.decide);
2. writes file.uploaded in one store.transaction();
3. evolves the book with the stored event and swaps the reference;
4. logs files.recorded, with ids and sizes and never the file's name;
5. tells each listener, in order, still under the lock;
6. returns the Outcome. A refusal raises FileRefused, or RoomError for a room that isn't there,
   and nothing is written; an unchanged result writes nothing and tells no one.

An upload (P1.3-6c) runs in this order: check_fits with its Content-Length, then the store's
upload and finish() to keep the bytes, then handle(Record(...)). Bytes kept for an upload that's
then refused belong to no record, and are swept at the next start (horkos.files.start).

Reads never take the lock: the book is immutable, and a reader takes the current reference.

A listener is a Callable[[FileChange], None]. It must be quick and must not block. One that
raises is logged once as files.listener_failed, with an error id, and never undoes the change or
stops the next one. The live view (P1.3-3) and attachments (P1.3-6d) subscribe later.
"""

from collections.abc import Callable
from dataclasses import dataclass

from horkos.files.decide import Record, Refused, Settings, Unchanged, check_fits, decide
from horkos.files.evolve import evolve
from horkos.files.model import FileBook, FileRecord
from horkos.files.store import FileStore
from horkos.ledger import LedgerStore, StoredEvent
from horkos.logs import event as log_event
from horkos.logs import log_error
from horkos.rooms import RoomService


@dataclass(frozen=True, slots=True)
class FileChange:
    """What a listener is told: the stored file.uploaded, and the record it made."""

    event: StoredEvent
    record: FileRecord


@dataclass(frozen=True, slots=True)
class Outcome:
    """What a Record did: the record that stands, and whether it was written now. `message` says
    it in plain words, and can hold the file's name; `event` is what was written, None when
    nothing was."""

    record: FileRecord
    changed: bool
    message: str
    event: StoredEvent | None = None


type Listener = Callable[[FileChange], None]


class FileService:
    """The files of one ledger's rooms, the store that keeps their bytes, and the one way to
    record one. Made by start_files (horkos.files.start)."""

    def __init__(self, ledger: LedgerStore, rooms: RoomService, store: FileStore,
                 settings: Settings, book: FileBook) -> None:  # fmt: skip
        self.ledger, self.rooms, self.store, self.settings = ledger, rooms, store, settings
        self._book = book
        self._listeners: list[Listener] = []

    @property
    def book(self) -> FileBook:
        """The records now. Never changes once read: hold it for as long as you like."""
        return self._book

    def subscribe(self, listener: Listener) -> None:
        """Tell `listener` of every file recorded from now on, after those before it."""
        with self.rooms.serialized():
            self._listeners.append(listener)

    def check_fits(self, room: str, size: int, key: str | None = None) -> None:
        """Raise what a file of `size` bytes, new to `room`, would be refused with now, before
        any byte is read; nothing when it would fit, or when `key` made a record of this room and
        size. A pre-check only, without the lock: the decision is handle's (horkos.files.decide)."""
        check_fits(self.rooms.book, self._book, room, size, self.settings, key)

    def handle(self, action: Record) -> Outcome:
        """Decide `action`, write its event if it has one, and tell the listeners. Raises
        FileRefused, or RoomError for a room that isn't there, with nothing written."""
        with self.rooms.serialized():
            decision = decide(self.rooms.book, self._book, action, self.settings)
            if isinstance(decision, Refused):
                raise decision.error
            if isinstance(decision, Unchanged):
                return Outcome(decision.record, False, decision.message)
            with self.ledger.transaction() as work:
                stored = work.append(decision.event)
            self._book = evolve(self._book, stored, self.rooms.book)
            record = self._book.records.get(stored.seq)
            assert record is not None  # noqa: S101 - evolve has just added it.
            log_event("files.recorded", f"Recorded {record.id} in {record.room}, {record.size} "
                      f"bytes, by {record.by}.", file=record.id, room=record.room,
                      size=record.size, kind=record.kind, existed=action.stored.existed,
                      by=record.by, via=record.via)  # fmt: skip
            self._tell(FileChange(stored, record))
            return Outcome(record, True, f"Recorded {record.id} in {record.room}.", stored)

    def _tell(self, change: FileChange) -> None:
        for listener in self._listeners:
            try:
                listener(change)
            except Exception as error:  # A listener's bug never undoes a change that stands.
                name = getattr(listener, "__qualname__", type(listener).__name__)
                log_error(error, event="files.listener_failed",
                          affected=f"the listener {name}, told of {change.record.id}",
                          action="kept the change and told the next listener",
                          room=change.record.room, file=change.record.id)  # fmt: skip
