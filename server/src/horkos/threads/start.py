"""start_threads: the thread service as the server starts it.

start_books (horkos.server.books) calls it last, after start_rooms and start_files: the room book
it checks thread events against is complete, and the file service a post's attachments are read
from is there to pass as `file_book`. It reads only the thread.* events (horkos.threads.replay),
never a message or a file, and logs threads.loaded with the open and completed counts: every
room's main is a rule, not a record, so it isn't counted. An impossible history raises
ReplayError, and the server refuses to start with threads.bad-history and the event's seq.
"""

from collections.abc import Callable

from horkos.files.model import FileBook
from horkos.ledger import Clock, LedgerStore
from horkos.logs import event
from horkos.rooms import RoomService
from horkos.threads.actions import Settings
from horkos.threads.replay import load_threads
from horkos.threads.service import ThreadService


def start_threads(store: LedgerStore, rooms: RoomService, settings: Settings, clock: Clock,
                  file_book: Callable[[], FileBook]) -> ThreadService:  # fmt: skip
    """The service, its book read from the ledger, reading the files of a post's room through
    `file_book`."""
    book = load_threads(store.reader, rooms.book)
    service = ThreadService(store, rooms, settings, clock, book, file_book=file_book)
    counts = service.book.counts()
    total = len(service.book.threads)
    event("threads.loaded", f"Read {total} thread{'' if total == 1 else 's'}: {counts['open']} "
          f"open, {counts['completed']} completed.", threads=total, **counts)  # fmt: skip
    return service
