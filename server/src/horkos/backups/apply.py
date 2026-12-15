"""A restore's steps under the state lock, after the preview was confirmed: steps 3 to 9.

    take the lock ("restore") ─► read the current ledger again ─► pre-restore backup, verified
    ─► stage into .restore-<id>/staged and check the staged ledger again ─► checkpoint the
    current ledger ─► journal ─► swap item by item ─► final check ─► journal done ─► clean up

Nothing in the state folder changes before the pre-restore backup passed verify. Any failure
after it rolls back from the journal, so the state is exactly as it was, and RestoreFailed says
what happened; the pre-restore backup stays as a second safety net. When even the rollback
fails, the journal stays, and the next command to take the lock finishes it (recovery.py).
"""

import secrets
from pathlib import Path
from typing import NoReturn

from horkos.backups import disk
from horkos.backups.create import Target, create_backup
from horkos.backups.encrypt import Keys
from horkos.backups.errors import BackupError, RestoreFailed
from horkos.backups.file_restore import FileCounts
from horkos.backups.journal import PREFIX, Item, Journal, roll_back, swap
from horkos.backups.manifest import Manifest
from horkos.backups.prepare import Prepared, Request, locked
from horkos.backups.settings import PRE_RESTORE, backups_folder
from horkos.backups.staging import checkpoint, drop_wal, final_check, stage
from horkos.logs import event
from horkos.state import LEDGER_NAME


def run(prepared: Prepared) -> tuple[Path | None, FileCounts]:
    """Restore, as the module docstring says. Returns the pre-restore backup, or None when the
    state folder had no ledger to keep, and the files' counts."""
    request, manifest = prepared.request, prepared.verified.manifest
    state = request.sources.state
    with locked(state):
        # Read again under the lock: the preview's numbers came before it.
        pre = _pre_restore(request) if request.sources.ledger.is_file() else None
        folder = state / f"{PREFIX}{secrets.token_hex(4)}"
        journal: Journal | None = None
        try:
            names, files = stage(prepared.verified, disk.private_folder(folder / "staged"), state)
            checkpoint(request.sources.ledger)
            items = [Item(name, (state / name).exists()) for name in names]
            journal = Journal(
                folder, folder.name[len(PREFIX) :], str(request.backup), str(pre or ""), items
            )
            journal.write()
            swap(journal, state, lambda item: drop_wal(state, item))
            final_check(state / LEDGER_NAME, manifest)
            journal.status = "done"
            journal.write()
        except BaseException as error:
            _undo(folder, journal, request, error, pre, manifest)
        disk.remove_tree(folder)
    return pre, files


def _undo(
    folder: Path,
    journal: Journal | None,
    request: Request,
    error: BaseException,
    pre: Path | None,
    manifest: Manifest,
) -> NoReturn:
    """Roll back after `error`, log it, and raise: RestoreFailed for an error, else `error`."""
    state = request.sources.state
    try:
        did = roll_back(journal, state) if journal is not None else []
    except OSError as failed:  # The journal stays: the next lock's recovery finishes it.
        raise BackupError(
            f"The restore failed ({error}), and so did its rollback ({failed}).",
            f"run any horkos command that takes the state lock, such as horkos serve: it rolls "
            f"the restore back from its journal in {folder}. The pre-restore backup is "
            f"{pre or 'not needed'}.",
            code="restore.rollback-unfinished",
        ) from error
    disk.remove_tree(folder)
    event(
        "restore.rolled_back",
        f"Rolled back the restore of {request.backup}: "
        f"{', '.join(did) or 'nothing had been moved yet'}.",
        backup=request.backup,
        project=manifest.project.id,
        events=manifest.ledger.events,
        actions=did,
        cause=type(error).__name__,
        pre_restore=pre,
    )
    if not isinstance(error, Exception):
        raise error
    what = getattr(error, "what", None) or f"{error}."
    raise RestoreFailed(f"The restore failed: {what}", str(pre or "")) from error


def _pre_restore(request: Request) -> Path:
    """Step 4: a verified backup of what's there now, encrypted when backups.encrypt_to says."""
    keys = Keys(recipients=request.encrypt_to) if request.encrypt_to else None
    target = Target(backups_folder(request.sources.state), prefix=PRE_RESTORE)
    try:
        return create_backup(request.sources, request.project, target, keys).path
    except BackupError as error:
        raise BackupError(
            f"The pre-restore backup failed, so nothing was restored: {error.what}",
            f"{error.fix} If the current ledger is damaged, which is why you're restoring, move "
            "ledger.db out of the state folder first: then there's nothing to replace.",
            code=error.code,
        ) from error
