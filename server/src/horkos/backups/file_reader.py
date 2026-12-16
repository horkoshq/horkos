"""read_files: the files a backup holds, decided by the ledger snapshot inside it.

A backup holds exactly the files its own ledger records, each once by its SHA-256, so a restore
puts back a ledger and every file it names, together.

It runs after read_ledger, which INCLUDED's order guarantees, and reads the records from that
snapshot (work/ledger.db), never the live ledger, so the files match the ledger the backup holds
while the server keeps writing. Each distinct SHA-256 the records name (FileBook.sizes) is looked
up in the store, at files/sha256/<first 2>/<hash>, and read once to hash it, by check_stored, the
one check of a stored file (horkos.files.check):

- there, with the recorded size and hash: a Member whose path is the stored file itself. No copy:
  a recorded file is never changed or removed while it's recorded (the server's sweep removes
  only files no record names), so nothing changes under it, and copying every file into the work
  folder would double the disk a backup needs. create_backup removes only its work folder.
- not there, or not a plain file: Skipped as missing.
- there with other bytes or another size: Skipped as damaged.

Skipped travels in the same list as the members, so every reader keeps one shape, and create.py
takes the members to the archive and the hashes left out to the manifest's held_files. One lost
file never stops a backup: refusing over it would leave the room with no backup at all.

It never opens FileStore, whose open clears incoming/, and never writes, moves or removes anything
under files/: an upload in progress keeps going.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from horkos.backups.contents import FILES, Member, Sources
from horkos.files.check import check_stored, stored_path
from horkos.files.start import load_files
from horkos.files.store import STORED
from horkos.ledger import LedgerReader
from horkos.ledger.connect import open_reader
from horkos.rooms.replay import load_book
from horkos.state import LEDGER_NAME


@dataclass(frozen=True, slots=True)
class Skipped:
    """A recorded file a backup left out, by its SHA-256 alone, and why."""

    sha256: str
    why: Literal["missing", "damaged"]


def member_name(sha256: str) -> str:
    """The member a stored file is held as: state/files/sha256/9f/9f86..., as the store names it."""
    return f"{FILES}{STORED}/{sha256[:2]}/{sha256}"


def recorded(ledger: Path) -> dict[str, int]:
    """The size of each distinct file the ledger at `ledger` records, by SHA-256, sorted. Read-only;
    raises LedgerError, or ReplayError for a history no Horkos writes. An older schema is read too,
    since a backup's may be one that the server migrates: verify has checked it already."""
    with LedgerReader(ledger, open_reader(ledger)) as reader:
        book = load_files(reader, load_book(reader), "F")  # The id prefix is display only.
    return {sha256: book.sizes.get(sha256) or 0 for sha256 in sorted(book.sizes)}


def read_files(sources: Sources, work: Path) -> list[Member | Skipped]:
    """Each file the snapshot in `work` records, as the module docstring says."""
    found: list[Member | Skipped] = []
    for sha256, size in recorded(work / LEDGER_NAME).items():
        path = stored_path(sources.state, sha256)
        state = check_stored(path, sha256, size)
        if state == "ok":
            found.append(Member(member_name(sha256), path, size, sha256))
        else:
            found.append(Skipped(sha256, state))
    return found
