"""replace_file(): write new text over horkos.yaml in one step, after a backup.

The text is written to a temporary file in the same folder, given the original's permissions,
then swapped in with os.replace, which is atomic on POSIX and on Windows when both are on one
volume, as a file in the same folder is. Any failure before the swap leaves the original as it
was, and removes the temporary file and the backup.
"""

import contextlib
import os
import stat
import tempfile
from pathlib import Path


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


def replace_file(path: Path, text: str, backup: bool = True, *, version: int) -> Path | None:
    """Write `text` over `path`, as UTF-8 with its line endings as they are in `text`.

    With `backup`, the original is copied first to `<name>.v<version>.bak`, `version` being the
    version the file has now; an existing backup is never overwritten. Returns the backup's
    path, or None without one. Raises WriteError, with the original unchanged, when the file
    is read-only or anything fails before the swap.
    """
    mode = _mode(path)
    saved: Path | None = None
    temporary: Path | None = None
    try:
        temporary = _temporary(path, text.encode("utf-8"), mode)
        if backup:
            saved = _backup(path, version)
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
    """`data` in a new file beside `path`, flushed to disk, with `mode`."""
    handle, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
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
