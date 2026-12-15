"""The changes to a thread that exists: rename, tag, complete and reopen, by the order of checks
for an action on a thread (horkos.threads.decide). Pure."""

from horkos.ledger import NewEvent
from horkos.rooms import RoomBook, Status
from horkos.threads import errors, events
from horkos.threads import text as rules
from horkos.threads.actions import Change, RenameThread, Reopen, Settings, TagThread
from horkos.threads.decision import (
    Decision,
    Unchanged,
    Write,
    check_open,
    check_tags,
    clean,
    clean_tags,
    find_room,
    find_thread,
)
from horkos.threads.model import ALREADY, Thread, ThreadBook

type OnThread = RenameThread | TagThread | Change


def _verb(action: OnThread) -> str:
    if isinstance(action, RenameThread):
        return "renamed"
    return "tagged" if isinstance(action, TagThread) else action.verb


def on_thread(rooms: RoomBook, threads: ThreadBook, action: OnThread, s: Settings) -> Decision:
    """Steps 1 to 10 for a thread that exists."""
    text: str | None = None
    add = remove = ()
    if isinstance(action, RenameThread):
        text = clean(rules.clean_title, "title", action.title, s.threads.title_max_chars)
    elif isinstance(action, TagThread):
        add, remove = clean_tags(action.add), clean_tags(action.remove)
    elif action.reason is not None:
        text = clean(rules.clean_reason, "reason", action.reason, s.threads.reason_max_chars)
    room = find_room(rooms, action.room)
    thread = find_thread(rooms, threads, room, action.thread, s)
    if action.if_match is not None and thread.revision not in action.if_match:
        raise errors.changed(thread)
    if room.status is Status.ENDED:
        raise errors.room_ended(room)
    if thread.main:
        raise errors.main_fixed(thread, _verb(action))
    if isinstance(action, RenameThread):
        return _rename(thread, action, text or thread.title)
    if isinstance(action, TagThread):
        return _tag(thread, action, add, remove, s)
    if thread.status is action.after:
        return Unchanged(thread, ALREADY[thread.status].format(thread.ref))
    if isinstance(action, Reopen):
        check_open(threads, room, s, f"reopen {thread.ref}")
    if text is None and action.name in s.threads.reason_required:
        raise errors.reason_required(thread, action.name, action.gerund)
    payload = events.changed(thread.room, thread.id, text, action.via)
    return Write(_event(thread, events.PREFIX + action.verb, action.by, payload), thread)


def _event(thread: Thread, type_: str, by: str, payload: events.Payload) -> NewEvent:
    return NewEvent(events.thread_stream(thread.room, thread.id), type_, by, payload)


def _rename(thread: Thread, action: RenameThread, title: str) -> Decision:
    if title == thread.title:
        return Unchanged(thread, f"{thread.ref} has that title already.")
    payload = events.renamed(thread.room, thread.id, title, thread.title, action.via)
    return Write(_event(thread, events.RENAMED, action.by, payload), thread)


def _tag(thread: Thread, action: TagThread, add: tuple[str, ...], remove: tuple[str, ...],
         s: Settings) -> Decision:  # fmt: skip
    after = tuple(sorted((set(thread.tags) | set(add)) - set(remove)))
    if after == thread.tags:
        return Unchanged(thread, f"{thread.ref} has those tags already.")
    added = tuple(tag for tag in after if tag not in thread.tags)
    removed = tuple(tag for tag in thread.tags if tag not in after)
    check_tags(thread.ref, added, after, s)
    payload = events.tagged(thread.room, thread.id, after, added, removed, action.via)
    return Write(_event(thread, events.TAGGED, action.by, payload), thread)
