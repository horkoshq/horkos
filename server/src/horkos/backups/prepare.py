"""A restore's first step: refuse when it's unsafe, after the full verification, touching nothing.

prepare refuses while a server or command holds the state folder (state.locked), verifies the
backup in full in an owner-only work folder, refuses a newer format or schema
(restore.newer-version), and another project's backup without --other-project
(restore.other-project). A restore a crash left behind is rolled back first, through the state
lock, so the preview describes the state as it really is.
"""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from horkos.backups import disk
from horkos.backups.contents import Sources
from horkos.backups.encrypt import Keys
from horkos.backups.errors import BackupError, VerifyFailed
from horkos.backups.journal import PREFIX
from horkos.backups.manifest import LedgerFacts, ProjectFacts
from horkos.backups.snapshot import read_facts
from horkos.backups.verify import Verified, verify_backup
from horkos.output import ExitCode
from horkos.state import StateLock, StateLocked, running_server

NOTHING = "Nothing was changed."


@dataclass(frozen=True, slots=True)
class Request:
    """What to restore, into which state folder, for which project, and how."""

    backup: Path
    keys: Keys | None
    sources: Sources
    """The current state, for the pre-restore backup."""
    project: ProjectFacts
    encrypt_to: tuple[str, ...] = ()
    other_project: bool = False


@dataclass(frozen=True, slots=True)
class Prepared:
    """A backup that passed every check, ready to restore once the preview is confirmed."""

    request: Request
    verified: Verified
    work: Path
    """The owner-only work folder holding the decrypted archive: removed once the restore ends."""
    current: LedgerFacts | None
    """The current ledger's numbers, or None when the folder has no ledger."""


def held(what: str) -> BackupError:
    return BackupError(
        what,
        f"stop it first with horkos stop, then restore. {NOTHING}",
        code="state.locked",
        exit_code=ExitCode.REFUSED,
    )


@contextmanager
def locked(state: Path) -> Generator[None]:
    """Hold the state lock as "restore"; taking it rolls back any restore a crash left."""
    try:
        lock = StateLock.acquire(state, "restore")
    except StateLocked as error:
        raise held(error.what) from error
    with lock:
        yield


def prepare(request: Request) -> Prepared:
    """Refuse when unsafe, as the module docstring says. Touches nothing in the state folder."""
    state = request.sources.state
    if running_server(state) is not None:
        raise held("A Horkos server or command is using this state folder.")
    if any(state.glob(f"{PREFIX}*")):
        with locked(state):
            pass  # Taking the lock recovered it.
    work = disk.work_folder(state)
    try:
        verified = verify_backup(request.backup, request.keys, work)
        _refuse_another_project(verified, request)
    except VerifyFailed as error:
        disk.remove_tree(work)
        if error.check not in ("format", "schema-version"):
            raise
        raise BackupError(
            error.what,
            f"update Horkos, then restore it. {NOTHING}",
            code="restore.newer-version",
            exit_code=ExitCode.REFUSED,
        ) from error
    except BaseException:
        disk.remove_tree(work)
        raise
    ledger = request.sources.ledger
    return Prepared(request, verified, work, read_facts(ledger) if ledger.is_file() else None)


def _refuse_another_project(verified: Verified, request: Request) -> None:
    theirs, ours = verified.manifest.project.id, request.project.id
    if theirs != ours and not request.other_project:
        raise BackupError(
            f"The backup is of another project, {theirs}; this one is {ours}.",
            "pass --other-project to restore it here, as when moving a project to a new "
            f"machine. {NOTHING}",
            code="restore.other-project",
            exit_code=ExitCode.REFUSED,
        )
