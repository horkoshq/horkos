"""start_rooms: the room service as the server starts it.

open_context (horkos.server.context) calls it once the ledger is open, so create_app stays free
of I/O. It reads only the room events (horkos.rooms.replay), opens the first room when it's due,
the one write at start, and logs rooms.loaded, then rooms.over_limit when more rooms are active
than rooms.max_active allows: lowering the limit never pauses a room. An impossible history raises
ReplayError, and the server refuses to start with rooms.bad-history and the event's seq.
"""

from datetime import tzinfo

from horkos.config import RoomsSection
from horkos.ledger import Clock, LedgerStore
from horkos.logs import event
from horkos.rooms.model import Status
from horkos.rooms.replay import load_book
from horkos.rooms.service import RoomService


def start_rooms(
    store: LedgerStore, settings: RoomsSection, clock: Clock, zone: tzinfo | None = None
) -> RoomService:
    """The service: the book read from the ledger, and the first room opened if it's due."""
    service = RoomService(store, settings, clock, zone, load_book(store.reader))
    service.open_first()
    counts = service.book.counts()
    total = len(service.book.rooms)
    event("rooms.loaded", f"Read {total} room{'' if total == 1 else 's'}: {counts['active']} "
          f"active, {counts['paused']} paused, {counts['ended']} ended.", rooms=total,
          **counts)  # fmt: skip
    active = sorted(room.id for room in service.book.with_status(Status.ACTIVE))
    if len(active) > settings.max_active:
        event("rooms.over_limit", f"{len(active)} rooms are active, and rooms.max_active allows "
              f"{settings.max_active}: {', '.join(active)}. Nothing was paused: pause or end "
              "rooms until the limit is met, or raise rooms.max_active.",
              active=active, max_active=settings.max_active)  # fmt: skip
    return service
