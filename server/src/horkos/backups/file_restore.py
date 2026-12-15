"""A restore's files: staged from the backup, filled from this folder, and counted.

A backup holds the files its ledger records, less any it left out. For each file the backup's
ledger records that the backup doesn't hold (a format 1 backup holds none; a format 2 one leaves
out those missing or damaged when it was made), the file is taken from this state folder's
files/sha256/ when it's there and hashes right. Files are named by their bytes, so a file with the
same hash is the same file: that's what makes an old backup, or one with a lost file, restore
whole while the bytes still exist here. A file in neither stays missing: its record comes back,
and downloading it answers 404 files.content-missing, as the server already does. The restore goes
on, since refusing would keep the room from its own history over one file.

count_files works the counts out read-only, for the preview. fill copies into the staged files/
folder, hashing again as it copies, and never moves or changes a file here: the current files/
stays whole until the journal swaps it (journal.py).
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from horkos.backups.contents import FILES
from horkos.backups.disk import CHUNK, new_private, private_folder, remove, sync_file
from horkos.backups.file_reader import check_stored, stored_path
from horkos.backups.files_match import held_by_hash
from horkos.backups.verify import Verified


@dataclass(frozen=True, slots=True)
class FileCounts:
    """A restore's files: in the backup, taken from this folder, and missing from both."""

    held: int
    filled: int
    missing: int


def fillable(verified: Verified, state: Path) -> list[str]:
    """Each file the backup's ledger records and it doesn't hold, that this folder has, right."""
    held = held_by_hash(verified.manifest)
    return [
        sha256
        for sha256, size in verified.recorded.items()
        if sha256 not in held and check_stored(stored_path(state, sha256), sha256, size) == "ok"
    ]


def count_files(verified: Verified, state: Path) -> FileCounts:
    """The counts a restore of `verified` into `state` would end with. Read-only."""
    held, filled = len(held_by_hash(verified.manifest)), len(fillable(verified, state))
    return FileCounts(held, filled, len(verified.recorded) - held - filled)


def target_in(files: Path) -> Callable[[str], Path | None]:
    """Where each file member is staged: `files`/sha256/9f/9f86..., as the store names it."""
    return lambda name: files / name.removeprefix(FILES) if name.startswith(FILES) else None


def fill(verified: Verified, state: Path, files: Path, wanted: list[str]) -> FileCounts:
    """Copy each of `wanted` from this folder into the staged `files`; the counts after."""
    filled = sum(_copy(stored_path(state, sha256), stored_path(files.parent, sha256), sha256)
                 for sha256 in wanted)  # fmt: skip
    held = len(held_by_hash(verified.manifest))
    return FileCounts(held, filled, len(verified.recorded) - held - filled)


def _copy(source: Path, target: Path, sha256: str) -> bool:
    """Copy `source` to the new owner-only `target`, keeping it only if it hashes to `sha256`."""
    digest = hashlib.sha256()
    try:
        reading = source.open("rb")
    except OSError:  # Gone since it was counted: it stays missing.
        return False
    with reading, new_private(private_folder(target.parent) / target.name) as writing:
        while chunk := reading.read(CHUNK):
            digest.update(chunk)
            writing.write(chunk)
        sync_file(writing)
    if digest.hexdigest() != sha256:
        remove(target)
        return False
    return True
