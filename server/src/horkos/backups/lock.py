"""backup.lock: one backup of a project at a time, across processes and threads.

A manual `horkos backup`, a pre-restore backup, the server's scheduler and `horkos backup auto
run` each hold it while they write, so two backups never run at once and the automatic backups'
status file has one writer at a time. It's the OS lock of horkos.state.lock on its own file, so
the OS drops it when the process ends, however it ends. It's reentrant within a thread: an
automatic run holds it for its whole run, and create_backup, which takes it too, finds it held by
its own thread and goes on. A second thread or process waits, up to `wait` seconds.
"""

import os
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from horkos.backups.errors import BackupError
from horkos.output import ExitCode
from horkos.state.lock import open_lock_file, try_lock, unlock

LOCK, WAIT_SECONDS, PAUSE = "backup.lock", 600.0, 0.1
_held = threading.local()


def holding(state: Path) -> bool:
    """Whether this thread holds `state`'s backup.lock."""
    return str(state.resolve()) in getattr(_held, "folders", set[str]())


@contextmanager
def backup_lock(state: Path, wait: float = WAIT_SECONDS) -> Generator[None]:
    """Hold `state`'s backup.lock while the block runs, waiting up to `wait` seconds for another
    backup to finish. Raises BackupError backup.busy, exit 4, when it's still held then."""
    key = str(state.resolve())
    folders: set[str] = getattr(_held, "folders", set())
    if key in folders:
        yield
        return
    fd = open_lock_file(state, create=True, name=LOCK)
    try:
        deadline = time.monotonic() + wait
        while not try_lock(fd):
            if time.monotonic() >= deadline:
                raise BackupError(
                    f"Another backup of this project has held backup.lock for {wait:g} s.",
                    "wait for it to finish, then try again.",
                    code="backup.busy",
                    exit_code=ExitCode.REFUSED,
                )
            time.sleep(PAUSE)
        _held.folders = folders | {key}
        try:
            yield
        finally:
            _held.folders = folders - {key}
    finally:
        unlock(fd)
        os.close(fd)
