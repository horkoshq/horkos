"""The store checked against the ledger, read-only: which recorded files are missing or damaged,
and what the store holds that no record names. One copy, used by horkos files check and backups.

check_stored checks one stored file. Without quick, it reads the file once to hash it; with
quick, it checks presence and size only and reads no bytes, so a file of the right size whose
bytes changed passes. check_store checks every distinct file the book records, each once by its
SHA-256, however many records name it:

- Missing: no plain file at files/sha256/<first 2>/<hash>, or one that can't be read. Its
  downloads answer 404, and backups leave it out.
- Damaged: the bytes no longer hash to the name, or the size differs from the record's.
- Unrecorded: a well-formed stored file no record names, the bytes of a refused or unfinished
  upload. The server removes them at its next start (horkos.files.start). A note.
- In progress: entries in incoming/. With the server running they're uploads being written;
  stopped, they're leftovers its next start clears. A note.

It never opens FileStore, whose open clears incoming/, never logs, and never writes, moves or
removes anything, so it's safe while the server uploads. lstat, not stat, so a link is never
followed: S_ISREG is true only for a regular file. Sources, checked 15 Dec 2026:
https://docs.python.org/3.12/library/os.html#os.lstat,
https://docs.python.org/3.12/library/stat.html#stat.S_ISREG and
https://docs.python.org/3.12/library/hashlib.html#hashlib.file_digest
"""

import hashlib
import stat
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from horkos.files.model import FileBook, FileRecord
from horkos.files.store import FOLDER, HASH, INCOMING, STORED

type Found = Literal["ok", "missing", "damaged"]


def stored_path(state: Path, sha256: str) -> Path:
    """Where the state folder's store keeps the file `sha256`: never opened through FileStore."""
    return state / FOLDER / STORED / sha256[:2] / sha256


def check_stored(path: Path, sha256: str, size: int, quick: bool = False) -> Found:
    """Whether the file at `path` holds exactly the `size` bytes named `sha256`: read once to
    hash it, or with `quick` its presence and size alone."""
    try:
        found = path.lstat()
        if not stat.S_ISREG(found.st_mode):
            return "missing"
        if found.st_size != size:
            return "damaged"
        if quick:
            return "ok"
        with path.open("rb") as file:
            same = hashlib.file_digest(file, "sha256").hexdigest() == sha256
    except OSError:  # Unreadable is as good as gone: reported, never fatal.
        return "missing"
    return "ok" if same else "damaged"


@dataclass(frozen=True, slots=True)
class Problem:
    """A recorded file that isn't whole, by its SHA-256, with every record that names it: their
    ids, rooms and names, each once, oldest first. A name is for the screen only, never a log."""

    sha256: str
    files: tuple[str, ...]
    rooms: tuple[str, ...]
    names: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StoreCheck:
    """What check_store found. `recorded` and `bytes` count each distinct file once."""

    quick: bool
    recorded: int
    bytes: int
    missing: list[Problem] = field(default_factory=list[Problem])
    damaged: list[Problem] = field(default_factory=list[Problem])
    unrecorded: int = 0
    unrecorded_bytes: int = 0
    in_progress: int = 0

    @property
    def problems(self) -> int:
        return len(self.missing) + len(self.damaged)


def _naming(book: FileBook) -> dict[str, list[FileRecord]]:
    """Each SHA-256 with the records that name it."""
    found: dict[str, list[FileRecord]] = {}
    for record in book.records.values():
        found.setdefault(record.sha256, []).append(record)
    return found


def _problem(sha256: str, records: list[FileRecord]) -> Problem:
    ordered = sorted(records, key=lambda record: record.seq)
    return Problem(sha256, tuple(each.id for each in ordered),
                   tuple(dict.fromkeys(each.room for each in ordered)),
                   tuple(dict.fromkeys(each.name for each in ordered)))  # fmt: skip


def _entries(folder: Path) -> list[Path]:
    """What `folder` holds, sorted; nothing when there's no folder yet, as glob finds."""
    return sorted(folder.glob("*"))


def _unrecorded(state: Path, book: FileBook) -> tuple[int, int]:
    """How many well-formed stored files no record names, and their bytes."""
    count = size = 0
    for folder in _entries(state / FOLDER / STORED):
        for each in _entries(folder):
            if HASH.fullmatch(each.name) and each.name[:2] == folder.name \
                    and not book.named(each.name):  # fmt: skip
                with suppress(OSError):  # Swept as it was listed: no longer there to count.
                    found = each.lstat()
                    regular = stat.S_ISREG(found.st_mode)  # Only a regular file is counted.
                    count, size = count + regular, size + found.st_size * regular
    return count, size


def check_store(state: Path, book: FileBook, quick: bool = False) -> StoreCheck:
    """Every distinct file `book` records, checked in the store of the state folder `state`."""
    naming = _naming(book)
    hashes = sorted(naming)
    sizes = {sha256: book.sizes.get(sha256) or 0 for sha256 in hashes}
    unrecorded, unrecorded_bytes = _unrecorded(state, book)
    check = StoreCheck(quick, len(hashes), sum(sizes.values()), unrecorded=unrecorded,
                       unrecorded_bytes=unrecorded_bytes,
                       in_progress=len(_entries(state / FOLDER / INCOMING)))  # fmt: skip
    for sha256 in hashes:
        found = check_stored(stored_path(state, sha256), sha256, sizes[sha256], quick)
        if found != "ok":
            getattr(check, found).append(_problem(sha256, naming[sha256]))
    return check
