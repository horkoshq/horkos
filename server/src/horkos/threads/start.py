"""start_threads: the thread service as the server starts it.

open_context (horkos.server.context) calls it after start_rooms, so the room book it checks
thread events against is complete. It reads only the thread.* events (horkos.threads.replay),
never a message, and logs threads.loaded with the open and completed counts: every room's main is
a rule, not a record, so it isn't counted. An impossible history raises ReplayError, and the
server refuses to start with threads.bad-history and the event's seq.
"""

from horkos.ledger import Clock, LedgerStore
from horkos.logs import event
from horkos.rooms import RoomService
from horkos.threads.actions import Settings
from horkos.threads.replay import load_threads
from horkos.threads.service import ThreadService


def start_threads(store: LedgerStore, rooms: RoomService, settings: Settings,
                  clock: Clock) -> ThreadService:  # fmt: skip
    """The service, its book read from the ledger."""
    service = ThreadService(store, rooms, settings, clock, load_threads(store.reader, rooms.book))
    counts = service.book.counts()
    total = len(service.book.threads)
    event("threads.loaded", f"Read {total} thread{'' if total == 1 else 's'}: {counts['open']} "
          f"open, {counts['completed']} completed.", threads=total, **counts)  # fmt: skip
    return service
