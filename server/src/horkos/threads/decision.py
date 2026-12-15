"""What decide returns, and the checks its orders share: the text rules, finding the room and
the thread, and the open-thread and tag rules. Pure, like decide (horkos.threads.decide)."""

from collections.abc import Callable
from dataclasses import dataclass

from horkos.ledger import NewEvent, StoredEvent
from horkos.rooms import Room, RoomBook, RoomError
from horkos.rooms.errors import not_found as room_not_found
from horkos.text_rules import TextError
from horkos.threads import errors
from horkos.threads import text as rules
from horkos.threads.actions import Settings
from horkos.threads.model import Thread, ThreadBook, ThreadStatus


@dataclass(frozen=True, slots=True)
class Write:
    """Write `event`; `thread` is the thread before it, None for a new one."""

    event: NewEvent
    thread: Thread | None = None


@dataclass(frozen=True, slots=True)
class Unchanged:
    """Nothing to write: the thread is so already, or a retry. `posted` is a retried post's
    message, as stored."""

    thread: Thread
    message: str
    posted: StoredEvent | None = None


@dataclass(frozen=True, slots=True)
class Refused:
    error: RoomError


type Decision = Write | Unchanged | Refused


def clean[*A](rule: Callable[[*A], str], kind: str, *args: *A) -> str:
    """`rule` applied to `args`, or the ThreadError of `kind` naming the text rule broken."""
    try:
        return rule(*args)
    except TextError as refused:
        raise errors.bad_text(refused.what, refused.fix, kind) from None


def clean_tags(given: tuple[str, ...]) -> tuple[str, ...]:
    """`given`, each of the tag shape, sorted and unique."""
    return tuple(sorted({clean(rules.check_tag, "tag", tag) for tag in given}))


def main_title(settings: Settings) -> str:
    """threads.main_title as a title: the config has checked it fits."""
    return rules.clean_title(settings.threads.main_title, settings.threads.title_max_chars)


def find_room(rooms: RoomBook, reference: str) -> Room:
    if (room := rooms.find(reference)) is None:
        raise room_not_found(reference)
    return room


def find_thread(rooms: RoomBook, threads: ThreadBook, room: Room, reference: str,
                settings: Settings) -> Thread:  # fmt: skip
    if (found := threads.thread(rooms, room.id, reference, main_title(settings))) is None:
        raise errors.not_found(room, reference)
    return found


def check_open(threads: ThreadBook, room: Room, settings: Settings, doing: str) -> None:
    """One more open thread must fit threads.max_open, main counted. Lowering it never
    completes a thread: only opening and reopening meet it."""
    stored = [t.id for t in threads.in_room(room.id) if t.status is ThreadStatus.OPEN]
    open_ids = [rules.MAIN, *stored]
    if len(open_ids) >= settings.threads.max_open:
        raise errors.too_many_open(room, open_ids, settings.threads.max_open, doing)


def check_tags(
    ref: str, added: tuple[str, ...], after: tuple[str, ...], settings: Settings
) -> None:
    """Only added tags meet the vocabulary, and only a change that adds tags meets max_tags, so
    taking a tag off the list, or lowering the limit, never blocks keeping or removing tags."""
    vocabulary = settings.threads.tags
    for tag in added:
        if vocabulary and tag not in vocabulary:
            raise errors.unknown_tag(tag, vocabulary)
    if added and len(after) > settings.threads.max_tags:
        raise errors.too_many_tags(ref, len(after), settings.threads.max_tags)
