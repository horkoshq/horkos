"""ThreadService: the one writer of thread and message events, and the only part of
horkos.threads with I/O.

It holds the current ThreadBook, the LedgerStore, the settings, the clock, the room service,
`file_book` and the listeners. It has no lock of its own: every action decides under
rooms.serialized(), the room service's re-entrant lock (ADR-0011), so the room's status it reads
can't change before its event is written, and no post commits after its room's room.ended. The
file service decides under the same lock, so the file book a post reads can't change before its
message is written. `file_book` is a callable, not the file service, so threads depend on the
file book's shape only. For each action, under that lock, it:
1. looks up a post's Idempotency-Key with reader.find_key, since messages aren't in memory, and
   upcasts what it finds, as stored, so a retry of a version 1 post compares against `files: []`;
2. decides against rooms.book, the current ThreadBook and file_book() (horkos.threads.decide);
3. writes the event in one store.transaction();
4. evolves the book with the stored event and swaps the reference, unless it's a message;
5. logs the change, with ids and counts, never text, file names or file ids;
6. tells each listener, in order, still under the lock;
7. returns the Outcome. A refusal raises ThreadError or RoomError, and nothing is written.

Reads never take the lock: the book is immutable, and a reader takes the current reference.

A listener is a Callable[[ThreadChange], None]. It must be quick and must not block. One that
raises is logged once as threads.listener_failed, with an error id, and never undoes the change
or stops the next one. The live view (P1.3-3) is the first; delivery (P1.5-1) subscribes to
message.posted later.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

from horkos.files.model import FileBook
from horkos.ledger import Clock, LedgerStore, StoredEvent, upcast
from horkos.logs import event as log_event
from horkos.logs import log_error
from horkos.rooms import RoomService
from horkos.threads.actions import Post, Settings, ThreadAction
from horkos.threads.decide import Refused, Unchanged, decide
from horkos.threads.describe import message_id
from horkos.threads.events import POSTED
from horkos.threads.evolve import evolve
from horkos.threads.model import EMPTY, Thread, ThreadBook

LOGGED = {"thread.opened": ("threads.opened", "Opened"),
          "thread.renamed": ("threads.renamed", "Renamed"),
          "thread.tagged": ("threads.tagged", "Retagged"),
          "thread.completed": ("threads.completed", "Completed"),
          "thread.reopened": ("threads.reopened", "Reopened")}  # fmt: skip


@dataclass(frozen=True, slots=True)
class ThreadChange:
    """What a listener is told: the stored event, the thread before it (None for a new one), and
    the thread after it. For a post, both are the thread it was posted to."""

    event: StoredEvent
    before: Thread | None
    after: Thread


@dataclass(frozen=True, slots=True)
class Outcome:
    """What an action did: the thread as it is now, and whether anything changed. `message` says
    it in plain words; `event` is what was written, None when nothing was. `posted` is a post's
    message as stored: the one written, or the one a retry found."""

    thread: Thread
    changed: bool
    message: str
    event: StoredEvent | None = None
    posted: StoredEvent | None = None


type Listener = Callable[[ThreadChange], None]


class ThreadService:
    """The threads of one ledger, the messages posted to them, and the one way to change both."""

    def __init__(self, store: LedgerStore, rooms: RoomService, settings: Settings, clock: Clock,
                 book: ThreadBook = EMPTY, *,
                 file_book: Callable[[], FileBook]) -> None:  # fmt: skip
        self.store, self.rooms, self.settings, self._clock = store, rooms, settings, clock
        self._book, self.file_book = book, file_book
        self._listeners: list[Listener] = []

    @property
    def book(self) -> ThreadBook:
        """The threads now. Never changes once read: hold it for as long as you like."""
        return self._book

    def subscribe(self, listener: Listener) -> None:
        """Tell `listener` of every change and post from now on, after those before it."""
        with self.rooms.serialized():
            self._listeners.append(listener)

    def handle(self, action: ThreadAction) -> Outcome:
        """Decide `action`, write its event if it has one, and tell the listeners. Raises
        ThreadError, or RoomError for a room that isn't there, with nothing written."""
        with self.rooms.serialized():
            previous = None
            if isinstance(action, Post) and action.key is not None:
                found = self.store.reader.find_key(action.key)
                previous = None if found is None else upcast(found)
            now = datetime.fromtimestamp(self._clock() / 1_000_000, UTC)
            decision = decide(self.rooms.book, self._book, action, self.settings, now, previous,
                              files=self.file_book())  # fmt: skip
            if isinstance(decision, Refused):
                raise decision.error
            if isinstance(decision, Unchanged):
                return Outcome(decision.thread, False, decision.message, posted=decision.posted)
            with self.store.transaction() as work:
                stored = work.append(decision.event)
            if stored.type == POSTED:
                return self._posted(stored, cast(Thread, decision.thread))  # A post's is set.
            self._book = evolve(self._book, stored, self.rooms.book)
            room, thread_id = str(stored.payload["room"]), str(stored.payload["thread"])
            after = self._book.threads[(room, thread_id)]
            name, verb = LOGGED[stored.type]
            log_event(name, f"{verb} {after.ref}, by {stored.actor}.", room=room,
                      thread=thread_id, by=stored.actor, via=stored.payload["via"],
                      has_reason=stored.payload.get("reason") is not None)  # fmt: skip
            self._tell(ThreadChange(stored, decision.thread, after))
            return Outcome(after, True, f"{verb} {after.ref}.", stored)

    def _posted(self, stored: StoredEvent, thread: Thread) -> Outcome:
        shown = message_id(self.settings.messages.id_prefix, stored.seq)
        log_event("messages.posted", f"Posted {shown} to {thread.ref}, by {stored.actor}.",
                  room=thread.room, thread=thread.id, message=shown, by=stored.actor,
                  via=stored.payload["via"], chars=len(str(stored.payload["text"])),
                  files=len(cast(list[int], stored.payload["files"])))  # fmt: skip
        self._tell(ThreadChange(stored, thread, thread))
        return Outcome(thread, True, f"Posted {shown} to {thread.ref}.", stored, stored)

    def _tell(self, change: ThreadChange) -> None:
        for listener in self._listeners:
            try:
                listener(change)
            except Exception as error:  # A listener's bug never undoes a change that stands.
                name = getattr(listener, "__qualname__", type(listener).__name__)
                log_error(error, event="threads.listener_failed",
                          affected=f"the listener {name}, told of {change.after.ref}",
                          action="kept the change and told the next listener",
                          room=change.after.room, thread=change.after.id)  # fmt: skip
