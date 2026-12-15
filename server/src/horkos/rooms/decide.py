"""decide(book, action, settings, now): what an action does, without doing it.

It's pure: it reads no clock, file or config of its own. `now` is the time in the server's local
time zone, for a default title's {date}, and `settings` is the rooms section. It returns a
Decision: the event to write, Unchanged with the room, or Refused with a RoomError.

The order of checks is fixed, so a request with two problems always gets the same answer:
1. The text is valid: the title and reason rules (horkos.rooms.text), or 422 rooms.bad-title or
   rooms.bad-reason. A body that isn't one the API reads was refused with 400 before this.
2. The room exists, or 404 rooms.not-found.
3. If-Match, when sent, names the room's revision, or 412 rooms.changed.
4. The action is allowed from the room's status: pause and resume aren't from ended, 409
   rooms.ended. Rename and end are allowed from every status.
5. The room is already in that state: Unchanged, and nothing is written.
6. The active limit: resuming beyond rooms.max_active is 409 rooms.too-many-active.
7. A reason rooms.reason_required asks for is missing: 422 rooms.reason-required.
8. The event to write.

Create runs 1, then the retry check (a creation key seen before gives the room it made, or 409
rooms.key-reused when the title or status differs), then 6 unless it's opened paused, then 8.
"""

from dataclasses import dataclass
from datetime import date, datetime

from horkos.config import RoomsSection
from horkos.ledger import NewEvent
from horkos.rooms import errors, events
from horkos.rooms.actions import Change, Create, Rename, Resume, RoomAction
from horkos.rooms.model import ALREADY, Room, RoomBook, Status
from horkos.rooms.text import TextError, clean_reason, clean_title, filled_title, local_date


@dataclass(frozen=True, slots=True)
class Opening:
    """A room.created to write once the ledger gives out its number, in the same transaction:
    the id, and a default title's {number}, need it."""

    action: Create
    title: str | None
    """The title given, cleaned, or None for rooms.default_title."""
    settings: RoomsSection
    opened: date

    def event(self, number: int) -> NewEvent:
        room_id = f"{self.settings.id_prefix}-{number}"
        title = self.title or filled_title(self.settings, number, self.opened)
        payload = events.created(room_id, number, title, self.action.status, self.action.via)
        stream, by, key = events.stream_for(room_id), self.action.by, self.action.key
        return NewEvent(stream, events.CREATED, by, payload, events.VERSION, key)


@dataclass(frozen=True, slots=True)
class Write:
    """Write `event`; `room` is the room before it, None for a new one."""

    event: NewEvent | Opening
    room: Room | None = None


@dataclass(frozen=True, slots=True)
class Unchanged:
    """The room is in that state already: nothing is written."""

    room: Room
    message: str


@dataclass(frozen=True, slots=True)
class Refused:
    error: errors.RoomError


type Decision = Write | Unchanged | Refused


def decide(book: RoomBook, action: RoomAction, settings: RoomsSection, now: datetime) -> Decision:
    """What `action` does to `book`, by the order of checks above."""
    try:
        if isinstance(action, Create):
            return _create(book, action, settings, now)
        return _on_room(book, action, settings)
    except errors.RoomError as error:
        return Refused(error)


def _clean(text: str, settings: RoomsSection, kind: str) -> str:
    try:
        if kind == "title":
            return clean_title(text, settings.title_max_chars)
        return clean_reason(text, settings.reason_max_chars)
    except TextError as refused:
        raise errors.bad_text(refused.what, refused.fix, kind) from None


def _create(book: RoomBook, action: Create, settings: RoomsSection, now: datetime) -> Decision:
    title = _clean(action.title, settings, "title") if action.title is not None else None
    opened = book.keys.get(action.key) if action.key is not None else None
    if opened is not None:
        room = book.rooms[opened.room]
        made = local_date(room.created.at, now.tzinfo)
        expected = title or filled_title(settings, room.number, made)
        if (expected, action.status) != (opened.title, opened.status):
            raise errors.key_reused(room.id)
        return Unchanged(room, f"{room.id} was opened by this request already.")
    if not action.paused:
        _check_limit(book, settings, "open an active room")
    return Write(Opening(action, title, settings, now.date()))


def _on_room(book: RoomBook, action: Rename | Change, settings: RoomsSection) -> Decision:
    if isinstance(action, Rename):
        text: str | None = _clean(action.title, settings, "title")
    else:
        text = _clean(action.reason, settings, "reason") if action.reason is not None else None
    room = book.find(action.room)
    if room is None:
        raise errors.not_found(action.room)
    if action.if_match is not None and room.revision not in action.if_match:
        raise errors.changed(room)
    stream = events.stream_for(room.id)
    if isinstance(action, Rename):
        if text == room.title:
            return Unchanged(room, f"{room.id} has that title already.")
        payload = events.renamed(text or room.title, room.title, action.via)
        return Write(NewEvent(stream, events.RENAMED, action.by, payload), room)
    if room.status is Status.ENDED and action.after is not Status.ENDED:
        raise errors.ended(room, action.verb)
    if room.status is action.after:
        return Unchanged(room, ALREADY[room.status].format(room.id))
    if isinstance(action, Resume):
        _check_limit(book, settings, f"resume {room.id}")
    if text is None and action.name in settings.reason_required:
        raise errors.reason_required(room, action.name, action.gerund)
    payload = events.changed(text, action.via)
    return Write(NewEvent(stream, events.PREFIX + action.verb, action.by, payload), room)


def _check_limit(book: RoomBook, settings: RoomsSection, doing: str) -> None:
    active = sorted(book.with_status(Status.ACTIVE), key=lambda room: room.number)
    if len(active) >= settings.max_active:
        raise errors.too_many_active(active, settings.max_active, doing)
