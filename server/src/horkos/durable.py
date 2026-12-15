"""Durable, owner-only files: how Horkos writes a file so a crash leaves nothing half-done.

Every file written this way is new (O_EXCL, never over another), owner-only (0600) and synced
before it's trusted; every folder is owner-only (0700). A name is given with os.replace, atomic
on the same file system, and the folder is synced after, so the new name survives a power cut
too. The failure each prevents: a file that reads back as whole but is lost or torn on disk after
a crash, or one another user can read. horkos.backups and horkos.files write through these.

- fsync: os.fsync on Linux and macOS; on Windows it's _commit(), which "Flushes a file directly to
  disk". On macOS, fsync may leave data in the drive's cache, so F_FULLFSYNC is asked for first.
  A folder is synced by opening it read-only and fsyncing it, on Linux and macOS. Windows can't open
  a folder that way (_open fails with EACCES, "the given path is a directory"), and NTFS journals
  its own metadata, so there it's skipped.
- os.replace: "If dst is a non-empty directory, OSError will be raised ... The operation may fail if
  src and dst are on different filesystems", so a name is only ever given inside the state
  folder. On Windows it's MoveFileExW with MOVEFILE_REPLACE_EXISTING, which fails while another
  process has the file open: it's retried for a moment, as horkos.state.holder does.

Path.mkdir with parents=True makes the missing folders above "with the default permissions without
taking mode into account", 0755 under the usual umask, so private_folder makes each one itself.
Source, checked 15 Dec 2026: https://docs.python.org/3.12/library/pathlib.html#pathlib.Path.mkdir

Sources, checked 13 Dec 2026: https://docs.python.org/3.13/library/os.html#os.fsync and #os.replace,
https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/commit and
reference/open-wopen, https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-movefileexw,
and Apple's fsync(2) man page.
"""

import contextlib
import os
import shutil
import sys
import tempfile
import time
from itertools import takewhile
from pathlib import Path
from typing import BinaryIO

CHUNK = 1024 * 1024
"""How much is read or written at a time: memory stays flat however large a ledger is."""
TRIES, PAUSE = 40, 0.05
"""How long os.replace is retried on Windows while another process holds a file: two seconds."""


def new_private(path: Path) -> BinaryIO:
    """A new file at `path`, owner-only, open to write. Raises FileExistsError if it's there, a
    link included: O_EXCL refuses one on Linux and macOS, but Windows' CreateFile follows a link
    to a missing file and creates that, so there a link is refused first."""
    if sys.platform == "win32" and os.path.lexists(path):  # pragma: no cover - Windows only
        raise FileExistsError(f"{path} exists already")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    return os.fdopen(os.open(path, flags, 0o600), "wb")


def sync_file(file: BinaryIO) -> None:
    """Flush `file` and make it durable, as the module docstring says."""
    file.flush()
    if sys.platform == "darwin":  # pragma: no cover - macOS only, covered by CI there
        import fcntl

        with contextlib.suppress(OSError):
            fcntl.fcntl(file.fileno(), getattr(fcntl, "F_FULLFSYNC", 51))
            return
    os.fsync(file.fileno())


def sync_folder(folder: Path) -> None:
    """Make the names in `folder` durable. Nothing to do on Windows."""
    if sys.platform == "win32":  # pragma: no cover - Windows only, covered by CI there
        return
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace(source: Path, target: Path) -> None:
    """Rename `source` to `target`, replacing it, then sync the folders of both."""
    for attempt in range(TRIES):  # pragma: no branch - the last try raises.
        try:
            os.replace(source, target)
            break
        except PermissionError:  # pragma: no cover - Windows only, covered by CI there
            if sys.platform != "win32" or attempt == TRIES - 1:
                raise
            time.sleep(PAUSE)
    sync_folder(target.parent)
    if source.parent != target.parent:
        sync_folder(source.parent)


def private_folder(folder: Path) -> Path:
    """`folder`, made owner-only if it's missing, with any missing folder above it. Each is made
    in turn, from the top down: mkdir(parents=True) would make the ones above "with the default
    permissions without taking mode into account". A folder already there is left as it is."""
    missing = list(takewhile(lambda each: not each.is_dir(), (folder, *folder.parents)))
    for each in reversed(missing):
        each.mkdir(mode=0o700, exist_ok=True)
    return folder


def work_folder(parent: Path, prefix: str = ".horkos-work-") -> Path:
    """A new owner-only folder in `parent` for a backup's or a check's own files."""
    return Path(tempfile.mkdtemp(prefix=prefix, dir=private_folder(parent)))


def remove_tree(folder: Path) -> None:
    """Remove `folder` and everything in it, if it's there. Never raises: a leftover is named by
    EXCLUDED and never backed up."""
    shutil.rmtree(folder, ignore_errors=True)


def remove(path: Path) -> None:
    """Remove the file at `path`, if it's there."""
    with contextlib.suppress(FileNotFoundError):
        path.unlink()
