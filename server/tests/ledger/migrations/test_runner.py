"""Running migrations: one transaction per step, the version stamped in it, and a failed step
rolled back, its DDL and its version with it, leaving the steps before it done."""

import sqlite3
from pathlib import Path
from typing import cast

import pytest

from horkos.ledger import MigrationError, migrate_schema
from horkos.ledger.migrations.registry import read_migration
from horkos.ledger.migrations.runner import run_step, run_steps
from tests.ledger.migrations.fakes import FAKE_MIGRATIONS, make_v1_ledger, version_of

BROKEN = read_migration(
    "0003_index_streams_and_types.sql",
    "-- Index events by stream\n"
    "CREATE INDEX events_by_stream_type ON events (stream, type);\n"
    "CREATE TABLE notes (text TEXT) STRICT;\n"
    "CREATE INDEX broken ON no_such_table (name);\n",
)


def writer(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path, autocommit=True)


def names(path: Path) -> set[str]:
    connection = writer(path)
    try:
        rows: list[tuple[str]] = connection.execute("SELECT name FROM sqlite_schema").fetchall()
        return {row[0] for row in rows}
    finally:
        connection.close()


def test_each_step_runs_and_stamps_its_version(tmp_path: Path) -> None:
    path = make_v1_ledger(tmp_path / "ledger.db", 5)
    connection = writer(path)
    try:
        assert migrate_schema(connection, FAKE_MIGRATIONS) == FAKE_MIGRATIONS
        assert not connection.in_transaction
        assert migrate_schema(connection, FAKE_MIGRATIONS) == ()  # Nothing left to do.
    finally:
        connection.close()
    assert version_of(path) == 3
    assert {"traces", "events_by_stream_type"} <= names(path)


def test_a_failed_step_rolls_back_its_ddl_and_version_and_stops(tmp_path: Path) -> None:
    path = make_v1_ledger(tmp_path / "ledger.db", 5)
    connection = writer(path)
    try:
        with pytest.raises(MigrationError) as caught:
            migrate_schema(connection, (FAKE_MIGRATIONS[0], BROKEN))
        assert not connection.in_transaction
    finally:
        connection.close()
    error = caught.value
    assert error.what.startswith("The migration 0003_index_streams_and_types.sql failed: no such")
    assert error.what.endswith("no_such_table. The ledger was left at version 2.")
    assert (error.step, error.version, error.backup) == (BROKEN, 2, None)
    assert isinstance(error.error, sqlite3.OperationalError)
    assert version_of(path) == 2
    found = names(path)
    assert "traces" in found  # Step 2 stays done.
    assert not {"notes", "events_by_stream_type"} & found  # Step 3 left nothing behind.


def test_running_again_continues_from_the_last_good_version(tmp_path: Path) -> None:
    path = make_v1_ledger(tmp_path / "ledger.db", 5)
    connection = writer(path)
    try:
        with pytest.raises(MigrationError):
            migrate_schema(connection, (FAKE_MIGRATIONS[0], BROKEN))
        assert migrate_schema(connection, FAKE_MIGRATIONS) == FAKE_MIGRATIONS[1:]
    finally:
        connection.close()
    assert version_of(path) == 3


def test_a_step_waits_for_no_one_else_s_write(tmp_path: Path) -> None:
    """BEGIN IMMEDIATE: a step refuses to start while another connection holds the write lock."""
    path = make_v1_ledger(tmp_path / "ledger.db")
    other = writer(path)
    connection = sqlite3.connect(path, autocommit=True, timeout=0)
    try:
        other.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            run_step(connection, FAKE_MIGRATIONS[0])
        other.execute("ROLLBACK")
    finally:
        other.close()
        connection.close()
    assert version_of(path) == 1


class EndedByItself:
    """A connection whose step fails after SQLite already ended the transaction, as it does on
    some errors, such as a full disk."""

    in_transaction = False

    def execute(self, sql: str) -> None:
        assert sql == "BEGIN IMMEDIATE"

    def executescript(self, _: str) -> None:
        raise sqlite3.OperationalError("database or disk is full")


def test_a_step_that_sqlite_rolled_back_itself() -> None:
    connection = cast(sqlite3.Connection, EndedByItself())
    with pytest.raises(MigrationError, match="database or disk is full"):
        run_steps(connection, FAKE_MIGRATIONS)
