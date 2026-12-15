"""load_threads(reader, rooms): every thread, rebuilt from the ledger's thread events alone.

It reads only thread.* events, oldest first, a page of 1000 at a time, through the type index:
EventFilter(type="thread.") finds them without reading any message or other event. Each is upcast
to its type's latest version, then evolved against `rooms`, the room book read first (rooms are
never deleted, so every room a thread event names is in it). Messages are never replayed. The
server loads its book this way at start, and horkos threads reads with it, so the CLI shows
exactly what the server holds. An impossible history raises ReplayError with the event's seq.
"""

from horkos.ledger import EventFilter, LedgerReader, upcast
from horkos.rooms import RoomBook
from horkos.threads.events import PREFIX
from horkos.threads.evolve import evolve
from horkos.threads.model import EMPTY, ThreadBook

PAGE = 1000


def load_threads(reader: LedgerReader, rooms: RoomBook, page_size: int = PAGE) -> ThreadBook:
    """The threads the ledger at `reader` records, as of now."""
    book, after = EMPTY, 0
    while True:
        page = reader.page(EventFilter(type=PREFIX, after_seq=after), page_size, newest_first=False)
        for event in page.events:
            book = evolve(book, upcast(event), rooms)
        if page.cursor is None:
            return book
        after = page.cursor
