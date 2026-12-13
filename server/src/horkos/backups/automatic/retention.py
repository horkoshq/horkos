"""Retention: deleting only what's safe to delete, and only this project's own automatic backups.

A file is considered only when it's all of these: named exactly as this project's automatic
backups (`<slug>-auto-<UTC>[-n].horkos-backup[.age]`, archive.automatic_name), a regular file and
not a link, and directly in the folder. A plain one's manifest must also name this project's id.
An encrypted one's manifest can't be read without its key, so its name must be in `owned`: the
status file's record of the encrypted backups this project made. Two projects named alike share
a slug, so the name alone could be another project's: one not on the record is never deleted.

Nothing else is ever touched: manual backups, pre-restore backups, other projects' backups, the
.partial file of a backup in progress, or any other file.

A backup is kept if any rule keeps it: it's among the newest keep_last, or it's younger than
keep_days. Everything else is deleted, oldest first. The newest is never deleted, whatever the
rules say. prune runs only after a new backup was made and verified (run.py), never after a
failed or skipped run, so a run of failures never eats into the good copies, and never to make
room. Each deletion is logged as backup.auto_pruned, with the name, its age and the rule.

The scheduler looks every minute, so a plain backup's project id is remembered by the file's
identity (path, inode, size and modification time): a backup isn't changed once it has its name,
and a file that is, or is replaced, is read again.
"""

import os
import re
import stat
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from horkos.backups.archive import automatic_name
from horkos.backups.listing import peek
from horkos.logs import event

STAMP = re.compile(r"-([0-9]{8}T[0-9]{6}Z)(?:-([0-9]+))?\.horkos-backup")
type Identity = tuple[str, int, int, int]
SEEN_MAX = 10_000
"""The most project ids remembered: a long-running server never grows the memory without end."""
_seen: dict[Identity, str | None] = {}


@dataclass(frozen=True, slots=True)
class Ours:
    """One of this project's automatic backups: its path, and the time and number in its name."""

    path: Path
    created: datetime
    number: int
    size: int


@dataclass(frozen=True, slots=True)
class Expired:
    """A backup the rules don't keep, its age in days, and the rule that lets it go."""

    path: Path
    age_days: float
    rule: str


def ours(
    folder: Path, slug: str, project_id: str | None, owned: frozenset[str] = frozenset()
) -> list[Ours]:
    """This project's automatic backups in `folder`, oldest first, as the module docstring says."""
    shape = automatic_name(slug)
    found: list[Ours] = []
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return []
    for entry in entries:
        stamp = STAMP.search(entry.name)
        if shape.fullmatch(entry.name) is None or stamp is None:
            continue
        info = os.lstat(entry.path)
        if not stat.S_ISREG(info.st_mode):
            continue
        path = Path(entry.path)
        if entry.name.endswith(".age"):
            if entry.name not in owned:
                continue
        elif _project_of(path, info) != project_id:
            continue
        created = datetime.strptime(stamp[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        found.append(Ours(path, created, int(stamp[2] or 1), info.st_size))
    return sorted(found, key=lambda each: (each.created, each.number))


def _project_of(path: Path, info: os.stat_result) -> str | None:
    """The project id in a plain backup's manifest, or None when it has none Horkos can read."""
    identity = (str(path), info.st_ino, info.st_size, info.st_mtime_ns)
    if identity not in _seen:
        if len(_seen) >= SEEN_MAX:
            _seen.clear()
        manifest = peek(path)
        _seen[identity] = manifest.project.id if manifest else None
    return _seen[identity]


def expired(
    found: list[Ours], keep_last: int, keep_days: int | None, now: datetime
) -> list[Expired]:
    """What the rules don't keep, oldest first. `found` is oldest first, as ours() gives it."""
    newest_first = list(reversed(found))
    gone: list[Expired] = []
    for index, each in enumerate(newest_first):
        age = now - each.created
        young = keep_days is not None and age < timedelta(days=keep_days)
        if index == 0 or index < keep_last or young:
            continue
        rule = f"not among the newest {keep_last}"
        if keep_days is not None:
            rule += f", and older than {keep_days} days"
        gone.append(Expired(each.path, round(age / timedelta(days=1), 2), rule))
    return list(reversed(gone))


def prune(
    folder: Path,
    slug: str,
    project_id: str | None,
    keep_last: int,
    keep_days: int | None,
    now: datetime,
    dry_run: bool = False,
    owned: frozenset[str] = frozenset(),
) -> list[Expired]:
    """Delete this project's expired automatic backups in `folder`, oldest first, and log each;
    with `dry_run`, only say which. Only after a new backup was made and verified."""
    gone = expired(ours(folder, slug, project_id, owned), keep_last, keep_days, now)
    if dry_run:
        return gone
    deleted: list[Expired] = []
    for each in gone:
        try:
            each.path.unlink()
        except OSError:
            continue  # Kept, which is always safe: the next success tries it again.
        deleted.append(each)
        event("backup.auto_pruned", f"Deleted the automatic backup {each.path.name}, "
              f"{each.age_days:g} days old: {each.rule}.", path=each.path, folder=folder,
              project=project_id, age_days=each.age_days, rule=each.rule)  # fmt: skip
    return deleted
