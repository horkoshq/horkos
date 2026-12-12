"""schema.sql and the migrations agree: a ledger made from schema.sql and one made from version 1
plus every migration have the same tables, triggers, indexes, views and version. And migrating
never changes an event row.

This is what makes a contributor change both: a new file in migrations/sql/ without schema.sql
to match, or the other way round, fails here. Run on the shipped set, and on the fakes.
"""

import sqlite3
from collections.abc import Sequence
from pathlib import Path

import pytest

from horkos.ledger import SCHEMA_MIGRATIONS, SchemaMigration, migrate_schema
from horkos.ledger.integrity import definitions, normalized
from horkos.ledger.layout import schema_text
from tests.ledger.migrations.fakes import (
    FAKE_MIGRATIONS,
    V1_SCHEMA,
    V3_SCHEMA,
    event_rows,
    make_v1_ledger,
)

type Schema = tuple[dict[tuple[str, str], str], int]


def made_from(sql: str) -> Schema:
    connection = sqlite3.connect(":memory:", autocommit=True)
    try:
        connection.executescript(sql)
        version: tuple[int] = connection.execute("PRAGMA user_version").fetchone()
        return definitions(connection), version[0]
    finally:
        connection.close()


def migrated(migrations: Sequence[SchemaMigration]) -> Schema:
    connection = sqlite3.connect(":memory:", autocommit=True)
    try:
        connection.executescript(V1_SCHEMA)
        migrate_schema(connection, migrations)
        version: tuple[int] = connection.execute("PRAGMA user_version").fetchone()
        return definitions(connection), version[0]
    finally:
        connection.close()


def test_schema_sql_matches_version_1_plus_every_migration() -> None:
    assert migrated(SCHEMA_MIGRATIONS) == made_from(schema_text())


def test_the_fake_schema_matches_version_1_plus_the_fake_migrations() -> None:
    expected, version = made_from(V3_SCHEMA)
    assert migrated(FAKE_MIGRATIONS) == (expected, version)
    assert version == 3
    assert ("table", "traces") in expected


def test_a_migration_without_schema_sql_to_match_fails() -> None:
    assert migrated(FAKE_MIGRATIONS[:1]) != made_from(V3_SCHEMA)
    assert migrated(FAKE_MIGRATIONS) != made_from(schema_text())


@pytest.mark.parametrize(
    "migrations", [SCHEMA_MIGRATIONS, FAKE_MIGRATIONS], ids=["shipped", "fake"]
)
def test_migrating_leaves_every_event_row_byte_identical(
    tmp_path: Path, migrations: Sequence[SchemaMigration]
) -> None:
    path = make_v1_ledger(tmp_path / "ledger.db", 300)
    before = event_rows(path)
    connection = sqlite3.connect(path, autocommit=True)
    try:
        migrate_schema(connection, migrations)
    finally:
        connection.close()
    assert event_rows(path) == before
    assert len(before) == 300


def test_normalized_ignores_comments_spacing_and_if_not_exists() -> None:
    assert normalized(
        "CREATE TABLE IF NOT EXISTS t (\n  a TEXT, -- the a\n  b /* the b */ INT\n) STRICT"
    ) == normalized("CREATE TABLE t (a TEXT,b INT) STRICT")
    assert normalized("CREATE VIEW v AS SELECT a FROM t") != normalized(
        "CREATE VIEW v AS SELECT b FROM t"
    )
