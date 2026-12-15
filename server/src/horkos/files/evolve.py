"""evolve(book, event, rooms): the files after one more event. The only code that turns file
events into records.

It's pure: given the book so far, one stored file event, upcast, and the rooms, it returns a new
book and changes nothing. The rebuild at start (horkos.files.start) and the service on each event
it writes (horkos.files.service) both run it, so the live book and a rebuild can't drift.

It refuses an impossible history instead of guessing, with ReplayError (files.bad-history) and
the event's seq: a file.* type it doesn't know; a record for a room the room book doesn't have,
or in a stream that isn't its room's; a second record with the same key; a sha256 that isn't 64
lowercase hex digits; a size that isn't a whole number from 1, or that differs from the size
another record gives the same bytes; and a payload that isn't its type's.
"""

from horkos.files import events
from horkos.files.events import ReplayError
from horkos.files.model import FileBook, FileRecord
from horkos.files.store import HASH
from horkos.json_data import JsonData
from horkos.ledger import StoredEvent
from horkos.rooms import RoomBook

KINDS = frozenset({"image", "pdf", "text"})


def _text(event: StoredEvent, name: str) -> str:
    value: JsonData = event.payload.get(name)
    if isinstance(value, str) and value:
        return value
    raise ReplayError(event.seq, f"its {name} isn't text")


def _size(event: StoredEvent, sha256: str, book: FileBook) -> int:
    value: JsonData = event.payload.get("size")
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ReplayError(event.seq, "its size isn't a whole number of bytes from 1")
    if (known := book.sizes.get(sha256)) is not None and known != value:
        raise ReplayError(event.seq, f"its size, {value}, isn't {known}, the size of those bytes")
    return value


def evolve(book: FileBook, event: StoredEvent, rooms: RoomBook) -> FileBook:
    """The book after `event`. Raises ReplayError for an impossible history."""
    if event.type not in events.TYPES:
        raise ReplayError(event.seq, f"{event.type} isn't a file event this Horkos knows")
    room = _text(event, "room")
    if room not in rooms.rooms:
        raise ReplayError(event.seq, f"it's for {room}, a room that doesn't exist")
    if event.stream != events.stream_for(room):
        raise ReplayError(event.seq, f"its stream {event.stream} isn't {room}'s")
    sha256 = _text(event, "sha256")
    if HASH.fullmatch(sha256) is None:
        raise ReplayError(event.seq, "its sha256 isn't 64 lowercase hex digits")
    size = _size(event, sha256, book)
    kind = _text(event, "kind")
    if kind not in KINDS:
        raise ReplayError(event.seq, f"its kind, {kind}, isn't image, pdf or text")
    if event.key is not None and (made := book.keys.get(event.key)) is not None:
        raise ReplayError(event.seq, f"its key made {made.id} already")
    record = FileRecord(f"{book.prefix}-{event.seq}", event.seq, room, sha256, size, kind,
                        _text(event, "media_type"), _text(event, "name"), event.actor,
                        _text(event, "via"), event.time)  # fmt: skip
    return book.with_record(record, event.key)
