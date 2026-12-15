"""Restoring: horkos restore's whole path, and --undo's, in the safest order.

    prepare (prepare.py) ─► confirm (the caller's preview) ─► run (apply.py)

restore runs them in that order and logs each end: restore.started once the preview is
confirmed, restore.completed or restore.undone when it's done (restore.rolled_back comes from
apply.py). The decrypted copy of the backup is removed however it ends. undo_restore restores the
newest pre-restore backup through the same path: its own pre-restore backup is made first, so an
undo can be undone too.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from horkos.backups import disk
from horkos.backups.apply import run
from horkos.backups.errors import BackupError
from horkos.backups.file_restore import FileCounts
from horkos.backups.prepare import Prepared, Request, prepare
from horkos.backups.settings import PRE_RESTORE, backups_folder
from horkos.logs import event

type Confirm = Callable[[Prepared], None]
"""Shows the preview and asks; raises to stop, with nothing changed."""


@dataclass(frozen=True, slots=True)
class Restored:
    prepared: Prepared
    pre_restore: Path | None
    files: FileCounts


def restore(request: Request, confirm: Confirm, *, undo: bool = False) -> Restored:
    """Verify, confirm, then restore `request.backup`, all or nothing."""
    started = time.monotonic()
    prepared = prepare(request)
    try:
        confirm(prepared)
        manifest = prepared.verified.manifest
        event(
            "restore.started",
            f"Restoring {request.backup}.",
            backup=request.backup,
            project=manifest.project.id,
            events=manifest.ledger.events,
            current_events=prepared.current.events if prepared.current else 0,
        )
        pre, files = run(prepared)
    finally:
        disk.remove_tree(prepared.work)
    took = round(time.monotonic() - started, 3)
    event(
        "restore.undone" if undo else "restore.completed",
        f"{'Undid the last restore from' if undo else 'Restored'} {request.backup}: "
        f"{manifest.ledger.events} events{_files(files)}; the pre-restore backup is "
        f"{pre or 'not needed'}.",
        backup=request.backup,
        project=manifest.project.id,
        events=manifest.ledger.events,
        files_held=files.held,
        files_filled=files.filled,
        files_missing=files.missing,
        pre_restore=pre,
        duration_s=took,
    )
    return Restored(prepared, pre, files)


def _files(files: FileCounts) -> str:
    if not files.held + files.filled + files.missing:
        return ""
    return (
        f", {files.held} files from the backup, {files.filled} from this folder, "
        f"{files.missing} missing"
    )


def newest_pre_restore(state: Path) -> Path:
    """The newest pre-restore backup in the state folder's backups folder."""
    found = sorted(backups_folder(state).glob(f"{PRE_RESTORE}-*.horkos-backup*"), key=_order)
    if not found:
        raise BackupError(
            f"There's no pre-restore backup in {backups_folder(state)}.",
            "run horkos backup list to see the backups there are.",
            code="restore.nothing-to-undo",
        )
    return found[-1]


def undo_restore(state: Path, make: Callable[[Path], Request], confirm: Confirm) -> Restored:
    """Restore the newest pre-restore backup in `state`: `make` builds the request for its path,
    with the keys it needs."""
    return restore(make(newest_pre_restore(state)), confirm, undo=True)


def _order(path: Path) -> tuple[str, int]:
    """pre-restore-<time>[-N]: by time, then N, so -2 comes after the first of that second."""
    stem = path.name.split(".", 1)[0].removeprefix(f"{PRE_RESTORE}-")
    moment, _, extra = stem.partition("-")
    return moment, int(extra) if extra.isdigit() else 1
