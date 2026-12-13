"""apply_plan(): write a checked plan's files, every one or none.

Each file is written by replace_file, atomically: role files first, then horkos.yaml, so the
config never names a role file that isn't there yet. A new role file gets the permissions of
horkos.yaml, and can always be written by its owner. When a write fails, every file already
written is put back to its text as read, each new role file is removed with any folder made for
it, and WriteError says so.

Two writers in one process take turns: _LOCK holds each from its stale check to its last write.
Two processes are kept apart by the stale check: a plan whose files changed since they were read
is refused, with nothing written. A write by another process in the moment between that check
and the swap isn't seen; a person's editor, or a second horkos, is far slower than that moment.
"""

import contextlib
import stat
import threading
from dataclasses import dataclass
from pathlib import Path

from horkos.config.document import WriteError, replace_file
from horkos.config.writer.edits import Edit
from horkos.config.writer.file_change import FileChange
from horkos.config.writer.fingerprint import read_fingerprint
from horkos.config.writer.plan import Plan

_LOCK = threading.Lock()
"""Held by one apply_plan at a time in this process."""


@dataclass(frozen=True)
class Applied:
    """What a change did: its edits, and each file written, with its diff. A feature that keeps
    a history of changes records this."""

    edits: tuple[Edit, ...]
    files: tuple[FileChange, ...]
    """The files written, in the order they were written. Empty for an unchanged plan."""


def apply_plan(plan: Plan) -> Applied:
    """Write `plan`'s changed files. Raises WriteError, with nothing written or everything put
    back, for a plan that isn't ok, a file changed since the plan read it, or a failed write."""
    name = plan.files[0].name
    if not plan.ok:
        raise WriteError(
            f"The change to {name} has problems, so nothing was written.",
            "Correct each problem, then make the change again.",
            code="config.change-has-problems",
        )
    if plan.unchanged:
        return Applied(plan.edits, ())
    with _LOCK:
        _refuse_stale(plan.files)
        order = [*plan.files[1:], plan.files[0]]
        written: list[FileChange] = []
        made: list[Path] = []
        for change in (each for each in order if each.changed):
            try:
                _make_folders(change.path.parent, made)
                new_file_mode = _config_mode(plan) if change.old_text is None else None
                replace_file(change.path, change.new_text, new_file_mode=new_file_mode)
            except (WriteError, OSError) as error:
                left = _put_back(written, made)
                raise _failed(change, error, left) from error
            written.append(change)
    return Applied(plan.edits, tuple(written))


def _refuse_stale(files: tuple[FileChange, ...]) -> None:
    for change in files:
        try:
            now = read_fingerprint(change.path)
        except OSError:
            now = None
        if now != change.fingerprint:
            what = f"{change.name} changed since it was read."
            raise WriteError(what, "Review the change again.", code="config.changed-since-read")


def _config_mode(plan: Plan) -> int:
    """The permissions of horkos.yaml, with the owner's write: a new role file's."""
    return stat.S_IMODE(plan.files[0].path.stat().st_mode) | stat.S_IWUSR


def _make_folders(folder: Path, made: list[Path]) -> None:
    """Make `folder` and the folders above it that are missing, adding each to `made`."""
    missing = [each for each in (folder, *folder.parents) if not each.exists()]
    for each in reversed(missing):
        each.mkdir()
        made.append(each)


def _put_back(written: list[FileChange], made: list[Path]) -> list[str]:
    """Put each written file back as it was, newest first, and remove the folders made. Returns
    the names of the files that couldn't be put back."""
    left: list[str] = []
    for change in reversed(written):
        try:
            if change.old_text is None:
                change.path.unlink()
            else:
                replace_file(change.path, change.old_text)
        except (WriteError, OSError):
            left.append(change.name)
    for folder in reversed(made):
        with contextlib.suppress(OSError):  # Not empty: something else is in it now.
            folder.rmdir()
    return left


def _failed(change: FileChange, error: WriteError | OSError, left: list[str]) -> WriteError:
    code = error.code if isinstance(error, WriteError) else WriteError.code
    if isinstance(error, WriteError):
        what, fix = error.message, error.fix
    else:
        what = f"{change.name} couldn't be written: {error.strerror or error}."
        fix = f"Check that you can write to {change.path.parent}, then try again."
    if left:
        return WriteError(
            f"{what} {', '.join(left)} couldn't be put back, and may hold the new text.",
            f"Check {', '.join(left)}. {fix}",
            code=code,
        )
    return WriteError(f"{what} Every file was put back as it was.", fix, code=code)
