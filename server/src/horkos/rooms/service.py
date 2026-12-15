"""RoomService: the one writer of room events, and the only part of horkos.rooms with I/O.

It holds the current RoomBook, a lock, the LedgerStore, the settings, the clock and the
listeners. The lock is the one every book that belongs to a room decides under (ADR-0011): a
re-entrant lock, held through serialized(), so threads and messages (horkos.threads) decide
against the same room status this service writes, and a room listener that calls into them can't
deadlock. For each action, inside the lock, it:
1. decides against the current book (horkos.rooms.decide);
2. writes the event in one store.transaction(), taking a new room's number there with
   next_number("room"), then building and appending its room.created: a rolled-back transaction
   gives the number back, and a retry never takes one, since decide finds its key in the book;
3. evolves the book with the stored event and swaps the reference;
4. tells each listener, in order, still inside the lock, so they see changes in the order they
   were written;
5. returns the Outcome. A refusal raises RoomError, and an unchanged result writes nothing.

Reads never take the lock: the book is immutable, and a reader takes the current reference.

A listener is a Callable[[RoomChange], None]. It must be quick and must not block. One that
raises is logged once as rooms.listener_failed, with an error id, and never undoes the change or
stops the next one. P1.3-3, the live view, is the first, bridging to the event loop with
call_soon_threadsafe; asks (P1.6) and agent sessions (P1.8-2) subscribe later.
"""

import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo

from horkos.config import RoomsSection
from horkos.ledger import Clock, LedgerStore, StoredEvent
from horkos.logs import event, log_error
from horkos.rooms.actions import HORKOS, Create, RoomAction
from horkos.rooms.decide import Opening, Refused, Unchanged, decide
from horkos.rooms.events import FIRST_ROOM_KEY, SEQUENCE, STREAM
from horkos.rooms.evolve import evolve
from horkos.rooms.model import EMPTY, Room, RoomBook

LOGGED = {"room.created": ("rooms.created", "Opened"), "room.renamed": ("rooms.renamed", "Renamed"),
          "room.paused": ("rooms.paused", "Paused"), "room.resumed": ("rooms.resumed", "Resumed"),
          "room.ended": ("rooms.ended", "Ended")}  # fmt: skip


@dataclass(frozen=True, slots=True)
class RoomChange:
    """What a listener is told: the stored event, the room before it (None for a new room) and
    the room after it."""

    event: StoredEvent
    before: Room | None
    after: Room


@dataclass(frozen=True, slots=True)
class Outcome:
    """What an action did: the room as it is now, and whether it changed. `message` says it in
    plain words; `event` is what was written, None when nothing was."""

    room: Room
    changed: bool
    message: str
    event: StoredEvent | None = None


type Listener = Callable[[RoomChange], None]


class RoomService:
    """The rooms of one ledger, and the one way to change them."""

    def __init__(self, store: LedgerStore, settings: RoomsSection, clock: Clock,
                 zone: tzinfo | None = None, book: RoomBook = EMPTY) -> None:  # fmt: skip
        """`zone` is the time zone a default title's {date} is in: None for this machine's
        local one. Tests pin it."""
        self.store, self.settings, self._clock, self._zone = store, settings, clock, zone
        self._book = book
        self._lock = threading.RLock()
        self._listeners: list[Listener] = []

    @property
    def book(self) -> RoomBook:
        """The rooms now. Never changes once read: hold it for as long as you like."""
        return self._book

    @contextmanager
    def serialized(self) -> Generator[None]:
        """Hold the lock every book of a room decides under (ADR-0011). Re-entrant: code that
        holds it may take it again, as a room listener calling the thread service does. Nothing
        takes another book's lock before this one."""
        with self._lock:
            yield

    def subscribe(self, listener: Listener) -> None:
        """Tell `listener` of every change from now on, after those subscribed before it."""
        with self._lock:
            self._listeners.append(listener)

    def now(self) -> datetime:
        """The time now, in the zone a default title's date is worked out in."""
        return datetime.fromtimestamp(self._clock() / 1_000_000, UTC).astimezone(self._zone)

    def handle(self, action: RoomAction) -> Outcome:
        """Decide `action`, write its event if it has one, and tell the listeners. Raises
        RoomError for a refusal, with nothing written."""
        with self._lock:
            decision = decide(self._book, action, self.settings, self.now())
            if isinstance(decision, Refused):
                raise decision.error
            if isinstance(decision, Unchanged):
                return Outcome(decision.room, False, decision.message)
            with self.store.transaction() as work:
                pending = decision.event
                new = pending.event(work.next_number(SEQUENCE)) if isinstance(pending, Opening) \
                    else pending  # fmt: skip
                stored = work.append(new)
            self._book = evolve(self._book, stored)
            after = self._book.rooms[stored.stream.removeprefix(STREAM)]
            name, verb = LOGGED[stored.type]
            reason = stored.payload.get("reason") is not None
            event(name, f"{verb} {after.id}, by {stored.actor}.", room=after.id, by=stored.actor,
                  via=stored.payload["via"], has_reason=reason)  # fmt: skip
            self._tell(RoomChange(stored, decision.room, after))
            return Outcome(after, True, f"{verb} {after.id}.", stored)

    def _tell(self, change: RoomChange) -> None:
        for listener in self._listeners:
            try:
                listener(change)
            except Exception as error:  # A listener's bug never undoes a change that stands.
                name = getattr(listener, "__qualname__", type(listener).__name__)
                log_error(error, event="rooms.listener_failed",
                          affected=f"the listener {name}, told of {change.after.id}",
                          action="kept the change and told the next listener",
                          room=change.after.id)  # fmt: skip

    def open_first(self) -> Outcome | None:
        """Open the first room, by horkos, when rooms.start_with_one is set and the ledger has
        never held one; otherwise do nothing. Once per ledger, ever, through rooms.first-room."""
        if not self.settings.start_with_one or self._book.rooms:
            return None
        done = self.handle(Create(by=HORKOS, via=HORKOS, key=FIRST_ROOM_KEY))
        event("rooms.first_created", f"Opened the first room, {done.room.id}.", room=done.room.id)
        return done
