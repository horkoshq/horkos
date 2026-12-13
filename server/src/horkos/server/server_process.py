"""Before `horkos stop` sends SIGTERM on Linux and macOS: proof that the process is the room server
holding this state folder's lock. server.json gives the pid, but a pid alone could name any of your
processes: one a stale or planted server.json names, or a pid reused since. So send_stop() signals
only when every check passes, and otherwise refuses, with a fix that never needs it.

1. Nobody else can have written the pid (private_problem): the state folder, server.lock and
   server.json are yours, not writable by group or others, and the two files aren't links. Horkos
   makes them so; a folder made by hand with a looser umask gets a chmod fix.
2. The process holds the lock:
   - Linux: one of its open files, /proc/<pid>/fd, "a symbolic link to the actual file", is this
     server.lock, compared by device and inode; and /proc/locks lists a FLOCK WRITE lock of "the
     process that owns the lock", that pid, on that inode. The inode alone is compared there: on
     btrfs, /proc/locks shows another device number than stat(). Lines marked "->" are processes
     waiting for a lock, not holding one, and never match. Sources, checked 13 Dec 2026:
     https://man7.org/linux/man-pages/man5/proc_locks.5.html and
     https://man7.org/linux/man-pages/man5/proc_pid_fd.5.html
   - macOS: one of its open files is this server.lock, and it started no later than server.json
     says it took the lock, so a pid reused since is refused (horkos.server.macos_process).
   - Any other system: no check exists, so it refuses.
3. Linux signals through a pidfd taken before the checks: "a PID file descriptor is a stable
   reference to a specific process; if that process terminates, pidfd_send_signal() fails with the
   error ESRCH", so a pid reused between check and signal is never reached. Linux 5.3 and later;
   before that, os.kill(). Sources, checked 13 Dec 2026:
   https://man7.org/linux/man-pages/man2/pidfd_open.2.html and
   https://man7.org/linux/man-pages/man2/pidfd_send_signal.2.html

Windows needs none of this: horkos stop sets the event named for the pid, which only the server
creates, and setting an event can't stop any other process.
"""

import errno
import os
import signal
import stat
import sys
from datetime import datetime
from pathlib import Path

from horkos.state.holder import HOLDER_NAME
from horkos.state.lock import LOCK_NAME
from horkos.state.paths import state_path

PROC = Path("/proc")
CTRL_C = "stop the server with Ctrl+C in its terminal."


class CantAsk(Exception):  # noqa: N818 (named for what happened)
    """The server can't be asked to stop from here: `what`, and the `fix`."""

    code = "server.cant-ask"

    def __init__(self, what: str, fix: str) -> None:
        super().__init__(what)
        self.what, self.fix = what, fix


def private_problem(folder: Path) -> tuple[str, str] | None:
    """Why someone else could have written the pid in `folder`'s server.json, and the fix, or
    None. The folder may be a link, made by you; the files in it never are."""
    if sys.platform == "win32":  # pragma: no cover - Windows only: no pid is signalled there
        return None
    for path, follow in ((folder, True), (state_path(folder, LOCK_NAME), False),
                         (state_path(folder, HOLDER_NAME), False)):  # fmt: skip
        found = os.stat(path) if follow else os.lstat(path)
        if stat.S_ISLNK(found.st_mode):
            return f"{path} is a link", f"remove the link, then {CTRL_C}"
        if found.st_uid != os.getuid():
            return f"{path} belongs to another user", "run horkos stop as that user."
        if found.st_mode & 0o022:
            return f"{path} can be written by other users", f"run chmod go-w {path}, then again."
    return None


def linux_problem(pid: int, lock: os.stat_result, proc: Path = PROC) -> str | None:
    """Why `pid` isn't the process holding the lock file `lock` is, or None. Raises
    ProcessLookupError when it has ended."""
    try:
        names = os.listdir(proc / str(pid) / "fd")
    except FileNotFoundError:
        raise ProcessLookupError(pid) from None
    except PermissionError:
        return "it belongs to another user"
    if not any(_is_lock(proc / str(pid) / "fd" / name, lock) for name in names):
        return f"it doesn't have {LOCK_NAME} open"
    lines = (proc / "locks").read_text(encoding="ascii", errors="replace").splitlines()
    if not any(holds(line.split(), pid, lock.st_ino) for line in lines):
        return "it doesn't hold the lock"
    return None


def _is_lock(path: Path, lock: os.stat_result) -> bool:
    try:
        found = os.stat(path)
    except OSError:  # Closed meanwhile, or a pipe or socket with nothing to stat.
        return False
    return (found.st_dev, found.st_ino) == (lock.st_dev, lock.st_ino)


def holds(fields: list[str], pid: int, inode: int) -> bool:
    """Whether a /proc/locks line, split, is a held flock(LOCK_EX) of `pid` on `inode`."""
    return (len(fields) >= 6 and fields[1] == "FLOCK" and fields[3] == "WRITE"
            and fields[4] == str(pid) and fields[5].rsplit(":", 1)[-1] == str(inode))  # fmt: skip


def send_stop(pid: int, folder: Path, started: datetime) -> None:
    """SIGTERM to `pid`, once it's proven to be the server holding `folder`'s lock since
    `started`. Raises CantAsk; returns quietly when it has just ended."""
    if (private := private_problem(folder)) is not None:
        what, fix = private
        raise CantAsk(f"Won't signal process {pid}: {what}, so its server.json can't be trusted.",
                      fix)  # fmt: skip
    lock = os.stat(state_path(folder, LOCK_NAME))
    try:
        if sys.platform == "linux":
            _send_linux(pid, lock)
        elif sys.platform == "darwin":  # pragma: no cover - macOS only, covered by CI there
            from horkos.server.macos_process import macos_problem

            _refuse(pid, macos_problem(pid, lock, started))
            os.kill(pid, signal.SIGTERM)
        else:  # pragma: no cover - no supported system gets here
            _refuse(pid, f"this system, {sys.platform}, has no way to check")
    except ProcessLookupError:
        return  # It has just ended.
    except PermissionError:
        raise CantAsk(f"The server, process {pid}, belongs to another user.",
                      "run horkos stop as that user.") from None  # fmt: skip


def _send_linux(pid: int, lock: os.stat_result) -> None:
    if sys.platform != "linux":  # pragma: no cover - for the type checker
        return
    try:
        pidfd = os.pidfd_open(pid)
    except OSError as error:
        if error.errno != errno.ENOSYS:  # pragma: no cover - ESRCH is ProcessLookupError
            raise
        _refuse(pid, linux_problem(pid, lock))  # pragma: no cover - Linux before 5.3
        os.kill(pid, signal.SIGTERM)  # pragma: no cover
        return  # pragma: no cover
    try:
        _refuse(pid, linux_problem(pid, lock))
        signal.pidfd_send_signal(pidfd, signal.SIGTERM)
    finally:
        os.close(pidfd)


def _refuse(pid: int, problem: str | None) -> None:
    if problem is not None:
        raise CantAsk(f"Process {pid} isn't the server holding this state folder: {problem}.",
                      f"server.json may be out of date: {CTRL_C}")  # fmt: skip
