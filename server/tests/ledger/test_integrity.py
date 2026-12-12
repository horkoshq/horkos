"""Integrity: the quick check that refuses a damaged ledger before anything writes to it, and
every finding of the full check, on ledgers damaged or tampered with on purpose."""

import sqlite3
from pathlib import Path
from typing import cast

import pytest

from horkos.ledger import Finding, LedgerError, LedgerStore, full_check, quick_check
from tests.ledger.damage import zero_a_leaf
from tests.ledger.helpers import FakeClock, event, fill
from tests.ledger.migrations.fakes import use_fake_versions


def tamper(path: Path, *statements: str) -> None:
    """Run `statements` in a connection of their own, CHECK constraints off: as another tool
    could, with the ledger's triggers dropped first."""
    connection = sqlite3.connect(path, autocommit=True)
    try:
        connection.execute("PRAGMA ignore_check_constraints = ON")
        for statement in statements:
            connection.execute(statement)
    finally:
        connection.close()


@pytest.fixture
def ledger(ledger_file: Path) -> Path:
    """A closed ledger of 400 events and a sequence, all in the main file."""
    with LedgerStore.create(ledger_file, clock=FakeClock()) as store:
        fill(store, 400, type_="ask.created")
        store.append(event(401, key="ask-401"))
        store.next_number("ask")
    return ledger_file


def where(findings: list[Finding]) -> list[str]:
    return [finding.where for finding in findings]


def test_a_sound_ledger_passes_both_checks(ledger: Path) -> None:
    assert full_check(ledger) == []
    with LedgerStore.open(ledger) as store:
        assert store.stats().count == 401


def test_a_damaged_ledger_is_refused_before_anything_writes(ledger: Path) -> None:
    zero_a_leaf(ledger)
    damaged = ledger.read_bytes()
    with pytest.raises(LedgerError) as caught:
        LedgerStore.open(ledger)
    assert caught.value.what.startswith(f"The ledger at {ledger} is damaged: ")
    assert caught.value.fix == (
        "run horkos ledger check for details, then restore a backup or export what's readable "
        "with horkos ledger export."
    )
    assert ledger.read_bytes() == damaged  # Not even switched to WAL mode.
    backup = ledger.with_name("ledger.db.v1.bak")
    backup.write_bytes(b"")
    with pytest.raises(LedgerError) as caught:
        LedgerStore.open(ledger, migrate="auto")
    assert f"restore the newest backup, {backup}, or export" in caught.value.fix
    findings = full_check(ledger)
    assert findings
    assert all(finding.what for finding in findings)


class FakeConnection:
    """Gives quick_check one answer."""

    def __init__(self, rows: list[tuple[str]] | None = None, code: int = 0) -> None:
        self.rows, self.code = rows, code

    def execute(self, _: str) -> "FakeConnection":
        if self.rows is None:
            error = sqlite3.DatabaseError("database disk image is malformed")
            error.sqlite_errorcode = self.code
            raise error
        return self

    def fetchall(self) -> list[tuple[str]]:
        return self.rows or []


def check(fake: FakeConnection, path: Path) -> LedgerError:
    with pytest.raises(LedgerError) as caught:
        quick_check(cast(sqlite3.Connection, fake), path)
    return caught.value


def test_what_the_quick_check_says(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    rows = [("row 3 missing from index events_by_type",), ("row 4 missing",), ("row 5",)]
    assert check(FakeConnection(rows), path).what == (
        f"The ledger at {path} is damaged: SQLite's quick check found "
        "'row 3 missing from index events_by_type', and 2 more."
    )
    assert check(FakeConnection(rows[:1]), path).what.endswith("events_by_type'.")
    corrupt = check(FakeConnection(code=sqlite3.SQLITE_CORRUPT), path)
    assert corrupt.what == (
        f"The ledger at {path} is damaged: SQLite can't read it: database disk image is malformed."
    )
    not_a_ledger = check(FakeConnection(code=sqlite3.SQLITE_NOTADB), path)
    assert not_a_ledger.what.startswith(f"{path} isn't a ledger")


def test_a_version_out_of_range(ledger: Path) -> None:
    for version in (0, 2):
        tamper(ledger, f"PRAGMA user_version = {version}")
        assert full_check(ledger) == [
            Finding(f"The schema version is {version}; this Horkos reads 1 to 1.", "user_version")
        ]


def test_an_older_version_isnt_compared(ledger: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    use_fake_versions(monkeypatch)
    [finding] = full_check(ledger)
    assert finding.where == "user_version"
    assert finding.what.startswith("The ledger is version 1, older than this Horkos's 3")
    assert finding.what.endswith("run horkos ledger migrate.")


def test_tables_triggers_indexes_and_views_as_schema_sql_defines_them(ledger: Path) -> None:
    tamper(
        ledger,
        "DROP TRIGGER events_refuse_delete",
        "DROP VIEW event_types",
        "CREATE VIEW event_types AS SELECT 1 AS type",
        "CREATE INDEX events_by_key_too ON events (key)",
    )
    assert full_check(ledger) == [
        Finding("The trigger events_refuse_delete is missing.", "trigger events_refuse_delete"),
        Finding("The view event_types isn't as schema.sql defines it.", "view event_types"),
        Finding(
            "The index events_by_key_too isn't part of the ledger's schema.",
            "index events_by_key_too",
        ),
    ]


def test_the_rules_events_keep(ledger: Path) -> None:
    tamper(
        ledger,
        "DROP TRIGGER events_refuse_out_of_order",
        "DROP TRIGGER events_refuse_delete",
        "DROP INDEX events_by_key",
        "DELETE FROM events WHERE seq IN (10, 11)",
        "INSERT INTO events (time, stream, type, version, actor, payload, key) "
        "VALUES (5, 'room:R-1', 'ask.created', 1, 'dana', '[1]', 'ask-401')",
        "INSERT INTO events (time, stream, type, version, actor, payload) "
        "VALUES (6, 'room:R-1', 'ask.created', 1, 'dana', '{not json')",
        "DROP TRIGGER sequences_refuse_going_back",
        "UPDATE sequences SET last = 0 WHERE name = 'ask'",
    )
    findings = full_check(ledger)
    assert where(findings) == [
        "index events_by_key",
        "trigger events_refuse_delete",
        "trigger events_refuse_out_of_order",
        "trigger sequences_refuse_going_back",
        "seq 12",
        "seq 402",
        "seq 402",
        "seq 403",
        "seq 403",
        "key ask-401",
        "sequence ask",
    ]
    assert [finding.what for finding in findings[4:]] == [
        "The events between seq 9 and seq 12 are missing.",
        "Its time is earlier than an event before it.",
        "Its payload isn't a JSON object.",
        "Its time is earlier than an event before it.",
        "Its payload isn't a JSON object.",
        "2 events have this key.",
        "Its last number is 0, not a whole number from 1.",
    ]


def test_without_the_events_table_its_rules_arent_checked(ledger: Path) -> None:
    tamper(ledger, "DROP TABLE events")
    findings = full_check(ledger)
    assert "table events" in where(findings)
    assert not any(each.startswith("seq ") for each in where(findings))


def test_a_file_sqlite_cant_read(tmp_path: Path) -> None:
    path = tmp_path / "ledger.db"
    path.write_bytes(b"Acme notes. " * 1000)
    assert full_check(path) == [
        Finding("SQLite can't read the file: file is not a database.", "the whole file")
    ]
