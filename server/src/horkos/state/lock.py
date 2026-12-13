"""StateLock: one holder per state folder, through a lock the operating system keeps.

The lock is on `<state>/server.lock`, made owner-only (0600) if it's missing. The OS releases it
when the process ends, however it ends, even with SIGKILL or TerminateProcess, so a lock can't go
stale: a server.lock left behind is just a file. Only the lock decides whether a folder is held,
never a process id, a time or a file's existence, and server.lock is never deleted: deleting a
lock file while another process opens it would let two of them hold two different files.

On Linux and macOS it's flock(LOCK_EX | LOCK_NB). On Windows it's msvcrt.locking(LK_NBLCK) on
the lock file's first byte, which may lie past its end: server.lock holds nothing, so locking it
keeps no one from reading server.json, a separate file. Sources, checked 12 Dec 2026: Python's
fcntl.flock and msvcrt.locking docs, flock(2), and LockFile on learn.microsoft.com.

Taking the lock first finishes any restore the machine stopped part way: recover() rolls it
back from its journal (horkos.backups.recovery) before the holder reads anything in the folder, so
a power cut mid-restore never leaves a broken room. When it can't, acquire() raises the OSError
that says so, and releases the lock.

The descriptor is never inherited (PEP 446), or agents the server starts would keep the folder
locked after it crashed. The server holds the lock for its life, `horkos ledger migrate` for the
migration and `horkos restore` for the restore; the config writer's live apply (P4.13-1) will
use it too.
"""

import contextlib
import errno
import os
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Self

from horkos.state.holder import Holder, read_holder, remove_holder, write_holder
from horkos.state.paths import state_path
from horkos.state.refusal import StateLocked

if sys.platform == "win32":  # pragma: no cover - Windows only, covered by CI there
    import msvcrt
else:
    import fcntl

LOCK_NAME = "server.lock"
RETRY_SECONDS = 0.5
"""How long acquire() tries a held lock: running_server()'s brief check must never fail a start."""
HELD = frozenset({errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK, errno.EDEADLK})
"""A lock held elsewhere: EWOULDBLOCK, EACCES or EAGAIN (flock), EACCES or EDEADLOCK (Windows)."""


def try_lock(fd: int, shared: bool = False) -> bool:
    """Take the lock without waiting: True when taken, False when someone else has it."""
    try:
        if sys.platform == "win32":  # pragma: no cover - Windows only, covered by CI there
            os.lseek(fd, 0, os.SEEK_SET)  # LK_NBLCK has no shared mode.
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        # flock, not lockf: a lockf (fcntl) lock belongs to the process, and closing ANY of its
        # descriptors for the file drops it, such as running_server() checking from the same
        # process. A flock lock belongs to this open file description and lives until it's closed.
        fcntl.flock(fd, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
        return True
    except OSError as error:
        if error.errno in HELD:
            return False
        raise


def unlock(fd: int) -> None:
    with contextlib.suppress(OSError):
        if sys.platform == "win32":  # pragma: no cover - Windows only, covered by CI there
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            return
        fcntl.flock(fd, fcntl.LOCK_UN)


def open_lock_file(folder: Path, create: bool, name: str = LOCK_NAME) -> int:
    flags = os.O_RDWR | (os.O_CREAT if create else 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(state_path(folder, name), flags, 0o600)
    os.set_inheritable(fd, False)  # Python's default since PEP 446, made explicit.
    return fd


class StateLock:
    """A held lock on a state folder. Take it with StateLock.acquire; release it with release(),
    or use it as a context manager."""

    def __init__(self, folder: Path, fd: int, holder: Holder) -> None:
        self.folder = folder
        self.holder = holder
        self._fd: int | None = fd

    @classmethod
    def acquire(cls, state_folder: Path, purpose: str) -> Self:
        """Lock `state_folder`, which must exist, for `purpose`: "server" or a command's name, such
        as "ledger migrate", then write server.json. Raises StateLocked when another process
        holds it, and OSError when the lock file can't be opened."""
        fd = open_lock_file(state_folder, create=True)
        try:
            deadline = time.monotonic() + RETRY_SECONDS
            while not try_lock(fd):
                if time.monotonic() >= deadline:
                    raise StateLocked(state_folder, read_holder(state_folder))
                time.sleep(0.02)
            holder = Holder.now(purpose)
            write_holder(state_folder, holder)  # Overwrites any server.json a crash left.
            recover(state_folder)
        except BaseException:
            os.close(fd)  # Drops the lock too, if it was taken.
            raise
        return cls(state_folder, fd, holder)

    @property
    def held(self) -> bool:
        return self._fd is not None

    def record(self, **changes: str | tuple[str, ...]) -> None:
        """Record in server.json where the server is `listening` or its Windows `stop_event`."""
        self.holder = replace(self.holder, **changes)  # pyright: ignore[reportArgumentType]
        write_holder(self.folder, self.holder)

    def release(self) -> None:
        """Remove server.json, unlock and close. Safe to call twice. server.json goes first,
        while the lock is still held, so it can never remove the next holder's file."""
        if self._fd is None:
            return
        fd, self._fd = self._fd, None
        try:
            remove_holder(self.folder)
        finally:
            unlock(fd)
            os.close(fd)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.release()


def recover(state_folder: Path) -> list[str]:
    """Roll back any restore in `state_folder` that stopped part way, holding its lock. Returns
    what it did, a line each. Imported here, not above: horkos.backups imports this package, and
    most locks find nothing to recover, so they never import it."""
    if not any(state_folder.glob(".restore-*")):
        return []
    from horkos.backups.recovery import recover_restore

    return recover_restore(state_folder)


def running_server(state_folder: Path) -> Holder | None:
    """Who holds `state_folder`'s lock, or None when no one does. server.json alone is never
    trusted: a crash leaves it behind. The check holds the lock for a moment when it's free, a
    shared lock on Linux and macOS, so two checks never collide. None too when the lock is held
    but server.json can't be read yet, in the moment between taking the lock and writing it."""
    try:
        fd = open_lock_file(state_folder, create=False)
    except (FileNotFoundError, NotADirectoryError):
        return None
    try:
        if try_lock(fd, shared=True):
            unlock(fd)
            return None
        return read_holder(state_folder)
    finally:
        os.close(fd)
