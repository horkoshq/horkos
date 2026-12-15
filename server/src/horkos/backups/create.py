"""Making a backup: snapshot, stream, hash, temporary file, verify, and only then the final name.

    1. copy each INCLUDED item into an owner-only work folder in the state folder: the ledger
       through the online backup, so the server keeps writing meanwhile;
    2. write the archive to `.<name>.partial`, owner-only, in the destination folder: the manifest
       first, each member hashed again as it streams in, manifest.sha256 last;
    3. encrypt it, when asked; sync the file and its folder;
    4. verify the file with the same verify `horkos backup verify` runs;
    5. give it its final name with os.replace.

No partial backup ever has a final name: on any failure the temporary file and the work folder
are removed, and the error says nothing was changed. Only the work folder: a file member's path is
the stored file itself (file_reader.py), so never remove a member's path here. It takes no state
lock, so it runs beside a running server; backup.lock in the state folder serializes backups
(lock.py), so a manual one and an automatic one never collide. --output - writes the verified
archive to stdout.

`cancelled`, when given, is asked between the stages: after the snapshot, after the archive,
after encryption, and before the rename. When it says yes, the backup stops there, cleans up as
on any failure, and raises BackupCancelled: how a stopping server ends an automatic backup.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from horkos.backups import disk
from horkos.backups.archive import name_for, send, write_archive
from horkos.backups.contents import INCLUDED, Member, Sources
from horkos.backups.encrypt import Keys, encrypt
from horkos.backups.errors import BackupCancelled, BackupError
from horkos.backups.lock import backup_lock
from horkos.backups.made import log_created, manifest_for
from horkos.backups.manifest import ProjectFacts
from horkos.backups.readers import READERS
from horkos.backups.verify import Verified, verify_backup
from horkos.files import ReplayError
from horkos.ledger import LedgerError

type Cancelled = Callable[[], bool]


@dataclass(frozen=True, slots=True)
class Target:
    """Where a backup goes: a folder, with a name or one made, or stdout; and how it's named."""

    folder: Path
    name: str = ""
    prefix: str = ""
    """What the made name starts with: the project's slug, or pre-restore."""
    stdout: BinaryIO | None = None


def utc_now() -> datetime:
    """The time a backup is made, and named by: replaced by the tests' fake clocks."""
    return datetime.now(UTC).replace(microsecond=0)


def create_backup(
    sources: Sources,
    project: ProjectFacts,
    target: Target,
    keys: Keys | None = None,
    cancelled: Cancelled | None = None,
) -> Verified:
    """Make, verify and name one backup, as the module docstring says."""
    started = time.monotonic()

    def stage(after: str) -> None:
        if cancelled is not None and cancelled():
            raise BackupCancelled(after)

    with backup_lock(sources.state):
        work = disk.work_folder(sources.state)
        partial: Path | None = None
        try:
            found = [item for each in INCLUDED for item in READERS[each.name](sources, work)]
            stage("the snapshot")
            manifest = manifest_for(project, found, utc_now())
            name = target.name or name_for(
                target.folder, target.prefix, manifest.created, keys is not None
            )
            folder = disk.private_folder(target.folder) if target.stdout is None else target.folder
            partial = folder / f".{name}.partial"
            plain = partial if keys is None and target.stdout is None else work / "plain"
            with disk.new_private(plain) as file:
                write_archive(file, manifest, [m for m in found if isinstance(m, Member)])
                disk.sync_file(file)
            stage("the archive")
            checking = keys
            if keys is not None:
                checking = encrypt(plain, partial if target.stdout is None else work / "age", keys)
                stage("encryption")
            done = partial if target.stdout is None else (work / "age" if keys else plain)
            verified = verify_backup(done, checking, disk.work_folder(work))
            stage("verification, before the rename")
            if target.stdout is not None:
                send(done, target.stdout)
            elif (folder / name).exists():
                raise FileExistsError(f"{folder / name} exists already")
            else:
                disk.replace(partial, folder / name)
                verified = replace(verified, path=folder / name)
        except (OSError, LedgerError, ReplayError) as error:
            raise BackupError(
                f"The backup failed: {str(getattr(error, 'what', None) or error).rstrip('.')}.",
                "check that the disk has room and you can write to the folder. "
                "Nothing was changed.",
                code="backup.failed",
            ) from error
        finally:
            if partial is not None:
                disk.remove(partial)
            disk.remove_tree(work)
    log_created(verified, target.stdout is not None, time.monotonic() - started)
    return verified
