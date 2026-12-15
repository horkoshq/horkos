"""How a room is shown: as JSON, in the list's order, and with its tone in the terminal.

A room as JSON, as the API sends it and horkos rooms --json prints it:

    {"id": "R-4", "number": 4, "title": "Checkout redesign", "status": "paused",
     "created": {"at": "2026-12-14T14:02:11.204000Z", "by": "dana", "via": "token",
                 "reason": null},
     "changed": {"at": "2026-12-14T17:40:03.918000Z", "by": "dana", "via": "session:3fa2b1c9",
                 "reason": "Waiting on the payment provider's sandbox keys"},
     "revision": 418}

STATUS_TONES maps each status to a tone of the output kit. design/tokens/states.json has no room
group, and design/ is exported from the design system and never edited by hand, so the statuses
are shown with tones, here and nowhere else. A room group in the design system would replace
this mapping in one change.
"""

from horkos.json_data import JsonData
from horkos.ledger import iso_time
from horkos.output import ToneName
from horkos.rooms.model import STATUS_ORDER, Room, RoomBook, Stamp, Status

STATUS_TONES: dict[Status, ToneName] = {
    Status.ACTIVE: ToneName.GO,
    Status.PAUSED: ToneName.NEUTRAL,
    Status.ENDED: ToneName.QUIET,
}
"""The tone each status is shown in: active is go, paused is neutral, ended is quiet."""


def stamp_json(stamp: Stamp) -> dict[str, JsonData]:
    return {"at": iso_time(stamp.at), "by": stamp.by, "via": stamp.via, "reason": stamp.reason}


def room_json(room: Room) -> dict[str, JsonData]:
    return {
        "id": room.id,
        "number": room.number,
        "title": room.title,
        "status": str(room.status),
        "created": stamp_json(room.created),
        "changed": stamp_json(room.changed),
        "revision": room.revision,
    }


def ordered(book: RoomBook, statuses: tuple[Status, ...] = STATUS_ORDER) -> list[Room]:
    """The rooms with `statuses`: active, then paused, then ended; within each, the latest
    change of status first, then the highest number."""
    rank = {status: index for index, status in enumerate(STATUS_ORDER)}
    chosen = [room for room in book.rooms.values() if room.status in statuses]
    return sorted(chosen, key=lambda room: (rank[room.status], -room.changed.at, -room.number))


def etag(room: Room) -> str:
    """The room's strong entity tag: its revision, quoted."""
    return f'"{room.revision}"'
