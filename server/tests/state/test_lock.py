"""lock.py: the lock file, server.json beside it, releasing, and running_server, in one process.

A second open of the lock file conflicts with the first even in the same process (flock locks
belong to the open file description, Windows locks to the handle), so these tests need no second
process. test_two_processes.py proves the same rules across processes.
"""

import errno
import os
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

from horkos.state import SERVER, Holder, StateLock, StateLocked, read_holder, running_server
from horkos.state import holder as holder_module
from horkos.state import lock as lock_module
from horkos.state.holder import HOLDER_NAME, write_holder
from horkos.state.lock import LOCK_NAME

POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes and flock")


@pytest.fixture(autouse=True)
def quick_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give up on a held lock after a twentieth of a second instead of half of one."""
    monkeypatch.setattr(lock_module, "RETRY_SECONDS", 0.05)


def descriptor(lock: StateLock) -> int:
    fd = lock._fd  # pyright: ignore[reportPrivateUsage]
    assert fd is not None
    return fd


def test_acquire_writes_server_json_and_release_removes_it(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, SERVER) as lock:
        assert lock.held
        assert read_holder(tmp_path) == lock.holder
        assert (lock.holder.purpose, lock.holder.pid) == (SERVER, os.getpid())
    assert not lock.held
    assert sorted(each.name for each in tmp_path.iterdir()) == [LOCK_NAME]


@POSIX_ONLY
def test_the_lock_file_is_made_owner_only(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, SERVER):
        assert oct((tmp_path / LOCK_NAME).stat().st_mode & 0o777) == "0o600"


def test_the_descriptor_is_never_inherited(tmp_path: Path) -> None:
    """PEP 446's default, made explicit: agent processes the server starts never get the lock."""
    with StateLock.acquire(tmp_path, SERVER) as lock:
        assert os.get_inheritable(descriptor(lock)) is False


def test_a_second_acquire_is_refused_with_the_first_holder(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, SERVER) as first:
        with pytest.raises(StateLocked) as caught:
            StateLock.acquire(tmp_path, "ledger migrate")
        assert caught.value.holder == first.holder
        assert caught.value.folder == tmp_path
        assert read_holder(tmp_path) == first.holder  # The refused one wrote nothing.
    with StateLock.acquire(tmp_path, "ledger migrate") as second:
        assert second.holder.purpose == "ledger migrate"


def test_a_refusal_without_a_readable_holder_says_so(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, SERVER):
        (tmp_path / HOLDER_NAME).write_text("{", encoding="utf-8")
        with pytest.raises(StateLocked) as caught:
            StateLock.acquire(tmp_path, SERVER)
    assert caught.value.holder is None


def test_acquire_waits_a_moment_for_a_lock_that_is_let_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """running_server() holds the lock for a moment to check it: a start then must not fail."""
    monkeypatch.setattr(lock_module, "RETRY_SECONDS", 10)
    first = StateLock.acquire(tmp_path, SERVER)
    timer = threading.Timer(0.1, first.release)
    timer.start()
    try:
        with StateLock.acquire(tmp_path, SERVER) as second:
            assert second.held
    finally:
        timer.join()


def test_release_is_safe_twice(tmp_path: Path) -> None:
    lock = StateLock.acquire(tmp_path, SERVER)
    lock.release()
    lock.release()
    assert not lock.held
    StateLock.acquire(tmp_path, SERVER).release()


def test_server_json_goes_before_the_lock_so_no_next_holder_loses_its_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = StateLock.acquire(tmp_path, SERVER)
    held_while_removing: list[bool] = []
    real = holder_module.remove_holder

    def remove_and_check(folder: Path) -> None:
        held_while_removing.append(running_server(folder) is not None)
        real(folder)

    monkeypatch.setattr(lock_module, "remove_holder", remove_and_check)
    lock.release()
    assert held_while_removing == [True]


def test_the_lock_file_is_never_deleted(tmp_path: Path) -> None:
    for _ in range(2):
        StateLock.acquire(tmp_path, SERVER).release()
    assert (tmp_path / LOCK_NAME).is_file()


def test_a_leftover_server_json_is_overwritten(tmp_path: Path) -> None:
    (tmp_path / HOLDER_NAME).write_text('{"purpose": "server", "pid": 1}', encoding="utf-8")
    with StateLock.acquire(tmp_path, SERVER) as lock:
        assert read_holder(tmp_path) == lock.holder


def test_record_updates_server_json(tmp_path: Path) -> None:
    """Where the server listens, then, on Windows, its stop event: each kept in server.json."""
    with StateLock.acquire(tmp_path, SERVER) as lock:
        lock.record(listening=("http://127.0.0.1:50123",))
        lock.record(stop_event="Local\\horkos-stop-48213")
        holder = read_holder(tmp_path)
        assert holder is not None
        assert holder.listening == ("http://127.0.0.1:50123",)
        assert holder.stop_event == "Local\\horkos-stop-48213"
        assert holder == lock.holder


def test_a_failed_write_of_server_json_lets_the_lock_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(folder: Path, holder: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(lock_module, "write_holder", full)
    with pytest.raises(OSError, match="No space"):
        StateLock.acquire(tmp_path, SERVER)
    monkeypatch.undo()
    StateLock.acquire(tmp_path, SERVER).release()


def test_a_missing_folder_is_an_os_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        StateLock.acquire(tmp_path / "missing", SERVER)


@POSIX_ONLY
def test_an_error_other_than_held_is_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ENOLCK, say on an NFS mount with no lock daemon, is never taken for a held lock."""

    def no_locks(fd: int, operation: int) -> None:
        raise OSError(errno.ENOLCK, "No locks available")

    monkeypatch.setattr("fcntl.flock", no_locks)
    with pytest.raises(OSError, match="No locks available"):
        StateLock.acquire(tmp_path, SERVER)


def test_running_server_reads_the_lock_never_the_file_alone(tmp_path: Path) -> None:
    assert running_server(tmp_path) is None  # No lock file yet.
    assert running_server(tmp_path / "missing") is None
    with StateLock.acquire(tmp_path, SERVER) as lock:
        assert running_server(tmp_path) == lock.holder
        # Its check never takes the lock from the holder, nor stops it from being taken again.
        assert running_server(tmp_path) == lock.holder
    leftover = Holder("server", 1, datetime.now(UTC), "0.1.0", "acme-laptop")
    write_holder(tmp_path, leftover)
    assert read_holder(tmp_path) == leftover
    assert running_server(tmp_path) is None  # A whole server.json, with no lock behind it.
    StateLock.acquire(tmp_path, SERVER).release()  # The check left the lock free.
