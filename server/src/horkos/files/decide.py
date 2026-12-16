"""decide(rooms, files, action, settings): whether a file kept in the store is recorded for a room,
without doing it; and check_fits, the read-only question an upload asks before its first byte.

decide is pure: it reads no clock, file or config of its own. The action, Record, is made after
the store's finish() has kept the bytes (horkos.files.upload). It returns Write with the event,
Unchanged with the record that stands, or Refused with a RoomError (rooms.not-found) or a
FileRefused. The order of checks is fixed, so two problems always get one answer:
1. The room exists, or 404 rooms.not-found, the rooms' own error.
2. The retry check: an Idempotency-Key the book has seen gives back the record it made, as
   Unchanged, "F-1042 was recorded by this request already.", when the room, sha256 and name
   match; otherwise 409 files.key-reused. It comes before the status check, so a retry of an
   upload that landed just before the room ended still gets its record back.
3. The room hasn't ended, or 409 files.room-ended: an ended room stays for the record. A paused
   room takes files.
4. The same bytes under the same name, already in this room: Unchanged, "R-2 has checkout bug.png
   already, as F-1042.", and nothing is written. The same bytes under another name are a new
   record, which costs no quota.
5. The quota: when the room doesn't hold this sha256 yet and its usage plus the file's size would
   pass files.room_quota_bytes, 413 files.room-full, with the usage, the quota and the size.
6. Write file.uploaded.

check_fits answers 1, 3 and 5 for a file of `size` bytes the room doesn't hold yet: P1.3-6c asks
it with the request's Content-Length before reading a byte, so an upload that can't fit is
refused before it costs any disk. It's a pre-check, never a decision: two uploads can both pass
it and one still be refused after its bytes are kept, because step 5, under the room lock
(horkos.files.service), is the only check that counts.

A key the book has seen, sent to the same room with the same size as its record, skips 3 and 5,
so step 2 keeps its promise through the route: a retry gets its record back, or files.key-reused
when its bytes or name differ, even after its room ended or filled. Only a retry's own size
passes, so a reused key can't carry another file past the quota; a refused one's bytes stay
until the next start's sweep, as any refused upload's do. Without a key, the pre-check can't know
the bytes yet, so it counts the whole size: the same bytes under the same name, sent again to a
room too full for them, are refused with files.room-full before step 4 could find them.
"""

from dataclasses import dataclass

from horkos.config import FilesSection
from horkos.files import errors, events
from horkos.files.errors import FileRefused
from horkos.files.model import FileBook, FileRecord
from horkos.files.upload import Stored
from horkos.ledger import NewEvent
from horkos.rooms import Room, RoomBook, RoomError, Status
from horkos.rooms.errors import not_found


@dataclass(frozen=True, slots=True)
class Settings:
    """What decide reads of the files section: the quota, and the id prefix records are shown
    with."""

    room_quota_bytes: int
    id_prefix: str

    @classmethod
    def of(cls, files: FilesSection) -> "Settings":
        return cls(files.room_quota_bytes, files.id_prefix)


@dataclass(frozen=True, slots=True, kw_only=True)
class Record:
    """Record `stored`, kept in the store, for `room`, a reference as typed: R-2, r-2 or 2. `key`
    is files.upload:<Idempotency-Key> when the request sent one."""

    room: str
    stored: Stored
    by: str
    via: str
    key: str | None = None


@dataclass(frozen=True, slots=True)
class Write:
    event: NewEvent


@dataclass(frozen=True, slots=True)
class Unchanged:
    """Nothing to write: `record` stands already."""

    record: FileRecord
    message: str


@dataclass(frozen=True, slots=True)
class Refused:
    error: RoomError | FileRefused


type Decision = Write | Unchanged | Refused


def _room(rooms: RoomBook, reference: str) -> Room:
    if (room := rooms.find(reference)) is None:
        raise not_found(reference)
    return room


def _open(room: Room) -> None:
    if room.status is Status.ENDED:
        raise errors.room_ended(room.id)


def _fits(files: FileBook, room: Room, size: int, settings: Settings) -> None:
    usage, quota = files.usage(room.id), settings.room_quota_bytes
    if usage + size > quota:
        raise errors.room_full(room.id, usage, quota, size)


def check_fits(rooms: RoomBook, files: FileBook, room: str, size: int, settings: Settings,
               key: str | None = None) -> None:  # fmt: skip
    """Nothing when a file of `size` bytes, new to the room, would be recorded now, or when `key`
    (files.upload:<Idempotency-Key>) made a record of this room and size, which decide answers;
    otherwise the RoomError or FileRefused decide would refuse it with. A pre-check: see above."""
    found = _room(rooms, room)
    made = None if key is None else files.keys.get(key)
    if made is not None and (made.room, made.size) == (found.id, size):
        return
    _open(found)
    _fits(files, found, size, settings)


def decide(rooms: RoomBook, files: FileBook, action: Record, settings: Settings) -> Decision:
    """What `action` does, by the order of checks above."""
    stored = action.stored
    try:
        room = _room(rooms, action.room)
        if action.key is not None and (made := files.keys.get(action.key)) is not None:
            if (made.room, made.sha256, made.name) != (room.id, stored.sha256, stored.name):
                raise errors.key_reused(made.id)
            return Unchanged(made, f"{made.id} was recorded by this request already.")
        _open(room)
        if (same := files.find(room.id, stored.sha256, stored.name)) is not None:
            return Unchanged(same, f"{room.id} has {stored.name} already, as {same.id}.")
        if not files.holds(room.id, stored.sha256):
            _fits(files, room, stored.size, settings)
    except (RoomError, FileRefused) as error:
        return Refused(error)
    payload = events.payload(room.id, stored, action.via)
    stream = events.stream_for(room.id)
    return Write(NewEvent(stream, events.UPLOADED, action.by, payload, events.VERSION, action.key))
