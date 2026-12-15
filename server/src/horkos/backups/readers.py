"""The readers: each gathers one INCLUDED entry's files, hashing them on the way, so the archive is
built from those and nothing changes under it.

The ledger's reader is the consistent snapshot (snapshot.py), into the backup's owner-only work
folder. The files' reader (file_reader.py) takes each stored file the snapshot records where it
is, since a recorded file never changes, and returns a Skipped for each it leaves out. The others
copy plain files into the work folder: the project's project.json, horkos.yaml with the role files
it names (only names a backup can hold, and only files, never a link out of the project), and
with --with-logs the log files.
"""

import hashlib
from collections.abc import Callable, Sequence
from pathlib import Path

from horkos.backups.contents import (
    CONFIG,
    FILES,
    LEDGER,
    LOGS_PREFIX,
    PROJECT,
    Member,
    Sources,
    member_problem,
)
from horkos.backups.disk import CHUNK, new_private
from horkos.backups.file_reader import Skipped, read_files
from horkos.backups.snapshot import take
from horkos.logs import FOLDER as LOGS
from horkos.state import LEDGER_NAME
from horkos.state.projects import PROJECT_FILE

type Reader = Callable[[Sources, Path], Sequence[Member | Skipped]]


def copy_in(source: Path, work: Path, name: str) -> Member:
    """Copy `source` into `work` as the member `name`, hashing it on the way. Not synced: the work
    copy is read back at once and removed; the archive made from it is what's synced."""
    target = work / hashlib.sha256(name.encode()).hexdigest()[:32]
    digest, size = hashlib.sha256(), 0
    with source.open("rb") as reading, new_private(target) as writing:
        while chunk := reading.read(CHUNK):
            digest.update(chunk)
            writing.write(chunk)
            size += len(chunk)
    return Member(name, target, size, digest.hexdigest())


def read_ledger(sources: Sources, work: Path) -> list[Member]:
    target = work / LEDGER_NAME  # Where read_files reads the records from.
    size, sha256 = take(sources.ledger, target)
    return [Member(LEDGER, target, size, sha256)]


def read_project(sources: Sources, work: Path) -> list[Member]:
    found = sources.state / PROJECT_FILE
    return [copy_in(found, work, PROJECT)] if found.is_file() else []


def read_config(sources: Sources, work: Path) -> list[Member]:
    if not sources.with_config or sources.config_file is None:
        return []
    folder, members = (
        sources.config_file.parent,
        [copy_in(sources.config_file, work, CONFIG + sources.config_file.name)],
    )
    for role in sorted(set(sources.role_files)):
        name = CONFIG + Path(role).as_posix()
        source = folder / role
        if member_problem(name) is None and source.is_file() and not source.is_symlink():
            members.append(copy_in(source, work, name))
    return members


def read_logs(sources: Sources, work: Path) -> list[Member]:
    folder = sources.state / LOGS
    if not sources.with_logs or not folder.is_dir():
        return []
    found = sorted(each for each in folder.iterdir() if each.is_file() and not each.is_symlink())
    return [copy_in(each, work, LOGS_PREFIX + each.name) for each in found]


READERS: dict[str, Reader] = {
    LEDGER: read_ledger,
    PROJECT: read_project,
    FILES: read_files,
    CONFIG: read_config,
    LOGS_PREFIX: read_logs,
}
"""Each INCLUDED entry's reader, by its name."""
