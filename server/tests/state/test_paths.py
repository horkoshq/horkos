"""paths.py: names valid on every system, the identity of folders, and Windows' long-path check.

The long-path test at the end runs on Windows only, at a depth past MAX_PATH, with the real
registry: GitHub's Windows runners turn long paths on, and the test checks that first.
"""

import os
import sqlite3
import sys
from pathlib import Path

import pytest

from horkos.ledger import LedgerStore
from horkos.state import SERVER, StateLock, read_holder
from horkos.state.paths import (
    FILE_LIMIT,
    FOLDER_LIMIT,
    TURN_ON,
    BadName,
    PathTooLong,
    long_path_problem,
    long_paths_enabled,
    name_problem,
    same_folder,
    state_path,
)

GOOD = ["ledger.db", "ledger.db.v1-2.bak", "server.json", ".project.json.k3x9a1b2.tmp", "CONSOLE",
        "nul-project", "com10", "Estado del proyecto ñ", "acme-3f9a2c"]  # fmt: skip


@pytest.mark.parametrize("name", GOOD)
def test_names_every_system_holds(tmp_path: Path, name: str) -> None:
    assert name_problem(name) is None
    assert state_path(tmp_path, name) == tmp_path / name


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("", "it names no file"),
        ("..", "it names no file"),
        ("a:b", "Windows forbids ':' in a name"),
        ("a<b>?", "Windows forbids '<', '>', '?' in a name"),
        ("tab\there", "Windows forbids '\\t' in a name"),
        ("a/b", "Windows forbids '/' in a name"),
        ("ledger.", "Windows drops a space or a period at the end of a name"),
        ("ledger ", "Windows drops a space or a period at the end of a name"),
        ("CON", "Windows reserves the name CON for a device"),
        ("nul.txt", "Windows reserves the name NUL for a device"),
        ("Aux .tar.gz", "Windows reserves the name AUX for a device"),
        ("com1", "Windows reserves the name COM1 for a device"),
        ("LPT9.log", "Windows reserves the name LPT9 for a device"),
        ("COM¹", "Windows reserves the name COM¹ for a device"),
    ],
)
def test_names_some_system_refuses(tmp_path: Path, name: str, why: str) -> None:
    assert name_problem(name) == why
    with pytest.raises(BadName, match="can't name a file on every system"):
        state_path(tmp_path, name)


def test_same_folder_asks_the_file_system(tmp_path: Path) -> None:
    (tmp_path / "acme" / "inner").mkdir(parents=True)
    assert same_folder(tmp_path / "acme", tmp_path / "acme" / "inner" / "..")
    assert not same_folder(tmp_path / "acme", tmp_path / "acme" / "inner")
    assert not same_folder(tmp_path / "acme", tmp_path / "gone")


def _deep(tmp_path: Path, length: int) -> Path:
    """A folder under `tmp_path` whose absolute path is `length` characters long."""
    room = length - len(str(tmp_path.absolute())) - 1
    parts = [("d" * 50) for _ in range(room // 51)]
    rest = room - 51 * len(parts)
    return tmp_path.joinpath(*parts, *(["e" * rest] if rest else []))


def test_no_check_off_windows(tmp_path: Path) -> None:
    deep = _deep(tmp_path, 400)
    assert long_path_problem(deep, deep / "ledger.db", platform="linux", enabled=_never) is None


def test_a_short_path_never_reads_the_registry(tmp_path: Path) -> None:
    assert (
        long_path_problem(tmp_path, tmp_path / "ledger.db", platform="win32", enabled=_never)
        is None
    )


def test_long_paths_on_lets_any_length_through(tmp_path: Path) -> None:
    deep = _deep(tmp_path, 400)
    assert long_path_problem(deep, deep / "a.db", platform="win32", enabled=lambda: True) is None


@pytest.mark.parametrize(
    ("folder_length", "ledger_name", "over"),
    [
        (FOLDER_LIMIT + 1, "ledger.db", ""),
        (FILE_LIMIT - len(".project.json.xxxxxxxx.tmp"), "ledger.db", ".project.json.xxxxxxxx.tmp"),
        (200, "l" * 60 + ".db", "l" * 60 + ".db-journal"),
    ],
)
def test_over_the_limit_with_long_paths_off_is_refused_with_the_fix(
    tmp_path: Path, folder_length: int, ledger_name: str, over: str
) -> None:
    """The folder, the longest name in it, and the ledger's journal, each over its limit in turn,
    with the registry read faked to say long paths are off."""
    deep = _deep(tmp_path, folder_length)
    problem = long_path_problem(deep, deep / ledger_name, platform="win32", enabled=_never)
    assert problem is not None
    assert problem.path == (deep / over if over else deep).absolute()
    assert problem.length == len(str(problem.path)) > problem.limit
    assert problem.what == (
        f"The state path {problem.path} is {problem.length} characters long, over Windows' limit "
        f"of {problem.limit}, and long paths aren't turned on for this system."
    )
    assert TURN_ON in problem.fix
    assert "Enable Win32 long paths" in problem.fix
    assert problem.fix.endswith("Or set a shorter paths.state.")
    assert str(PathTooLong(deep, 300, 259)) == PathTooLong(deep, 300, 259).what


def _never() -> bool:
    return False


@pytest.mark.skipif(sys.platform != "win32", reason="MAX_PATH is Windows' limit")
def test_a_state_folder_deeper_than_max_path_works_with_long_paths_on(tmp_path: Path) -> None:
    """Past 260 characters, with the real registry: the folder is made, the lock taken,
    server.json replaced, and the ledger created, written and read, with no `\\\\?\\` prefix."""
    assert long_paths_enabled(), "the Windows runner has long paths off: turn them on"
    deep = _deep(tmp_path, 300)
    assert len(str(deep)) > 260
    deep.mkdir(parents=True)
    assert long_path_problem(deep, deep / "ledger.db") is None
    with StateLock.acquire(deep, SERVER) as lock:
        lock.record(listening=("http://127.0.0.1:8787",))  # os.replace at this depth.
        assert read_holder(deep) == lock.holder
        with LedgerStore.create(deep / "ledger.db"):
            assert (deep / "ledger.db-wal").is_file()
        # Closed: SQLite folded the log in and removed it. (A read-only reader can't remove the
        # -wal and -shm it needs, so this is checked before the read below.)
        assert sorted(os.listdir(deep)) == ["ledger.db", "server.json", "server.lock"]
        uri = f"{(deep / 'ledger.db').as_uri()}?mode=ro&vfs=win32-longpath"
        connection = sqlite3.connect(uri, uri=True)
        try:
            assert connection.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] > 0
        finally:
            connection.close()
    assert "server.json" not in os.listdir(deep)
