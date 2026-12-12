"""replace_file(): write new text over horkos.yaml or a role file in one step.

The text is written to a temporary file in the same folder, given the original's permissions,
then swapped in with os.replace, which is atomic on POSIX and on Windows when both are on one
volume, as a file in the same folder is. Any failure before the swap leaves the original as it
was, and removes the temporary file and the backup. Only the config writer and
horkos config migrate call it: see "Changing config from code" in CONTRIBUTING.md.
"""

import contextlib
import os
import secrets
import stat
from pathlib import Path

PRIVATE = 0o600
"""The temporary file's permissions while the text is written: never wider than the file's own,
which it's given once the text is in."""


class WriteError(Exception):
    """The file couldn't be written. The original is unchanged."""

    def __init__(self, message: str, fix: str) -> None:
        super().__init__(message)
        self.message = message
        self.fix = fix


def backup_path(path: Path, version: int) -> Path:
    """The first free backup name: horkos.yaml.v1.bak, then horkos.yaml.v1-2.bak and on."""
    candidate, number = path.with_name(f"{path.name}.v{version}.bak"), 1
    while candidate.exists():
        number += 1
        candidate = path.with_name(f"{path.name}.v{version}-{number}.bak")
    return candidate


def replace_file(
    path: Path, text: str, *, backup_version: int | None = None, new_file_mode: int | None = None
) -> Path | None:
    """Write `text` over `path`, as UTF-8 with its line endings as they are in `text`.

    With `backup_version`, the version the file has now, the original is copied first to
    `<name>.v<backup_version>.bak`; an existing backup is never overwritten. With
    `new_file_mode`, a file that isn't there yet is made with those permissions, in a folder
    that must exist; a file that is there keeps its own. Returns the backup's path, or None
    without one. Raises WriteError, with the original unchanged, when the file is read-only,
    missing without `new_file_mode`, or anything fails before the swap.
    """
    new = new_file_mode is not None and not path.exists()
    mode = new_file_mode if new and new_file_mode is not None else _mode(path)
    saved: Path | None = None
    temporary: Path | None = None
    try:
        temporary = _temporary(path, text.encode("utf-8"), mode)
        if backup_version is not None and not new:
            saved = _backup(path, backup_version)
        os.replace(temporary, path)
    except OSError as error:
        for leftover in (temporary, saved):
            if leftover is not None:
                with contextlib.suppress(OSError):
                    leftover.unlink()
        reason = error.strerror or str(error)
        raise WriteError(
            f"{path.name} couldn't be written: {reason}. It's unchanged.",
            f"Check that you can write to {path.parent}, then run the command again.",
        ) from error
    return saved


def _mode(path: Path) -> int:
    """The file's permission bits. Raises WriteError when it's read-only."""
    try:
        status = path.stat()
    except OSError as error:
        raise WriteError(
            f"{path.name} can't be read: {error.strerror or error}.",
            "Check that the file exists and that you can read it.",
        ) from error
    if not os.access(path, os.W_OK) or not status.st_mode & stat.S_IWUSR:
        raise WriteError(
            f"{path.name} is read-only, so it wasn't changed.",
            f"Make {path.name} writable, then run the command again.",
        )
    return stat.S_IMODE(status.st_mode)


def _temporary(path: Path, data: bytes, mode: int) -> Path:
    """`data` in a new file beside `path`, flushed to disk, then given `mode`."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    while True:
        temporary = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
        try:
            handle = os.open(temporary, flags, PRIVATE)
        except FileExistsError:  # Another writer's: pick another name.
            continue
        break
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
    except OSError:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise
    return temporary


def _backup(path: Path, version: int) -> Path:
    """A copy of `path`, made with exclusive creation so no file is ever overwritten."""
    data, mode = path.read_bytes(), stat.S_IMODE(path.stat().st_mode)
    while True:
        target = backup_path(path, version)
        try:
            with target.open("xb") as stream:
                stream.write(data)
            os.chmod(target, mode)
        except FileExistsError:  # Taken since backup_path looked: try the next number.
            continue
        except OSError:  # A half-made backup is no backup.
            with contextlib.suppress(OSError):
                target.unlink()
            raise
        return target
