"""A room's history: its events, newest first, a page at a time, from its own stream.

Each entry is what a person needs to read the record: seq, when (ISO 8601, UTC), what happened,
by whom, how they were signed in, and why; a rename adds the title and the one before. GET
/api/rooms/{room}/history and horkos rooms show both read it. A page's cursor is the seq to pass
as `before` for the next page, or None at the start of the room's history.
"""

from dataclasses import dataclass

from horkos.json_data import JsonData
from horkos.ledger import EventFilter, LedgerReader, iso_time, upcast
from horkos.rooms.events import RENAMED, stream_for
from horkos.rooms.model import Room

MAX_LIMIT = 200


@dataclass(frozen=True, slots=True)
class HistoryPage:
    entries: tuple[dict[str, JsonData], ...]
    cursor: int | None


def entry(
    event_seq: int, time: int, type_: str, by: str, payload: dict[str, JsonData]
) -> dict[str, JsonData]:
    """One entry of a room's history."""
    found: dict[str, JsonData] = {
        "seq": event_seq,
        "at": iso_time(time),
        "type": type_,
        "by": by,
        "via": payload.get("via"),
        "reason": payload.get("reason"),
    }
    if type_ == RENAMED:
        found |= {"title": payload.get("title"), "previous": payload.get("previous")}
    return found


def room_history(
    reader: LedgerReader, room: Room, limit: int = 50, before: int | None = None
) -> HistoryPage:
    """Up to `limit` of `room`'s events, newest first, before seq `before` when given."""
    where = EventFilter(stream=stream_for(room.id), before_seq=before)
    page = reader.page(where, limit, newest_first=True)
    entries = tuple(
        entry(each.seq, each.time, each.type, each.actor, dict(each.payload))
        for each in map(upcast, page.events)
    )
    return HistoryPage(entries, page.cursor)
