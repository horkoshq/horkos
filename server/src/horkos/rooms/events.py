"""The room events in the ledger, their streams and payloads, and ReplayError.

Every room event is in the stream room:<id>, such as room:R-4. Its actor is who did it (`by`),
its version is 1, and its payload always has `via`. Nothing is registered in the ledger's
UPCASTERS: every type is at version 1. The payloads, as recorded:

    room.created   {"id": "R-4", "number": 4, "title": "Checkout redesign",
                    "status": "active", "via": "token"}
    room.renamed   {"title": "Checkout redesign v2", "previous": "Checkout redesign",
                    "via": "session:3fa2b1c9"}
    room.paused    {"reason": "Waiting on the payment provider's sandbox keys", "via": "token"}
    room.resumed   {"reason": null, "via": "token"}
    room.ended     {"reason": "Shipped in 2.4", "via": "token"}

room.created carries a key when a retry must find it: rooms.first-room for the room the server
opens itself, once per ledger, and rooms.create:<Idempotency-Key> when a request sent one. The
other types carry none.
"""

from horkos.json_data import JsonData
from horkos.rooms.model import Status

CREATED, RENAMED = "room.created", "room.renamed"
PAUSED, RESUMED, ENDED = "room.paused", "room.resumed", "room.ended"
PREFIX = "room."
"""The prefix every room event's type starts with, for EventFilter."""
STATUS_AFTER = {PAUSED: Status.PAUSED, RESUMED: Status.ACTIVE, ENDED: Status.ENDED}
"""The status each change of status leaves a room in."""
TYPES = frozenset({CREATED, RENAMED, *STATUS_AFTER})
SEQUENCE = "room"
"""The ledger's sequence that gives out room numbers."""
STREAM = "room:"
FIRST_ROOM_KEY = "rooms.first-room"
CREATE_KEY = "rooms.create:"
VERSION = 1


def stream_for(room_id: str) -> str:
    """The stream of a room's events: room:R-4."""
    return STREAM + room_id


def create_key(idempotency_key: str) -> str:
    """The ledger key of a creation sent with an Idempotency-Key."""
    return CREATE_KEY + idempotency_key


def created(room_id: str, number: int, title: str, status: Status, via: str) -> dict[str, JsonData]:
    return {"id": room_id, "number": number, "title": title, "status": str(status), "via": via}


def renamed(title: str, previous: str, via: str) -> dict[str, JsonData]:
    return {"title": title, "previous": previous, "via": via}


def changed(reason: str | None, via: str) -> dict[str, JsonData]:
    """The payload of room.paused, room.resumed and room.ended."""
    return {"reason": reason, "via": via}


class ReplayError(Exception):
    """A room history Horkos refuses to guess at: the event's `seq` and what was wrong with it.
    The server won't start on one (rooms.bad-history)."""

    code = "rooms.bad-history"

    def __init__(self, seq: int, problem: str) -> None:
        self.seq, self.problem = seq, problem
        self.what = f"The ledger's room history is impossible at event {seq}: {problem}."
        self.fix = (
            "run horkos ledger check, and report the event's seq with the bug report form: "
            "Horkos never guesses a room's state."
        )
        super().__init__(self.what)
