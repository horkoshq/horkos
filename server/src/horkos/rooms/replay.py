"""load_book(reader): every room, rebuilt from the ledger's room events alone.

It reads only room events, oldest first, a page of 1000 at a time, through the type index:
EventFilter(type="room.") finds them without reading any other event. Each is upcast to its
type's latest version, then evolved. The server loads its book this way at start, and horkos
rooms reads with it, so the CLI shows exactly what the server holds. An impossible history
raises ReplayError (horkos.rooms.events) with the event's seq.
"""

from horkos.ledger import EventFilter, LedgerReader, upcast
from horkos.rooms.events import PREFIX
from horkos.rooms.evolve import evolve
from horkos.rooms.model import EMPTY, RoomBook

PAGE = 1000


def load_book(reader: LedgerReader, page_size: int = PAGE) -> RoomBook:
    """The rooms the ledger at `reader` records, as of now."""
    book, after = EMPTY, 0
    while True:
        page = reader.page(EventFilter(type=PREFIX, after_seq=after), page_size, newest_first=False)
        for event in page.events:
            book = evolve(book, upcast(event))
        if page.cursor is None:
            return book
        after = page.cursor
