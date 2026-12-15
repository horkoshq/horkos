"""A thread's lifecycle history: its events, newest first, a page at a time, from its own stream.

Each entry is what a person needs to read the record: seq, when (ISO 8601, UTC), what happened,
by whom, how they were signed in, and why; opening adds the title and tags, a rename the title
and the one before, a retag the tags after and what was added and removed. Messages aren't in
it: they're the thread's other stream. main has no lifecycle, so its history is empty. GET
/api/rooms/{room}/threads/{thread}/history and horkos threads show both read it.
"""

from horkos.json_data import JsonData
from horkos.ledger import EventFilter, LedgerReader, StoredEvent, iso_time, upcast
from horkos.rooms.history import HistoryPage
from horkos.threads.events import OPENED, RENAMED, TAGGED, thread_stream
from horkos.threads.model import Thread

EXTRA = {OPENED: ("title", "tags"), RENAMED: ("title", "previous"),
         TAGGED: ("tags", "added", "removed")}  # fmt: skip
"""The payload fields each type adds to its entry."""


def entry(event: StoredEvent) -> dict[str, JsonData]:
    """One entry of a thread's history."""
    found: dict[str, JsonData] = {
        "seq": event.seq,
        "at": iso_time(event.time),
        "type": event.type,
        "by": event.actor,
        "via": event.payload.get("via"),
        "reason": event.payload.get("reason"),
    }
    return found | {name: event.payload.get(name) for name in EXTRA.get(event.type, ())}


def thread_history(reader: LedgerReader, thread: Thread, limit: int = 50,
                   before: int | None = None) -> HistoryPage:  # fmt: skip
    """Up to `limit` of `thread`'s lifecycle events, newest first, before seq `before`."""
    if thread.main:
        return HistoryPage((), None)
    where = EventFilter(stream=thread_stream(thread.room, thread.id), before_seq=before)
    page = reader.page(where, limit, newest_first=True)
    return HistoryPage(tuple(entry(upcast(each)) for each in page.events), page.cursor)
