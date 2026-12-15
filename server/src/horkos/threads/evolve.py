"""evolve(book, event, rooms): the threads after one more event. The only code that turns thread
events into threads.

It's pure: given the threads so far, one stored thread event, upcast, and the rooms, it returns a
new book and changes nothing. Replay runs it at start (horkos.threads.replay) and the service on
each event it writes (horkos.threads.service), so the live book and a rebuild can't drift.
message.posted is never evolved: messages are a log, read from the ledger a page at a time.

It refuses an impossible history instead of guessing, with ReplayError (threads.bad-history) and
the event's seq: a thread event for a room the room book doesn't have, an event whose stream isn't
its thread's, a second thread.opened for an id, thread.opened for main, a change to a thread that
doesn't exist, a change decide would never write (completing a completed thread, reopening an
open one, a retag that changes nothing or doesn't add up), a payload that isn't its type's, and
a thread.* type it doesn't know.
"""

from dataclasses import replace

from horkos.json_data import JsonData
from horkos.ledger import StoredEvent
from horkos.rooms import RoomBook, Stamp
from horkos.threads import events
from horkos.threads.events import ReplayError
from horkos.threads.model import Opened, Thread, ThreadBook, ThreadStatus
from horkos.threads.text import MAIN

STATUS_AFTER = {events.COMPLETED: ThreadStatus.COMPLETED, events.REOPENED: ThreadStatus.OPEN}


def _text(event: StoredEvent, name: str) -> str:
    value: JsonData = event.payload.get(name)
    if isinstance(value, str) and value:
        return value
    raise ReplayError(event.seq, f"its {name} isn't text")


def _tags(event: StoredEvent, name: str) -> tuple[str, ...]:
    value: JsonData = event.payload.get(name)
    if isinstance(value, list) and all(isinstance(each, str) and each for each in value):
        found = tuple(str(each) for each in value)
        if found == tuple(sorted(set(found))):
            return found
    raise ReplayError(event.seq, f"its {name} isn't a sorted list of distinct tags")


def _reason(event: StoredEvent) -> str | None:
    value: JsonData = event.payload.get("reason")
    if value is None or (isinstance(value, str) and value):
        return value
    raise ReplayError(event.seq, "its reason isn't text or null")


def evolve(book: ThreadBook, event: StoredEvent, rooms: RoomBook) -> ThreadBook:
    """The book after `event`. Raises ReplayError for an impossible history."""
    if event.type not in events.TYPES:
        raise ReplayError(event.seq, f"{event.type} isn't a thread event this Horkos knows")
    room, thread_id, via = _text(event, "room"), _text(event, "thread"), _text(event, "via")
    if room not in rooms.rooms:
        raise ReplayError(event.seq, f"it's for {room}, a room that doesn't exist")
    if event.stream != events.thread_stream(room, thread_id):
        raise ReplayError(event.seq, f"its stream {event.stream} isn't {room}/{thread_id}'s")
    if event.type == events.OPENED:
        return _opened(book, event, room, thread_id, via)
    thread = book.threads.get((room, thread_id))
    if thread is None:
        raise ReplayError(event.seq, f"it changes {room}/{thread_id}, a thread that doesn't exist")
    if event.type == events.RENAMED:
        _text(event, "previous")
        return book.with_thread(replace(thread, title=_text(event, "title"), revision=event.seq))
    if event.type == events.TAGGED:
        return book.with_thread(replace(thread, tags=_retagged(event, thread), revision=event.seq))
    status = STATUS_AFTER[event.type]
    if thread.status is status:
        raise ReplayError(event.seq, f"it's {event.type}, but {thread.ref} is {status} already")
    stamp = Stamp(event.time, event.actor, via, _reason(event))
    return book.with_thread(replace(thread, status=status, changed=stamp, revision=event.seq))


def _opened(
    book: ThreadBook, event: StoredEvent, room: str, thread_id: str, via: str
) -> ThreadBook:
    if thread_id == MAIN:
        raise ReplayError(event.seq, f"it opens {room}/main, which is a rule, never an event")
    if (room, thread_id) in book.threads:
        raise ReplayError(event.seq, f"it opens {room}/{thread_id} again")
    title, tags = _text(event, "title"), _tags(event, "tags")
    stamp = Stamp(event.time, event.actor, via)
    thread = Thread(room, thread_id, title, ThreadStatus.OPEN, tags, stamp, stamp, event.seq)
    book = book.with_thread(thread)
    if event.key is not None and event.key.startswith(events.OPEN_KEY):
        book = book.with_key(event.key, Opened(room, thread_id, title, tags))
    return book


def _retagged(event: StoredEvent, thread: Thread) -> tuple[str, ...]:
    after, added, removed = (_tags(event, name) for name in ("tags", "added", "removed"))
    expected = tuple(sorted((set(thread.tags) | set(added)) - set(removed)))
    real = set(added).isdisjoint(thread.tags) and set(removed) <= set(thread.tags)
    if after != expected or after == thread.tags or not real:
        raise ReplayError(event.seq, f"its tags don't follow from {thread.ref}'s, or don't change")
    return after
