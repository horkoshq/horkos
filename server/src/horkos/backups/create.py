"""Making a backup: snapshot, stream, hash, temporary file, verify, and only then the final name.

    1. copy each INCLUDED item into an owner-only work folder in the state folder: the ledger
       through the online backup, so the server keeps writing meanwhile;
    2. write the archive to `.<name>.partial`, owner-only, in the destination folder: the manifest
       first, each member hashed again as it streams in, manifest.sha256 last;
    3. encrypt it, when asked; sync the file and its folder;
    4. verify the file with the same verify `horkos backup verify` runs;
    5. give it its final name with os.replace.

No partial backup ever has a final name: on any failure the temporary file and the work folder
are removed, and the error says nothing was changed. It takes no state lock, so it runs beside a
running server; backup.lock in the state folder serializes backups, so a manual one and an
automatic one (P1.1-8) never collide. --output - writes the verified archive to stdout.
"""

import os
import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from horkos import __version__
from horkos.backups import disk
from horkos.backups.archive import name_for, send, write_archive
from horkos.backups.contents import CONFIG, INCLUDED, LEDGER, LOGS_PREFIX, Member, Sources
from horkos.backups.encrypt import Keys, encrypt
from horkos.backups.errors import BackupError
from horkos.backups.manifest import FORMAT, FileEntry, Manifest, ProjectFacts
from horkos.backups.readers import READERS
from horkos.backups.snapshot import read_facts
from horkos.backups.verify import Verified, verify_backup
from horkos.ledger import LedgerError
from horkos.logs import event
from horkos.state.lock import open_lock_file, try_lock, unlock

LOCK, WAIT_SECONDS = "backup.lock", 600.0


@dataclass(frozen=True, slots=True)
class Target:
    """Where a backup goes: a folder, with a name or one made, or stdout; and how it's named."""

    folder: Path
    name: str = ""
    prefix: str = ""
    """What the made name starts with: the project's slug, or pre-restore."""
    stdout: BinaryIO | None = None


def create_backup(
    sources: Sources, project: ProjectFacts, target: Target, keys: Keys | None = None
) -> Verified:
    """Make, verify and name one backup, as the module docstring says."""
    started = time.monotonic()
    with _serialized(sources.state):
        work = disk.work_folder(sources.state)
        partial: Path | None = None
        try:
            members = [member for each in INCLUDED for member in READERS[each.name](sources, work)]
            manifest = _manifest(project, members)
            name = target.name or name_for(
                target.folder, target.prefix, manifest.created, keys is not None
            )
            folder = disk.private_folder(target.folder) if target.stdout is None else target.folder
            partial = folder / f".{name}.partial"
            plain = partial if keys is None and target.stdout is None else work / "plain"
            with disk.new_private(plain) as file:
                write_archive(file, manifest, members)
                disk.sync_file(file)
            checking = keys
            if keys is not None:
                checking = encrypt(plain, partial if target.stdout is None else work / "age", keys)
            done = partial if target.stdout is None else (work / "age" if keys else plain)
            verified = verify_backup(done, checking, disk.work_folder(work))
            if target.stdout is not None:
                send(done, target.stdout)
            elif (folder / name).exists():
                raise FileExistsError(f"{folder / name} exists already")
            else:
                disk.replace(partial, folder / name)
                verified = replace(verified, path=folder / name)
        except (OSError, LedgerError) as error:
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
    _created(verified, target.stdout is not None, time.monotonic() - started)
    return verified


def _created(verified: Verified, to_stdout: bool, took: float) -> None:
    facts, where = verified.manifest.ledger, "stdout" if to_stdout else str(verified.path)
    event(
        "backup.created",
        f"Backed up {facts.events} events to {where}, verified.",
        path=where,
        project=verified.manifest.project.id,
        events=facts.events,
        last_seq=facts.last_seq,
        encrypted=verified.encrypted,
        duration_s=round(took, 3),
    )


@contextmanager
def _serialized(state: Path) -> Generator[None]:
    """Hold backup.lock while the block runs, waiting for another backup to finish."""
    fd = open_lock_file(state, create=True, name=LOCK)
    try:
        deadline = time.monotonic() + WAIT_SECONDS
        while not try_lock(fd):
            if time.monotonic() >= deadline:  # pragma: no cover - a backup ten minutes long
                raise BackupError(
                    "Another backup of this project has run for ten minutes.",
                    "wait for it to finish, then try again.",
                    code="backup.busy",
                )
            time.sleep(0.1)
        yield
    finally:
        unlock(fd)
        os.close(fd)


def _manifest(project: ProjectFacts, members: list[Member]) -> Manifest:
    facts = read_facts(next(each.path for each in members if each.name == LEDGER))
    files = tuple(FileEntry(each.name, each.size, each.sha256) for each in members)
    names = [each.name for each in members]
    return Manifest(
        FORMAT,
        __version__,
        datetime.now(UTC).replace(microsecond=0),
        project,
        facts,
        any(n.startswith(CONFIG) for n in names),
        any(n.startswith(LOGS_PREFIX) for n in names),
        files,
    )
