"""start_files: the file service as the server starts it, and load_files, the rebuild it uses.

open_context (horkos.server.books) calls it after start_rooms, so the room book it checks file
events against is complete, and while it holds the state folder's lock. It:
1. opens the store (FileStore.open), which clears incoming/ and checks long paths;
2. rebuilds the book from the file.* events alone (load_files), each upcast and evolved; an
   impossible history raises ReplayError, and the server refuses to start with files.bad-history
   and the event's seq;
3. sweeps: every stored file no record names is removed (FileStore.remove), and logged once as
   files.swept with the count and the bytes, when there were any;
4. counts every file a record names that the store doesn't have, and logs it once as
   files.missing, a warning, and starts anyway: refusing to start over one lost file would take
   the whole room down. P1.3-6c answers 404 for it, and P1.3-6e's horkos files check reports it;
5. logs files.loaded: "Read 12 files in 3 rooms, 48.2 MiB.", each distinct file counted once.

Why the sweep runs only here: an upload's bytes are kept before its record is written, and a
refused upload is never recorded. While the server runs, a stored file with no record may be an
upload about to be recorded, so removing it then could break that upload. At start the state
lock is held and nothing is uploading, so a file no record names is safe to remove. Nothing else
removes a stored file.
"""

from pathlib import Path

from horkos.config import FilesSection
from horkos.files.decide import Settings
from horkos.files.errors import MIB
from horkos.files.events import PREFIX
from horkos.files.evolve import evolve
from horkos.files.model import FileBook
from horkos.files.service import FileService
from horkos.files.store import FileStore
from horkos.ledger import EventFilter, LedgerReader, LedgerStore, upcast
from horkos.logs import event
from horkos.rooms import RoomBook, RoomService

PAGE = 1000


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def load_files(reader: LedgerReader, rooms: RoomBook, prefix: str, page: int = PAGE) -> FileBook:
    """The records the ledger at `reader` holds, shown with `prefix`: file.* events only,
    oldest first, a page at a time, through the type index."""
    book, after = FileBook(prefix), 0
    while True:
        found = reader.page(EventFilter(type=PREFIX, after_seq=after), page, newest_first=False)
        for each in found.events:
            book = evolve(book, upcast(each), rooms)
        if found.cursor is None:
            return book
        after = found.cursor


def _sweep(store: FileStore, book: FileBook) -> set[str]:
    """Remove every stored file no record names; the hashes the store has."""
    stored = set(store.hashes())
    unnamed = sorted(each for each in stored if not book.named(each))
    if unnamed:
        size = sum(store.remove(each) for each in unnamed)
        event("files.swept", f"Removed {_plural(len(unnamed), 'stored file')} no record names, "
              f"{size} bytes.", count=len(unnamed), bytes=size)  # fmt: skip
    return stored - set(unnamed)


def start_files(ledger: LedgerStore, rooms: RoomService, files: FilesSection,
                state_folder: Path) -> FileService:  # fmt: skip
    """The service, with its store opened in `state_folder` and its book read from the ledger.
    The state folder's lock must be held."""
    store = FileStore.open(state_folder, files)
    settings = Settings.of(files)
    book = load_files(ledger.reader, rooms.book, settings.id_prefix)
    stored = _sweep(store, book)
    if missing := len(set(book.sizes) - stored):
        event("files.missing", f"{_plural(missing, 'file')} the ledger records "
              f"{'is' if missing == 1 else 'are'} missing from files/sha256/.",
              count=missing)  # fmt: skip
    total, held = len(book.records), sum(book.sizes.values())
    event("files.loaded", f"Read {_plural(total, 'file')} in {_plural(len(book.rooms), 'room')}, "
          f"{held / MIB:.1f} MiB.", files=total, rooms=len(book.rooms), bytes=held)  # fmt: skip
    return FileService(ledger, rooms, store, settings, book)
