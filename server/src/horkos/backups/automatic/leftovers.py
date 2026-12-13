"""Leftovers: what a killed backup leaves, removed by the next automatic run.

A backup killed part way, or abandoned by a stopping server, leaves a `.<name>.partial` file in
its folder or a `.horkos-work-*` folder in the state folder, never a file with a backup's name.
Every backup of a project, manual, pre-restore or automatic, holds the project's backup.lock while
it writes (backups/lock.py). So while an automatic run holds that lock, nothing else can be making
a backup of this project, and its leftovers are safe to remove. That's the only reason this is
safe: remove_leftovers must only ever be called holding backup.lock, as run_scheduled does.

Only this project's own are removed. In its state folder, the `.horkos-work-*` folders, and in
the state folder's backups/, the partials of its manual, automatic and pre-restore backups: no
other project writes there. In any other folder, only the partial of the backup the status file
says this project was writing (`writing`). A folder can be shared, by two projects named alike
whose backups share a slug, and their lock is their own: a partial matched by its name alone
could be the other's, half written, so it's never touched. Never a link, and nothing else.
"""

import os
import re
import stat
from pathlib import Path

from horkos.backups import disk
from horkos.backups.archive import PRE_RESTORE, STAMP, SUFFIX
from horkos.backups.lock import holding
from horkos.backups.settings import backups_folder
from horkos.logs import event

WORK = re.compile(r"\.horkos-work-[A-Za-z0-9_]+")


def partial_name(prefixes: list[str]) -> re.Pattern[str]:
    names = "|".join(re.escape(each) for each in prefixes)
    return re.compile(rf"\.(?:{names})-{STAMP}{re.escape(SUFFIX)}(?:\.age)?\.partial")


def leftovers(folder: Path, state: Path, slug: str, writing: str = "") -> list[Path]:
    """This project's leftovers, as the module docstring says."""
    mine = backups_folder(state)
    places = [
        (state, WORK, stat.S_ISDIR),
        (mine, partial_name([slug, f"{slug}-auto", PRE_RESTORE]), stat.S_ISREG),
    ]
    if writing and os.path.realpath(folder) != os.path.realpath(mine):
        places.append((folder, re.compile(re.escape(f".{writing}.partial")), stat.S_ISREG))
    found: dict[Path, None] = {}
    for where, shape, kind in places:
        try:
            entries = list(os.scandir(where))
        except OSError:
            continue
        for entry in entries:
            if shape.fullmatch(entry.name) and kind(os.lstat(entry.path).st_mode):
                found.setdefault(Path(entry.path), None)
    return list(found)


def remove_leftovers(
    folder: Path, state: Path, slug: str, project: str | None, writing: str = ""
) -> list[Path]:
    """Remove this project's leftovers, holding backup.lock, and log what was removed."""
    if not holding(state):
        raise RuntimeError("remove_leftovers needs backup.lock held by this thread")
    found = leftovers(folder, state, slug, writing)
    for path in found:
        if path.is_dir():
            disk.remove_tree(path)
        else:
            disk.remove(path)
    if found:
        event(
            "backup.leftovers_removed",
            f"Removed {len(found)} file{'' if len(found) == 1 else 's'} a stopped backup left.",
            paths=[str(each) for each in found],
            folder=folder,
            project=project,
            count=len(found),
        )
    return found
