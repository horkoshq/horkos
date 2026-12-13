"""server_process.py and macos_process.py: horkos stop signals a pid only once it's proven to be
the server holding the state folder's lock. Real processes on Linux and macOS, a made-up /proc for
each Linux refusal, and libproc's structure layouts checked against XNU's header on every system."""

import ctypes
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

from horkos.server import macos_process as mac
from horkos.server.server_process import CantAsk, holds, linux_problem, private_problem, send_stop
from horkos.state import SERVER, StateLock, read_holder
from horkos.state.holder import HOLDER_NAME
from tests.state.processes import Process, holding

POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="Windows signals no pid")
LINUX_ONLY = pytest.mark.skipif(sys.platform != "linux", reason="/proc is Linux's")


def test_the_libproc_layouts_match_xnu() -> None:
    assert ctypes.sizeof(mac.ProcFdInfo) == 8
    assert ctypes.sizeof(mac.ProcFileInfo) == 24
    assert ctypes.sizeof(mac.VinfoStat) == 136
    assert (mac.VinfoStat.vst_dev.offset, mac.VinfoStat.vst_ino.offset) == (0, 8)
    assert mac.VnodeFdInfoWithPath.vi_stat.offset == 24
    assert ctypes.sizeof(mac.VnodeFdInfoWithPath) == 24 + 152 + 1024
    assert ctypes.sizeof(mac.ProcBsdInfo) == 136
    assert (mac.ProcBsdInfo.pbi_uid.offset, mac.ProcBsdInfo.pbi_start_tvsec.offset) == (20, 120)


@pytest.mark.parametrize(
    ("line", "held"),
    [
        ("136: FLOCK  ADVISORY  WRITE 4242 103:01:777 0 EOF", True),
        ("136: FLOCK  ADVISORY  WRITE 4242 00:2e:777 0 EOF", True),  # btrfs: another device.
        ("136: -> FLOCK  ADVISORY  WRITE 4242 103:01:777 0 EOF", False),  # Waiting, not holding.
        ("136: FLOCK  ADVISORY  READ 4242 103:01:777 0 EOF", False),  # running_server's check.
        ("136: POSIX  ADVISORY  WRITE 4242 103:01:777 0 EOF", False),
        ("136: FLOCK  ADVISORY  WRITE 4243 103:01:777 0 EOF", False),
        ("136: FLOCK  ADVISORY  WRITE 4242 103:01:7770 0 EOF", False),
        ("", False),
    ],
)
def test_a_proc_locks_line(line: str, held: bool) -> None:
    assert holds(line.split(), 4242, 777) is held


@pytest.fixture
def proc(tmp_path: Path) -> tuple[Path, os.stat_result]:
    """A made-up /proc where process 4242 has the lock file open as fd 7, and a lock file."""
    lock = tmp_path / "server.lock"
    lock.write_bytes(b"")
    (tmp_path / "proc" / "4242" / "fd").mkdir(parents=True)
    (tmp_path / "proc" / "4242" / "fd" / "3").symlink_to(tmp_path / "gone")
    (tmp_path / "proc" / "4242" / "fd" / "7").symlink_to(lock)
    return tmp_path / "proc", os.stat(lock)


@POSIX_ONLY
def test_linux_proof_and_each_refusal(proc: tuple[Path, os.stat_result]) -> None:
    root, lock = proc
    held = f"1: FLOCK  ADVISORY  WRITE 4242 00:2e:{lock.st_ino} 0 EOF\n"
    (root / "locks").write_text(held, encoding="ascii")
    assert linux_problem(4242, lock, root) is None
    (root / "locks").write_text(held.replace("WRITE", "READ"), encoding="ascii")
    assert linux_problem(4242, lock, root) == "it doesn't hold the lock"
    (root / "4242" / "fd" / "7").unlink()
    assert linux_problem(4242, lock, root) == "it doesn't have server.lock open"
    with pytest.raises(ProcessLookupError):
        linux_problem(4343, lock, root)


@POSIX_ONLY
def test_another_users_process_is_refused(
    proc: tuple[Path, os.stat_result], monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(path: object) -> list[str]:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(os, "listdir", refused)
    assert linux_problem(4242, proc[1], proc[0]) == "it belongs to another user"


@POSIX_ONLY
def test_only_files_nobody_else_can_write_are_trusted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with StateLock.acquire(tmp_path, SERVER):
        assert private_problem(tmp_path) is None
        holder = tmp_path / HOLDER_NAME
        holder.chmod(0o620)
        assert private_problem(tmp_path) == (
            f"{holder} can be written by other users",
            f"run chmod go-w {holder}, then again.",
        )
        holder.chmod(0o600)
        tmp_path.chmod(0o777)
        assert private_problem(tmp_path) is not None
        tmp_path.chmod(0o700)
        holder.rename(tmp_path / "real.json")
        holder.symlink_to(tmp_path / "real.json")
        assert private_problem(tmp_path) == (
            f"{holder} is a link",
            "remove the link, then stop the server with Ctrl+C in its terminal.",
        )
        holder.unlink()
        (tmp_path / "real.json").rename(holder)
        someone_else = os.stat(tmp_path).st_uid + 1
        monkeypatch.setattr(os, "getuid", lambda: someone_else)
        problem = private_problem(tmp_path)
        assert problem == (f"{tmp_path} belongs to another user", "run horkos stop as that user.")
        monkeypatch.undo()
        holder.chmod(0o666)
        with pytest.raises(CantAsk, match=r"Won't signal process 4242: .* can be written by other"):
            send_stop(4242, tmp_path, _started(tmp_path))


def _started(folder: Path) -> datetime:
    """When the holder of `folder`'s lock took it, as its server.json says."""
    found = read_holder(folder)
    assert found is not None
    return found.started


@POSIX_ONLY
def test_the_server_holding_the_lock_gets_sigterm(tmp_path: Path) -> None:
    with holding(tmp_path, SERVER) as server:
        assert server.line() == "held"
        send_stop(server.pid, tmp_path, _started(tmp_path))
        assert server.popen.wait(30) == -signal.SIGTERM


@POSIX_ONLY
def test_a_process_that_isnt_the_holder_is_never_signalled(tmp_path: Path) -> None:
    """The holder's child: started after the lock was taken, and without the lock file open."""
    with holding(tmp_path, SERVER, "--with-child") as server:
        child = int(server.line())
        assert server.line() == "held"
        try:
            with pytest.raises(CantAsk, match=f"Process {child} isn't the server holding"):
                send_stop(child, tmp_path, _started(tmp_path))
            os.kill(child, 0)  # Still running: never signalled.
        finally:
            os.kill(child, signal.SIGTERM)


OPENER = """
import os, sys, time
fd = os.open(os.path.join(sys.argv[1], "server.lock"), os.O_RDWR)
print("open", flush=True)
time.sleep(600)
"""


@POSIX_ONLY
def test_a_process_with_the_lock_file_open_but_not_held_is_refused(tmp_path: Path) -> None:
    """Linux sees it doesn't hold the lock; macOS that it started after the lock was taken."""
    with holding(tmp_path, SERVER) as server:
        assert server.line() == "held"
        if sys.platform == "darwin":  # pragma: no cover - macOS only
            time.sleep(2.1)  # server.json keeps whole seconds, and a second is allowed.
        opener = Process("-c", OPENER, str(tmp_path))
        try:
            assert opener.line() == "open"
            with pytest.raises(CantAsk) as caught:
                send_stop(opener.pid, tmp_path, _started(tmp_path))
            reason = "started after" if sys.platform == "darwin" else "doesn't hold the lock"
            assert reason in caught.value.what
            assert opener.popen.poll() is None
        finally:
            opener.kill()


@POSIX_ONLY
def test_a_process_that_has_ended_is_left_alone(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, SERVER):
        dead = subprocess.Popen([sys.executable, "-c", "pass"])
        dead.wait()
        send_stop(dead.pid, tmp_path, _started(tmp_path))  # Returns quietly.


@LINUX_ONLY
def test_the_real_proc_sees_the_lock_this_process_holds(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, SERVER):
        assert linux_problem(os.getpid(), os.stat(tmp_path / "server.lock")) is None


@LINUX_ONLY
def test_a_signal_the_system_refuses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """This process holds the lock, so it passes every check; the signal is then refused."""

    def refused(pidfd: int, number: int) -> None:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(signal, "pidfd_send_signal", refused)
    with StateLock.acquire(tmp_path, SERVER), pytest.raises(CantAsk, match="another user"):
        send_stop(os.getpid(), tmp_path, _started(tmp_path))
