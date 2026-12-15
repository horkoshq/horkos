"""decide(rooms, threads, action, settings, now, previous, files=...): what an action does, without
doing it.

It's pure: it reads no clock, file or config of its own. `previous` is the stored event a post's
Idempotency-Key found in the ledger, upcast, which the service looks up first; `files` is the
room's file book, which a post's attachments are checked against; `now` is read by no rule yet,
and kept so every book's decide has the same shape (ADR-0010). It returns Write with the event,
Unchanged, or Refused with a ThreadError, or a RoomError for rooms.not-found.

The order of checks for an action on a thread is fixed, so two problems always get one answer:
1. The body is valid: the title and reason rules, the shape of each tag and of a given id, or 422
   threads.bad-title, threads.bad-reason, threads.bad-tag or threads.bad-id. A body that can't
   be read was refused with 400 request.bad before this.
2. The room exists, or 404 rooms.not-found.
3. The thread exists in that room, or 404 threads.not-found.
4. If-Match, when sent, names the thread's revision, or 412 threads.changed.
5. The room hasn't ended, or 409 threads.room-ended.
6. The thread isn't main, or 409 threads.main-fixed.
7. Already so: Unchanged, and nothing is written.
8. The thread's rules: reopening beyond threads.max_open is 409 threads.too-many-open; an added
   tag outside threads.tags is 422 threads.unknown-tag; more than threads.max_tags is 422
   threads.too-many-tags.
9. A reason threads.reason_required asks for is missing: 422 threads.reason-required.
10. The event to write.
Steps 1 to 10 are in horkos.threads.lifecycle.

Opening a thread runs 1, 2, then the retry check (a creation key seen before gives the thread it
opened, or 409 threads.key-reused when the room, title, id or tags differ), then 5, then the id
(a given id that's taken is 409 threads.id-taken; with none, one is made), then 8, then writes.

A post runs, in this order:
1. the message text rules, or 422 messages.bad-text;
2. the attachment list by itself: more than messages.max_files, a reference that isn't one, or
   a file named twice, 422 messages.too-many-files, messages.unknown-file or
   messages.duplicate-file;
3. the room exists, or 404 rooms.not-found;
4. the thread exists, or 404 threads.not-found;
5. the retry check, before the status checks, so a retry of a post that landed just before the
   room ended still gets its message back: the same room, thread, text and files, compared as
   seqs in order, give it back, else 409 messages.key-reused;
6. the room hasn't ended, or 409 messages.room-ended;
7. the thread isn't completed, or 409 messages.thread-completed;
8. each file, in the order sent, has a record of this room, or 422 messages.unknown-file or
   messages.file-elsewhere;
9. write message.posted at version 2.
Steps 2 and 8, and why they are where they are, are in horkos.threads.attachments.
"""

from datetime import datetime

from horkos.files.model import FileBook
from horkos.ledger import NewEvent, StoredEvent
from horkos.rooms import RoomBook, RoomError, Status
from horkos.threads import attachments, errors, events
from horkos.threads import text as rules
from horkos.threads.actions import OpenThread, Post, Settings, ThreadAction
from horkos.threads.decision import (
    Decision,
    Refused,
    Unchanged,
    Write,
    check_open,
    check_tags,
    clean,
    clean_tags,
    find_room,
    find_thread,
)
from horkos.threads.lifecycle import on_thread
from horkos.threads.model import ThreadBook, ThreadStatus

__all__ = ["Decision", "Refused", "Unchanged", "Write", "decide"]


def decide(rooms: RoomBook, threads: ThreadBook, action: ThreadAction, settings: Settings,
           now: datetime, previous: StoredEvent | None = None, *,
           files: FileBook) -> Decision:  # fmt: skip
    """What `action` does, by the orders of checks above."""
    del now  # No rule reads the time yet.
    try:
        if isinstance(action, OpenThread):
            return _open(rooms, threads, action, settings)
        if isinstance(action, Post):
            return _post(rooms, threads, files, action, settings, previous)
        return on_thread(rooms, threads, action, settings)
    except RoomError as error:
        return Refused(error)


def _open(rooms: RoomBook, threads: ThreadBook, action: OpenThread, s: Settings) -> Decision:
    title = clean(rules.clean_title, "title", action.title, s.threads.title_max_chars)
    given = None
    if action.id is not None:
        given = clean(rules.check_id, "id", action.id, s.threads.id_max_chars)
    tags = clean_tags(action.tags)
    room = find_room(rooms, action.room)
    if action.key is not None and (opened := threads.keys.get(action.key)) is not None:
        thread = threads.threads[(opened.room, opened.thread)]
        asked = (room.id, title, tags, given or opened.thread)
        if asked != (opened.room, opened.title, opened.tags, opened.thread):
            raise errors.key_reused(thread.ref)
        return Unchanged(thread, f"{thread.ref} was opened by this request already.")
    if room.status is Status.ENDED:
        raise errors.room_ended(room)
    taken = {thread.id for thread in threads.in_room(room.id)} | {rules.MAIN}
    if given in taken:
        raise errors.id_taken(room, given)
    thread_id = given or rules.made_id(title, taken, s.threads.id_max_chars)
    check_open(threads, room, s, f"open a thread in {room.id}")
    check_tags(f"{room.id}/{thread_id}", tags, tags, s)
    payload = events.opened(room.id, thread_id, title, tags, action.via)
    stream = events.thread_stream(room.id, thread_id)
    return Write(NewEvent(stream, events.OPENED, action.by, payload, events.VERSION, action.key))


def _post(rooms: RoomBook, threads: ThreadBook, files: FileBook, action: Post, s: Settings,
          previous: StoredEvent | None) -> Decision:  # fmt: skip
    text = clean(rules.clean_message, "text", action.text, s.messages.max_chars)
    seqs = attachments.check_list(action.files, files.prefix, s.messages.max_files, action.room)
    room = find_room(rooms, action.room)
    thread = find_thread(rooms, threads, room, action.thread, s)
    if previous is not None:
        message = f"{s.messages.id_prefix}-{previous.seq}"
        found = tuple(previous.payload.get(name) for name in ("room", "thread", "text", "files"))
        if previous.type != events.POSTED or found != (room.id, thread.id, text, list(seqs)):
            raise errors.message_key_reused(message)
        return Unchanged(thread, f"{message} was posted by this request already.", previous)
    if room.status is Status.ENDED:
        raise errors.message_room_ended(room)
    if thread.status is ThreadStatus.COMPLETED:
        raise errors.thread_completed(thread)
    attachments.check_files(files, room, seqs)
    payload = events.posted(room.id, thread.id, text, seqs, action.via)
    stream = events.messages_stream(room.id, thread.id)
    version = events.POSTED_VERSION
    return Write(NewEvent(stream, events.POSTED, action.by, payload, version, action.key), thread)
