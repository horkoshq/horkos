"""Staging and swapping a restore's files: the steps inside the state lock, between the
pre-restore backup and the journal's done (horkos.backups.restore runs them in order).

stage extracts only the state files, into .restore-<id>/staged/, through the same checks as verify,
then checks the staged ledger again: the copy about to go in place must match what was verified.
The files go to staged/files/, filled from this folder where the backup lacks one
(file_restore.py), and files/ is always an item: an empty one when there's nothing to hold.
project.json keeps this state folder's identity, its config folder and attach time, so the project
still finds its folder after a restore, even of a backup made on another machine. checkpoint folds
the current ledger's WAL into ledger.db first, so ledger.db alone is the whole ledger when it's
moved aside; drop_wal removes the then-empty -wal and -shm only after that move.
"""

import shutil
import sqlite3
from dataclasses import replace
from pathlib import Path

from horkos.backups import disk
from horkos.backups.contents import LEDGER, PROJECT
from horkos.backups.errors import BackupError, VerifyFailed
from horkos.backups.extract import walk
from horkos.backups.file_restore import FileCounts, fill, fillable, target_in
from horkos.backups.journal import Item
from horkos.backups.manifest import Manifest
from horkos.backups.snapshot import integrity, ledger_problems, read_facts
from horkos.backups.verify import Verified
from horkos.files.store import FOLDER
from horkos.ledger import LedgerError, quick_check
from horkos.ledger.connect import file_uri, open_reader
from horkos.state import LEDGER_NAME
from horkos.state.projects import PROJECT_FILE, read_project, write_project


def stage(verified: Verified, staged: Path, state: Path) -> tuple[list[str], FileCounts]:
    """Extract the state files into `staged`, fill the files from this folder, check the ledger
    again, and give project.json this state folder's identity. Returns the names to swap, and
    the files' counts."""
    wanted = fillable(verified, state)
    total = sum(e.size for e in verified.manifest.files) + sum(verified.recorded[w] for w in wanted)
    if shutil.disk_usage(state).free < total:
        raise BackupError(
            f"The disk holding {state} has less room than the backup's {total} bytes.",
            "free some space, then try again.",
            code="restore.no-room",
        )
    names, files = {LEDGER: staged / LEDGER_NAME, PROJECT: staged / PROJECT_FILE}, staged / FOLDER
    walk(verified.plain, staged, lambda name: names.get(name) or target_in(files)(name))
    counts = fill(verified, state, disk.private_folder(files), wanted)
    ledger, manifest = staged / LEDGER_NAME, verified.manifest
    problems = integrity(ledger) or ledger_problems(ledger)
    if problems or read_facts(ledger) != manifest.ledger:
        raise VerifyFailed("ledger-checks", (problems or ["it differs"])[0], str(ledger))
    theirs, ours = read_project(staged), read_project(state)
    disk.remove(staged / PROJECT_FILE)
    if theirs is None or ours is None:
        return [LEDGER_NAME, FOLDER], counts
    write_project(
        replace(theirs, folder=staged, config_folder=ours.config_folder, attached=ours.attached)
    )
    return [LEDGER_NAME, PROJECT_FILE, FOLDER], counts


def checkpoint(ledger: Path) -> None:
    """Fold the current ledger's WAL into it, so moving ledger.db alone moves all of it."""
    if not ledger.is_file():
        return
    connection = sqlite3.connect(file_uri(ledger, "rw"), uri=True, autocommit=True)
    try:
        busy, *_ = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    finally:
        connection.close()
    if busy:  # pragma: no cover - only another writer, which the state lock keeps out
        raise BackupError(
            "The ledger is busy.", "stop what uses it.", code="restore.failed-rolled-back"
        )


def drop_wal(state: Path, item: Item) -> None:
    """Once the checkpointed ledger is moved aside, its empty -wal and -shm go too."""
    if item.name != LEDGER_NAME:
        return
    for suffix in ("-wal", "-shm"):
        side = state / f"{LEDGER_NAME}{suffix}"
        if side.is_file() and suffix == "-wal" and side.stat().st_size:
            raise BackupError(
                "The ledger's WAL still holds changes after the checkpoint.",
                "stop every program using the ledger.",
                code="restore.failed-rolled-back",
            )
        disk.remove(side)


def final_check(ledger: Path, manifest: Manifest) -> None:
    """The restored ledger, opened read-only where it now is: a quick check, and its numbers."""
    connection = open_reader(ledger)
    try:
        quick_check(connection, ledger)
    except LedgerError as error:
        raise VerifyFailed("ledger-checks", error.what, str(ledger)) from error
    finally:
        connection.close()
    if read_facts(ledger) != manifest.ledger:
        raise VerifyFailed("ledger-matches", "the restored ledger differs.", str(ledger))
