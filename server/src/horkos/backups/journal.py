"""The restore journal: what makes a restore all or nothing, even when the machine dies halfway.

    <state>/.restore-<id>/
      journal.json   the id, the backup, the pre-restore backup, each item and its state
      staged/        the backup's files, extracted and checked: what will be put in place
      previous/      the files they replace, moved aside: what a rollback puts back

The journal is written and synced before each step of the swap. Each item, ledger.db, project.json
and the files/ folder, goes pending, then moved-aside (what's there moves to previous/), then
placed (the staged one moves into place). Every move is os.replace inside the state folder, so a
file, or the files folder with all it holds, is always whole in one place or the other.
os.replace renames a folder atomically on Linux and macOS (POSIX rename), and on Windows through
MoveFileExW, which moves "a file or directory, including its children" on one drive, and reports
an error "if lpNewFileName names an existing directory": so a folder only ever moves to a name
that's free. The journal ends done once the restored ledger passes its final check.

roll_back undoes a swap by what the files show, not by what the journal last said, so it's right
whatever step a crash hit, and running it twice changes nothing: an item with something in
previous/ gets it back, a placed folder first moving back to staged/ to free its name; an item
that had nothing before loses what was placed for it. Until the journal is done, the old state is
the one kept. After a crash, recovery.py runs it.

Sources, checked 15 Dec 2026: https://docs.python.org/3.12/library/os.html#os.replace and
https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-movefileexw
"""

import json
import os
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from horkos.backups.disk import private_folder, replace, sync_file, sync_folder

PREFIX, JOURNAL = ".restore-", "journal.json"
type ItemState = Literal["pending", "moved-aside", "placed"]
type Status = Literal["swapping", "done", "rolled-back"]
AFTER_WRITE: Callable[["Journal"], None] | None = None
"""Called after each journal write: the crash tests stop a restore there. None otherwise."""


@dataclass
class Item:
    name: str
    had_original: bool
    """Whether the state folder held this file or folder before: if not, a rollback removes the
    new one."""
    state: ItemState = "pending"


@dataclass
class Journal:
    folder: Path
    id: str
    backup: str
    pre_restore: str
    items: list[Item] = field(default_factory=list[Item])
    status: Status = "swapping"

    @property
    def staged(self) -> Path:
        return self.folder / "staged"

    @property
    def previous(self) -> Path:
        return self.folder / "previous"

    def write(self) -> None:
        """Write the journal atomically and durably, then call AFTER_WRITE."""
        data = {key: value for key, value in asdict(self).items() if key != "folder"}
        fd, temporary = tempfile.mkstemp(".tmp", f".{JOURNAL}.", self.folder)
        with os.fdopen(fd, "wb") as file:
            file.write((json.dumps(data, indent=2) + "\n").encode())
            sync_file(file)
        replace(Path(temporary), self.folder / JOURNAL)
        if AFTER_WRITE is not None:
            AFTER_WRITE(self)


def read_journal(folder: Path) -> Journal | None:
    """The journal in `folder`, or None when there's none or it can't be read."""
    try:
        data = json.loads((folder / JOURNAL).read_text(encoding="utf-8"))
        items = [
            Item(each["name"], bool(each["had_original"]), each["state"]) for each in data["items"]
        ]
        return Journal(
            folder,
            str(data["id"]),
            str(data["backup"]),
            str(data["pre_restore"]),
            items,
            data["status"],
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def swap(journal: Journal, state: Path, before_place: Callable[[Item], None]) -> None:
    """Move each item aside and its staged one into place, journalled."""
    private_folder(journal.previous)
    for item in journal.items:
        item.state = "moved-aside"
        journal.write()
        if item.had_original:
            replace(state / item.name, journal.previous / item.name)
        before_place(item)
        item.state = "placed"
        journal.write()
        replace(journal.staged / item.name, state / item.name)


def roll_back(journal: Journal, state: Path) -> list[str]:
    """Put back what the swap moved, as the module docstring says. Returns what it did."""
    did: list[str] = []
    for item in reversed(journal.items):
        kept, target = journal.previous / item.name, state / item.name
        staged = journal.staged / item.name
        if kept.exists():
            if target.is_dir() and not staged.exists():  # A folder replaces no folder.
                replace(target, staged)
            replace(kept, target)
            did.append(f"put back {item.name}")
        elif not item.had_original and target.exists() and not staged.exists():
            replace(target, staged)
            did.append(f"removed the restored {item.name}")
    sync_folder(state)
    journal.status = "rolled-back"
    journal.write()
    return did
