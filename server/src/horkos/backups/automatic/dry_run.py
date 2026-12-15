"""What a run would do now, for horkos backup auto run --dry-run, writing nothing; and the
state's size, which the free-space check needs before the first backup: the ledger with its -wal,
and every stored file in files/sha256/, since a backup holds the files its ledger records.

The files are counted with os.scandir, never read: "os.DirEntry.stat() always requires a system
call on Unix but only requires one for symbolic links on Windows", and is_dir() "usually" none.
Source, checked 15 Dec 2026: https://docs.python.org/3.12/library/os.html#os.scandir
"""

import os
from datetime import datetime, timedelta
from pathlib import Path

from horkos.backups.automatic.checks import needed_space
from horkos.backups.automatic.job import Job, Outcome
from horkos.backups.automatic.retention import Ours, expired
from horkos.files.store import FOLDER, STORED


def state_size(job: Job) -> int:
    """The ledger's size with its -wal, 0 when it isn't there yet, and the stored files' bytes."""
    ledger = job.sources.ledger
    sizes = (each.stat().st_size for each in (ledger, ledger.with_name(ledger.name + "-wal"))
             if each.exists())  # fmt: skip
    return sum(sizes) + _stored_bytes(job.sources.state / FOLDER / STORED)


def _stored_bytes(folder: Path) -> int:
    """The bytes of every file in the two-digit folders of `folder`, or 0 when it isn't there."""
    if not folder.is_dir():
        return 0
    total = 0
    with os.scandir(folder) as found:
        for each in (e for e in found if e.is_dir(follow_symlinks=False)):
            with os.scandir(each.path) as inside:
                total += sum(e.stat().st_size for e in inside if e.is_file(follow_symlinks=False))
    return total


def dry_run(job: Job, found: list[Ours], now: datetime, next_due: datetime) -> Outcome:
    """What a run would do now, writing nothing: pruning counts a new backup made now."""
    virtual = Ours(job.place.folder / "new", now + timedelta(seconds=1), 1, 0)
    gone = expired([*found, virtual], job.auto.keep_last, job.auto.keep_days, now)
    needed = needed_space((found[-1].size if found else None), state_size(job))
    reason = "due" if now >= next_due else "not-due"
    return Outcome("dry-run", reason, next_due, pruned=tuple(gone), needed=needed)
