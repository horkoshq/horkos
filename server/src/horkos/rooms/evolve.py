"""evolve(book, event): the rooms after one more event. The only code that turns events into rooms.

It's pure: given the rooms so far and one stored event, upcast, it returns a new book and changes
nothing. Replay runs it over the ledger at start (horkos.rooms.replay), and the service runs it on
each event it writes (horkos.rooms.service). Both run the same function on the same events, so
the live book and a rebuild from the ledger can't drift.

It refuses an impossible history instead of guessing, with ReplayError and the event's seq: an
event for a room that doesn't exist, a second room.created for a room or a number, a change to an
ended room other than a rename, a room.* type it doesn't know, and a payload that isn't one of
its type's.
"""

from collections.abc import Mapping
from dataclasses import replace

from horkos.json_data import JsonData
from horkos.ledger import StoredEvent
from horkos.rooms.events import (
    CREATE_KEY,
    CREATED,
    FIRST_ROOM_KEY,
    RENAMED,
    STATUS_AFTER,
    STREAM,
    ReplayError,
    stream_for,
)
from horkos.rooms.model import Opened, Room, RoomBook, Stamp, Status


def _required(event: StoredEvent, name: str) -> str:
    value: JsonData = event.payload.get(name)
    if isinstance(value, str) and value:
        return value
    raise ReplayError(event.seq, f"its {name} isn't text")


def _reason(event: StoredEvent) -> str | None:
    value: JsonData = event.payload.get("reason")
    if value is None or (isinstance(value, str) and value):
        return value
    raise ReplayError(event.seq, "its reason isn't text or null")


def evolve(book: RoomBook, event: StoredEvent) -> RoomBook:
    """The book after `event`. Raises ReplayError for an impossible history."""
    if event.type == CREATED:
        return _created(book, event)
    if event.type != RENAMED and event.type not in STATUS_AFTER:
        raise ReplayError(event.seq, f"{event.type} isn't a room event this Horkos knows")
    room_id = event.stream.removeprefix(STREAM)
    room = book.rooms.get(room_id) if event.stream.startswith(STREAM) else None
    if room is None:
        raise ReplayError(event.seq, f"it changes {event.stream}, a room that doesn't exist")
    via = _required(event, "via")
    if event.type == RENAMED:
        _required(event, "previous")
        title = _required(event, "title")
        return book.with_room(replace(room, title=title, revision=event.seq))
    if room.status is Status.ENDED:
        raise ReplayError(event.seq, f"it's {event.type}, but {room.id} has ended")
    stamp = Stamp(event.time, event.actor, via, _reason(event))
    status = STATUS_AFTER[event.type]
    return book.with_room(replace(room, status=status, changed=stamp, revision=event.seq))


def _created(book: RoomBook, event: StoredEvent) -> RoomBook:
    payload: Mapping[str, JsonData] = event.payload
    room_id, title, via = (_required(event, name) for name in ("id", "title", "via"))
    number, status = payload.get("number"), payload.get("status")
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise ReplayError(event.seq, "its number isn't a whole number from 1")
    if status not in (Status.ACTIVE, Status.PAUSED) or not isinstance(status, str):
        raise ReplayError(event.seq, "its status isn't active or paused")
    if event.stream != stream_for(room_id) or not room_id.endswith(f"-{number}"):
        raise ReplayError(event.seq, f"its id {room_id} doesn't match its stream and number")
    if room_id in book.rooms or number in book.numbers:
        raise ReplayError(event.seq, f"it creates {room_id} again")
    stamp = Stamp(event.time, event.actor, via)
    room = Room(room_id, number, title, Status(status), stamp, stamp, event.seq, event.seq)
    book = book.with_room(room)
    key = event.key
    if key is not None and (key == FIRST_ROOM_KEY or key.startswith(CREATE_KEY)):
        book = book.with_key(key, Opened(room_id, title, room.status))
    return book
