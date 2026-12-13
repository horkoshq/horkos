"""backup_ledger: a consistent copy through SQLite's backup API, checked, named so it never
overwrites one, and nothing left behind when it fails."""

import sqlite3
import stat
import sys
from pathlib import Path

import pytest

from horkos.ledger import LedgerError, LedgerReader, LedgerStore, backup_ledger, fold
from tests.ledger.helpers import event, fill
from tests.ledger.migrations.fakes import event_rows


def test_the_backup_holds_every_event(store: LedgerStore, ledger_file: Path) -> None:
    fill(store, 250)
    store.append(event(251, key="ask-251"))
    store.next_number("ask")
    backup = backup_ledger(ledger_file, 1)
    assert backup == ledger_file.with_name("ledger.db.v1.bak")
    assert event_rows(backup) == event_rows(ledger_file)
    with LedgerReader.open(backup) as copy:
        assert copy.stats().count == 251
        assert fold(copy, 0, lambda count, _: count + 1) == 251


def test_the_backup_is_one_file_not_in_wal_mode(store: LedgerStore, ledger_file: Path) -> None:
    fill(store, 3)
    backup = backup_ledger(ledger_file, 1)
    connection = sqlite3.connect(backup)
    try:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    finally:
        connection.close()
    assert sorted(each.name for each in backup.parent.iterdir() if "bak" in each.name) == [
        "ledger.db.v1.bak"
    ]


def test_events_committed_while_a_reader_is_open_are_in_it(
    store: LedgerStore, ledger_file: Path
) -> None:
    fill(store, 5)
    with LedgerReader.open(ledger_file) as reader:
        assert reader.last_seq() == 5
        store.append(event(6))  # Still in the WAL file: the copy must include it.
        backup = backup_ledger(ledger_file, 1)
    assert len(event_rows(backup)) == 6


def test_a_second_backup_takes_the_next_name(store: LedgerStore, ledger_file: Path) -> None:
    first = backup_ledger(ledger_file, 1)
    store.append(event(1))
    second = backup_ledger(ledger_file, 1)
    third = backup_ledger(ledger_file, 1)
    assert [first.name, second.name, third.name] == [
        "ledger.db.v1.bak",
        "ledger.db.v1-2.bak",
        "ledger.db.v1-3.bak",
    ]
    assert len(event_rows(first)) == 0
    assert len(event_rows(third)) == 1


def test_a_name_taken_meanwhile_is_skipped(
    store: LedgerStore, ledger_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    taken = ledger_file.with_name("ledger.db.v1.bak")
    names = iter([taken, ledger_file.with_name("ledger.db.v1-2.bak")])
    taken.write_bytes(b"made by someone else meanwhile")

    def next_name(*_: object) -> Path:
        return next(names)

    monkeypatch.setattr("horkos.ledger.backup.backup_path", next_name)
    assert backup_ledger(ledger_file, 1).name == "ledger.db.v1-2.bak"
    assert taken.read_bytes() == b"made by someone else meanwhile"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no POSIX permission bits")
def test_the_backup_gets_the_ledgers_permissions(store: LedgerStore, ledger_file: Path) -> None:
    ledger_file.chmod(0o640)
    backup = backup_ledger(ledger_file, 1)
    assert stat.S_IMODE(backup.stat().st_mode) == 0o640


def test_a_backup_of_the_wrong_version_is_refused_and_removed(
    store: LedgerStore, ledger_file: Path
) -> None:
    with pytest.raises(LedgerError) as caught:
        backup_ledger(ledger_file, 2)
    backup = ledger_file.with_name("ledger.db.v2.bak")
    assert caught.value.what == (
        f"Couldn't back up the ledger at {ledger_file}: The backup at {backup} is version 1, not 2."
    )
    assert not backup.exists()


def test_a_copy_that_fails_leaves_nothing(
    store: LedgerStore, ledger_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr("horkos.ledger.backup._copy", broken)
    with pytest.raises(LedgerError, match="disk I/O error"):
        backup_ledger(ledger_file, 1)
    assert not ledger_file.with_name("ledger.db.v1.bak").exists()


def test_an_interrupt_leaves_nothing_and_goes_on(
    store: LedgerStore, ledger_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupted(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("horkos.ledger.backup._copy", interrupted)
    with pytest.raises(KeyboardInterrupt):
        backup_ledger(ledger_file, 1)
    assert not ledger_file.with_name("ledger.db.v1.bak").exists()


def test_a_folder_that_cant_be_written(
    store: LedgerStore, ledger_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(*_: object) -> int:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("horkos.ledger.backup.os.open", refused)
    with pytest.raises(LedgerError) as caught:
        backup_ledger(ledger_file, 1)
    assert caught.value.what == f"Couldn't back up the ledger at {ledger_file}: Permission denied."
    assert caught.value.fix.startswith(f"check that you can write to {ledger_file.parent}")


def test_a_name_windows_cant_hold_is_refused(tmp_path: Path) -> None:
    """A ledger named for a device, as con.db: its backup would be too. Refused on every system,
    so a state folder made on Linux still opens on Windows."""
    ledger = tmp_path / "con.db"
    LedgerStore.create(ledger).close()
    with pytest.raises(LedgerError) as caught:
        backup_ledger(ledger, 1)
    assert "con.db.v1.bak" in caught.value.what
    assert caught.value.fix == "rename the ledger file, then run this again."
    assert sorted(path.name for path in tmp_path.iterdir()) == ["con.db"]
