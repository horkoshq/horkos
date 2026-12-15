"""How a thread and a message are shown: as JSON, in the list's order, and with a tone.

A thread as JSON, as the API sends it and horkos threads --json prints it:

    {"room": "R-2", "id": "checkout-api", "ref": "R-2/checkout-api", "title": "Checkout API",
     "status": "open", "tags": ["backend"], "main": false,
     "created": {"at": "2026-12-15T14:02:11.204000Z", "by": "dana", "via": "token",
                 "reason": null},
     "changed": {"at": "2026-12-15T14:02:11.204000Z", "by": "dana", "via": "token",
                 "reason": null},
     "revision": 612,
     "last_message": {"id": "M-1042", "at": "2026-12-15T15:10:40.019000Z", "by": "dana"}}

A message as JSON:

    {"id": "M-1042", "seq": 1042, "room": "R-2", "thread": "checkout-api", "by": "dana",
     "via": "token", "at": "2026-12-15T15:10:40.019000Z", "text": "The retry path needs a test."}

STATUS_TONES maps each status to a tone of the output kit, and main has its own. design/tokens/
states.json has no thread group, and design/ is exported from the design system and never edited
by hand, so threads are shown with tones, here and nowhere else. A thread group in the design
system would replace this mapping in one change.
"""

from collections.abc import Iterable

from horkos.json_data import JsonData
from horkos.ledger import StoredEvent, iso_time
from horkos.output import ToneName
from horkos.rooms.describe import stamp_json
from horkos.threads.model import Thread, ThreadStatus

STATUS_TONES: dict[ThreadStatus, ToneName] = {
    ThreadStatus.OPEN: ToneName.GO,
    ThreadStatus.COMPLETED: ToneName.QUIET,
}
"""The tone each status is shown in: open is go, completed is quiet."""
MAIN_TONE = ToneName.NEUTRAL
"""main's tone: it's always open, and is the room's own conversation, not a topic."""


def tone(thread: Thread) -> ToneName:
    return MAIN_TONE if thread.main else STATUS_TONES[thread.status]


def message_id(prefix: str, seq: int) -> str:
    """A message's id as shown: messages.id_prefix, a hyphen and its seq, M-1042."""
    return f"{prefix}-{seq}"


def message_json(event: StoredEvent, prefix: str) -> dict[str, JsonData]:
    payload = event.payload
    return {"id": message_id(prefix, event.seq), "seq": event.seq, "room": payload.get("room"),
            "thread": payload.get("thread"), "by": event.actor, "via": payload.get("via"),
            "at": iso_time(event.time), "text": payload.get("text")}  # fmt: skip


def thread_json(thread: Thread, last: StoredEvent | None, prefix: str) -> dict[str, JsonData]:
    """`thread` as JSON, with `last`, its newest message, as last_message."""
    newest: JsonData = None
    if last is not None:
        newest = {"id": message_id(prefix, last.seq), "at": iso_time(last.time), "by": last.actor}
    return {"room": thread.room, "id": thread.id, "ref": thread.ref, "title": thread.title,
            "status": str(thread.status), "tags": list(thread.tags), "main": thread.main,
            "created": stamp_json(thread.created), "changed": stamp_json(thread.changed),
            "revision": thread.revision, "last_message": newest}  # fmt: skip


def activity(thread: Thread, last: StoredEvent | None) -> int:
    """A thread's latest activity, as a seq: its newest message or its latest lifecycle event,
    whichever came later. Seq order is time order in the ledger."""
    return max(thread.revision, last.seq if last is not None else 0)


def ordered(
    found: Iterable[tuple[Thread, StoredEvent | None]],
) -> list[tuple[Thread, StoredEvent | None]]:
    """Threads with their newest messages: main first, then open, then completed; within each,
    the latest activity first, then by id."""

    def rank(item: tuple[Thread, StoredEvent | None]) -> tuple[int, int, str]:
        thread = item[0]
        group = 0 if thread.main else 1 if thread.status is ThreadStatus.OPEN else 2
        return group, -activity(*item), thread.id

    return sorted(found, key=rank)


def etag(thread: Thread) -> str:
    """The thread's strong entity tag: its revision, quoted."""
    return f'"{thread.revision}"'
