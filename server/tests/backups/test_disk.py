"""Durable, owner-only files: every file new and 0600, every folder 0700, each synced, a name given
by os.replace with its folder synced after, and removals that never fail on what's gone."""

import os
import stat
import sys
from pathlib import Path

import pytest

from horkos.backups import disk

posix_modes = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes; ACLs on Windows")


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


WINDOWS = sys.platform == "win32"
"""Windows can't open a folder to sync it, and NTFS journals its names: folders aren't synced."""


def synced(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record what os.fsync is called on, by name: a file's bytes or a folder's names."""
    calls: list[str] = []
    real = os.fsync

    def fsync(fd: int) -> None:
        calls.append("folder" if stat.S_ISDIR(os.fstat(fd).st_mode) else "file")
        real(fd)

    monkeypatch.setattr(os, "fsync", fsync)
    return calls


def link(target: Path, at: Path) -> None:
    """Make a symlink, or skip the test where this system or user can't make one."""
    try:
        at.symlink_to(target)
    except OSError as error:  # Windows without Developer Mode or admin rights.
        pytest.skip(f"can't make a symlink here: {error}")


@posix_modes
def test_a_new_private_file_is_owner_only(tmp_path: Path) -> None:
    with disk.new_private(tmp_path / "a") as file:
        file.write(b"bytes")
    assert (tmp_path / "a").read_bytes() == b"bytes"
    assert mode(tmp_path / "a") == 0o600


def test_a_new_private_file_never_replaces_one_or_follows_a_link(tmp_path: Path) -> None:
    (tmp_path / "there").write_bytes(b"kept")
    with pytest.raises(FileExistsError):
        disk.new_private(tmp_path / "there")
    assert (tmp_path / "there").read_bytes() == b"kept"
    link(tmp_path / "elsewhere", tmp_path / "link")
    with pytest.raises(FileExistsError):
        disk.new_private(tmp_path / "link")
    assert not (tmp_path / "elsewhere").exists()


def test_sync_file_flushes_then_syncs_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")  # macOS takes F_FULLFSYNC instead: below.
    calls = synced(monkeypatch)
    with disk.new_private(tmp_path / "a") as file:
        file.write(b"x" * 10)
        disk.sync_file(file)
        assert (tmp_path / "a").read_bytes() == b"x" * 10  # Flushed: another reader sees it.
    assert calls == ["file"]


@pytest.mark.skipif(sys.platform == "win32", reason="fcntl is POSIX only")
def test_on_macos_sync_file_asks_for_a_full_sync_and_falls_back_to_fsync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """macOS's fsync doesn't reach the disk's platter: F_FULLFSYNC does, when the disk allows."""
    import fcntl

    monkeypatch.setattr(sys, "platform", "darwin")
    calls, asked = synced(monkeypatch), list[int]()

    def full(fd: int, command: int) -> int:
        asked.append(command)
        return 0

    def refused(fd: int, command: int) -> int:
        raise OSError("not supported by this disk")

    with disk.new_private(tmp_path / "a") as file:
        monkeypatch.setattr(fcntl, "fcntl", full)
        disk.sync_file(file)
        assert (asked, calls) == ([getattr(fcntl, "F_FULLFSYNC", 51)], [])
        monkeypatch.setattr(fcntl, "fcntl", refused)
        disk.sync_file(file)
        assert calls == ["file"]  # Refused: fsync instead.


def test_sync_folder_syncs_the_folder_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = synced(monkeypatch)
    disk.sync_folder(tmp_path)
    assert calls == ([] if WINDOWS else ["folder"])


def test_replace_renames_over_the_target_and_syncs_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "new").write_bytes(b"new")
    (tmp_path / "old").write_bytes(b"old")
    calls = synced(monkeypatch)
    disk.replace(tmp_path / "new", tmp_path / "old")
    assert (tmp_path / "old").read_bytes() == b"new"
    assert not (tmp_path / "new").exists()
    assert calls == ([] if WINDOWS else ["folder"])  # One folder holds both names.


def test_replace_across_folders_syncs_both(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "file").write_bytes(b"moved")
    calls = synced(monkeypatch)
    disk.replace(tmp_path / "a" / "file", tmp_path / "b" / "file")
    assert (tmp_path / "b" / "file").read_bytes() == b"moved"
    assert calls == ([] if WINDOWS else ["folder", "folder"])


def test_replace_refuses_a_folder_with_something_in_it(tmp_path: Path) -> None:
    (tmp_path / "source").mkdir()
    (tmp_path / "target").mkdir()
    (tmp_path / "target" / "kept").write_bytes(b"kept")
    with pytest.raises(OSError, match=r"not empty|exists|Access is denied"):  # The last: Windows.
        disk.replace(tmp_path / "source", tmp_path / "target")
    assert (tmp_path / "target" / "kept").read_bytes() == b"kept"


@posix_modes
def test_a_private_folder_is_made_owner_only_with_the_folders_above_it(tmp_path: Path) -> None:
    """The danger: a folder above a private one made with the default mode, 0755 under the usual
    umask, so other users can list what's in it. mkdir(parents=True) does just that."""
    (tmp_path / "shared").mkdir(mode=0o755)
    old = os.umask(0o022)
    try:
        folder = disk.private_folder(tmp_path / "shared" / "a" / "b")
    finally:
        os.umask(old)
    assert folder == tmp_path / "shared" / "a" / "b"
    assert folder.is_dir()
    assert (mode(folder), mode(folder.parent)) == (0o700, 0o700)
    assert mode(tmp_path / "shared") == 0o755  # Already there: never changed.
    assert disk.private_folder(folder) == folder  # Already there: fine.


@posix_modes
def test_each_work_folder_is_new_owner_only_and_named_as_excluded(tmp_path: Path) -> None:
    first, second = disk.work_folder(tmp_path / "state"), disk.work_folder(tmp_path / "state")
    assert first != second
    assert first.parent == second.parent == tmp_path / "state"
    assert first.name.startswith(".horkos-work-")
    assert mode(first) == 0o700
    assert disk.work_folder(tmp_path, prefix=".restore-").name.startswith(".restore-")


def test_remove_tree_removes_everything_and_never_raises(tmp_path: Path) -> None:
    folder = tmp_path / "work"
    (folder / "deep").mkdir(parents=True)
    (folder / "deep" / "file").write_bytes(b"x")
    disk.remove_tree(folder)
    assert not folder.exists()
    disk.remove_tree(folder)  # Gone already.


def test_remove_removes_a_file_and_never_minds_one_that_is_gone(tmp_path: Path) -> None:
    (tmp_path / "file").write_bytes(b"x")
    disk.remove(tmp_path / "file")
    assert not (tmp_path / "file").exists()
    disk.remove(tmp_path / "file")
