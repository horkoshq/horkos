"""The rooms' events (P1.3-1), registered by events.py in the rooms area: here so the registry
stays a module of its own size. Each row is the name, the level and the description, as
events.register takes them.

The ledger keeps the words; the log keeps the facts. Titles and reasons are what people typed,
so no record holds one: records name a room by its id, and a reason only as has_reason. No
record holds an Idempotency-Key either.
"""

from typing import Literal

type RoomLevel = Literal["info", "warning", "error"]

CHANGE = ": the room's id, by, via, and has_reason. Never its title or reason."

# fmt: off
ROOM_EVENTS: tuple[tuple[str, RoomLevel, str], ...] = (
    ("rooms.loaded", "info", "The server read its rooms from the ledger at start: how many, "
     "and how many are active, paused and ended."),
    ("rooms.first_created", "info", "The server opened the first room itself, as "
     "rooms.start_with_one asks: once per ledger, ever. The room's id."),
    ("rooms.over_limit", "warning", "At start, more rooms are active than rooms.max_active "
     "allows, as after lowering it: the active rooms and the limit. Nothing is paused."),
    ("rooms.created", "info", "A room was opened" + CHANGE),
    ("rooms.renamed", "info", "A room was renamed" + CHANGE),
    ("rooms.paused", "info", "A room was paused" + CHANGE),
    ("rooms.resumed", "info", "A room was resumed" + CHANGE),
    ("rooms.ended", "info", "A room was ended" + CHANGE),
    ("rooms.listener_failed", "error", "Code told of a room change raised: the error and the "
     "room. The change stands, and the next listener is still told."),
)
# fmt: on
