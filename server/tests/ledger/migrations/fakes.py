"""Fake schema versions 2 and 3 for the tests, and ledgers of version 1 to migrate.

fake_sql/ holds two migrations, and fake_schema_v3.sql the schema.sql a contributor would
write with them. use_fake_versions makes 3 the current version, the fake files the shipped
migrations, and the fake schema.sql the one a new ledger is made from.
"""

import sqlite3
from pathlib import Path

import pytest

from horkos.ledger import SchemaMigration
from horkos.ledger.events import encode
from horkos.ledger.migrations import load_migrations

HERE = Path(__file__).parent
V1_SCHEMA = (HERE / "schema_v1.sql").read_text(encoding="utf-8")
"""schema.sql as it was at version 1, frozen."""
V3_SCHEMA = (HERE / "fake_schema_v3.sql").read_text(encoding="utf-8")
FAKE_MIGRATIONS: tuple[SchemaMigration, ...] = load_migrations(HERE / "fake_sql", 3)

EVENT_ROWS = (
    "SELECT seq, time, stream, type, version, actor, CAST(payload AS BLOB), key "
    "FROM events ORDER BY seq"
)


def use_fake_versions(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make 3 the current version, with the fake migrations and the fake schema.sql."""
    monkeypatch.setattr("horkos.ledger.layout.SCHEMA_VERSION", 3)
    monkeypatch.setattr("horkos.ledger.migrations.SCHEMA_MIGRATIONS", FAKE_MIGRATIONS)
    monkeypatch.setattr("horkos.ledger.layout.schema_text", lambda: V3_SCHEMA)


def make_v1_ledger(path: Path, count: int = 0) -> Path:
    """A ledger of version 1 at `path`, in WAL mode, with `count` events, every third keyed,
    and a sequence. Written with SQL alone, so it doesn't depend on today's code."""
    connection = sqlite3.connect(path, autocommit=True)
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("BEGIN IMMEDIATE")
        connection.executescript(V1_SCHEMA)
        for n in range(1, count + 1):
            payload = encode({"n": n, "title": f"Acme task {n}", "tags": ["é", n % 3]})
            key = f"ask-{n}" if n % 3 == 0 else None
            connection.execute(
                "INSERT INTO events (time, stream, type, version, actor, payload, key) "
                "VALUES (?, ?, ?, 1, 'dana', ?, ?)",
                (1_796_893_200_000_000 + n, f"unit:U-{n % 5}", "ask.created", payload, key),
            )
        if count:
            connection.execute("INSERT INTO sequences (name, last) VALUES ('ask', ?)", (count,))
        connection.execute("COMMIT")
    finally:
        connection.close()
    return path


def event_rows(path: Path) -> list[tuple[object, ...]]:
    """Every event row as stored, the payload as bytes, in seq order."""
    connection = sqlite3.connect(f"{path.absolute().as_uri()}?mode=ro", uri=True)
    try:
        return connection.execute(EVENT_ROWS).fetchall()
    finally:
        connection.close()


def version_of(path: Path) -> int:
    connection = sqlite3.connect(f"{path.absolute().as_uri()}?mode=ro", uri=True)
    try:
        row: tuple[int] = connection.execute("PRAGMA user_version").fetchone()
        return row[0]
    finally:
        connection.close()
