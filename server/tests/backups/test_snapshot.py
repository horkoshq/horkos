"""The ledger's consistent copy: one file, no -wal or -shm, owner-only, checked before it's used,
with every event a running writer has committed; and the checks verify runs on a ledger."""

import hashlib
import sqlite3
import stat
import sys
from pathlib import Path

import pytest

from horkos.backups.errors import BackupError
from horkos.backups.manifest import LedgerFacts
from horkos.backups.snapshot import integrity, ledger_problems, read_facts, take
from horkos.ledger import LedgerError, LedgerStore
from tests.backups.kit import events
from tests.ledger.damage import zero_a_leaf
from tests.ledger.helpers import START, FakeClock, fill
from tests.ledger.migrations.fakes import use_fake_versions


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    path = tmp_path / "ledger.db"
    with LedgerStore.create(path, clock=FakeClock()) as store:
        fill(store, 5)
    return path


def sqlite(path: Path, *statements: str) -> Path:
    """A plain SQLite file at `path`, made by `statements` alone."""
    connection = sqlite3.connect(path, autocommit=True)
    try:
        for statement in statements:
            connection.execute(statement)
    finally:
        connection.close()
    return path


def test_the_copy_holds_what_a_running_writer_committed_as_one_file(tmp_path: Path) -> None:
    path, target = tmp_path / "ledger.db", tmp_path / "work" / "copy.db"
    target.parent.mkdir()
    with LedgerStore.create(path, clock=FakeClock()) as store:
        fill(store, 7)  # Still in the -wal: the writer is open.
        size, sha256 = take(path, target)
        fill(store, 2)  # Written after the copy: not in it.
    assert [each.seq for each in events(target)] == list(range(1, 8))
    assert size == target.stat().st_size
    assert sha256 == hashlib.sha256(target.read_bytes()).hexdigest()
    assert sorted(each.name for each in target.parent.iterdir()) == ["copy.db"]
    copy = sqlite3.connect(target)
    try:
        assert copy.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    finally:
        copy.close()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes; ACLs on Windows")
def test_the_copy_is_owner_only(ledger: Path, tmp_path: Path) -> None:
    take(ledger, tmp_path / "copy.db")
    assert stat.S_IMODE((tmp_path / "copy.db").stat().st_mode) == 0o600


def test_the_copy_never_writes_over_a_file(ledger: Path, tmp_path: Path) -> None:
    (tmp_path / "copy.db").write_bytes(b"kept")
    with pytest.raises(FileExistsError):
        take(ledger, tmp_path / "copy.db")
    assert (tmp_path / "copy.db").read_bytes() == b"kept"


def test_a_missing_ledger_or_one_that_isnt_sqlite_cant_be_copied(tmp_path: Path) -> None:
    with pytest.raises(LedgerError) as missing:
        take(tmp_path / "gone.db", tmp_path / "copy.db")
    assert missing.value.code == "ledger.missing"
    garbage = tmp_path / "garbage.db"
    garbage.write_bytes(b"not a database" * 300)
    with pytest.raises(LedgerError) as caught:
        take(garbage, tmp_path / "copy.db")
    assert caught.value.code == "ledger.cant-open"
    assert caught.value.what == f"Can't copy the ledger at {garbage}: file is not a database."


def test_a_damaged_ledger_is_never_backed_up_as_sound(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    with LedgerStore.create(path, clock=FakeClock()) as store:
        fill(store, 400)
    zero_a_leaf(path)
    with pytest.raises(BackupError) as caught:
        take(path, tmp_path / "copy.db")
    assert caught.value.code == "backup.failed"
    assert caught.value.what.startswith(
        f"The ledger at {path} is damaged, so it wasn't backed up: "
    )
    assert caught.value.fix.endswith("Nothing was changed.")


def test_integrity_is_empty_for_a_sound_ledger_and_names_each_problem_otherwise(
    ledger: Path, tmp_path: Path
) -> None:
    assert integrity(ledger) == []
    assert integrity(tmp_path / "gone.db") == [f"There's no ledger at {tmp_path / 'gone.db'}."]
    (tmp_path / "garbage.db").write_bytes(b"x" * 4096)
    assert integrity(tmp_path / "garbage.db") == ["SQLite can't read it: file is not a database."]
    broken = sqlite(
        tmp_path / "broken.db",
        "CREATE TABLE t (a)",
        "INSERT INTO t VALUES (NULL)",
        "PRAGMA writable_schema = ON",
        "UPDATE sqlite_schema SET sql = 'CREATE TABLE t (a NOT NULL)' WHERE name = 't'",
    )
    assert integrity(broken) == ["NULL value in t.a"]


def test_the_facts_are_the_schema_version_and_the_events_numbers(
    ledger: Path, tmp_path: Path
) -> None:
    assert read_facts(ledger) == LedgerFacts(1, 5, 1, 5, events(ledger)[-1].time)
    assert events(ledger)[-1].time > START
    empty = tmp_path / "empty.db"
    LedgerStore.create(empty).close()
    assert read_facts(empty) == LedgerFacts(1, 0, 0, 0, None)


def test_facts_of_a_file_that_isnt_a_ledger_are_refused(tmp_path: Path) -> None:
    other = sqlite(tmp_path / "other.db", "CREATE TABLE notes (text)")
    with pytest.raises(LedgerError) as caught:
        read_facts(other)
    assert caught.value.code == "ledger.not-a-ledger"
    odd = sqlite(tmp_path / "odd.db", "CREATE TABLE events (x)", "PRAGMA user_version = 1")
    with pytest.raises(LedgerError) as unread:
        read_facts(odd)
    assert unread.value.code == "ledger.cant-open"
    assert unread.value.what == f"Can't read the ledger at {odd}: no such column: seq."


def test_ledger_problems_are_full_checks_findings_with_where_each_is(ledger: Path) -> None:
    assert ledger_problems(ledger) == []
    sqlite(ledger, "CREATE TABLE extra (x)")
    assert ledger_problems(ledger) == [
        "The table extra isn't part of the ledger's schema. (table extra)"
    ]


def test_a_newer_schema_is_a_problem(ledger: Path) -> None:
    sqlite(ledger, "PRAGMA user_version = 2")
    assert ledger_problems(ledger) == [
        "The schema version is 2; this Horkos reads 1 to 1. (user_version)"
    ]


def test_an_older_schema_is_no_problem_since_the_server_migrates_it(
    ledger: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_fake_versions(monkeypatch)
    monkeypatch.setattr("horkos.backups.snapshot.SCHEMA_VERSION", 3)
    assert ledger_problems(ledger) == []
    sqlite(ledger, "CREATE TABLE extra (x)", "PRAGMA user_version = 4")
    assert ledger_problems(ledger) == [
        "The schema version is 4; this Horkos reads 1 to 3. (user_version)"
    ]
