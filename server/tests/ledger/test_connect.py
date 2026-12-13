"""connect.py: the SQLite version floor, the writer's pragmas, and readers that can't write."""

import sqlite3
from pathlib import Path

import pytest

from horkos.ledger import LedgerError, LedgerStore, quick_check
from horkos.ledger.connect import (
    BUSY_TIMEOUT_MS,
    JOURNAL_SIZE_LIMIT,
    check_sqlite_version,
    file_uri,
    open_reader,
    open_writer,
)

FULL = 2  # PRAGMA synchronous reads back FULL as 2.


@pytest.mark.parametrize("found", ["3.37.2", "3.8.11", "2.9.0"])
def test_an_older_sqlite_is_refused(found: str) -> None:
    with pytest.raises(LedgerError, match=rf"needs SQLite 3\.38\.0 or later.*has SQLite {found}"):
        check_sqlite_version(found)


@pytest.mark.parametrize("found", ["3.38.0", "3.45.1", "4.0.0"])
def test_a_new_enough_sqlite_passes(found: str) -> None:
    check_sqlite_version(found)


def test_the_running_sqlite_passes() -> None:
    check_sqlite_version()


def test_a_uri_escapes_spaces_accents_and_marks(tmp_path: Path) -> None:
    uri = file_uri(tmp_path / "état #1?" / "ledger.db", "ro")
    assert uri.startswith("file:")
    assert uri.endswith("/%C3%A9tat%20%231%3F/ledger.db?mode=ro")


@pytest.mark.parametrize(("extra", "vfs"), [(0, False), (1, True)])
def test_a_path_long_for_windows_takes_the_long_path_vfs(
    tmp_path: Path, extra: int, vfs: bool
) -> None:
    """On Windows, once the ledger's journal would pass 259 characters; never elsewhere."""
    used = len(str(tmp_path.absolute() / "a" / "ledger.db-journal")) - 1
    path = tmp_path / ("a" * (259 - used + extra)) / "ledger.db"
    assert file_uri(path, "rw", platform="win32").endswith("&vfs=win32-longpath") is vfs
    assert "vfs=" not in file_uri(path, "rw", platform="linux")


def test_the_writer_settings(ledger_file: Path) -> None:
    writer = open_writer(ledger_file, create=True, check=quick_check)
    try:
        read = {
            name: writer.execute(f"PRAGMA {name}").fetchone()[0]
            for name in ("journal_mode", "synchronous", "busy_timeout", "journal_size_limit")
        }
        assert read == {
            "journal_mode": "wal",
            "synchronous": FULL,
            "busy_timeout": BUSY_TIMEOUT_MS,
            "journal_size_limit": JOURNAL_SIZE_LIMIT,
        }
        assert writer.execute("PRAGMA foreign_keys").fetchone() == (0,)
        assert writer.autocommit is True
    finally:
        writer.close()


def test_a_reader_refuses_every_write(store: LedgerStore, ledger_file: Path) -> None:
    reader = open_reader(ledger_file)
    try:
        assert reader.execute("PRAGMA query_only").fetchone() == (1,)
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            reader.execute("INSERT INTO sequences VALUES ('ask', 1)")
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            reader.execute("CREATE TABLE notes (text TEXT)")
    finally:
        reader.close()


def test_a_reader_needs_the_file(tmp_path: Path) -> None:
    with pytest.raises(LedgerError, match="There's no ledger at"):
        open_reader(tmp_path / "ledger.db")


def test_the_writer_never_creates_a_file_it_only_opens(tmp_path: Path) -> None:
    with pytest.raises(LedgerError, match="Can't open the ledger"):
        open_writer(tmp_path / "missing" / "ledger.db", create=False, check=quick_check)
    assert not (tmp_path / "missing").exists()


def test_a_file_that_isnt_sqlite(tmp_path: Path) -> None:
    file = tmp_path / "notes.txt"
    file.write_bytes(b"Acme meeting notes. " * 100)
    with pytest.raises(LedgerError, match="isn't a ledger"):
        open_writer(file, create=False, check=quick_check)
    with pytest.raises(LedgerError, match="isn't a ledger"):
        LedgerStore.open(file)


def test_a_writer_pragma_that_fails(ledger_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("horkos.ledger.connect.WRITER_PRAGMAS", ("PRAGMA journal_mode = (",))
    with pytest.raises(LedgerError) as caught:
        open_writer(ledger_file, create=True, check=quick_check)
    assert caught.value.what.startswith(f"Can't open the ledger at {ledger_file}: ")
    assert caught.value.fix == (
        "check that no other program holds it open, and that the disk is sound."
    )
