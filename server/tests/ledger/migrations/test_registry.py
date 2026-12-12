"""The migration files: their names, their descriptions, their numbering and the rules their
statements follow, on the shipped set and on fakes."""

from importlib.resources import files
from pathlib import Path

import pytest

from horkos.ledger import SCHEMA_MIGRATIONS, SCHEMA_VERSION, plan_schema
from horkos.ledger.migrations import load_migrations
from horkos.ledger.migrations.registry import read_migration, statements
from tests.ledger.migrations.fakes import FAKE_MIGRATIONS

GOOD = "-- Add the tags table\nCREATE TABLE tags (name TEXT PRIMARY KEY) STRICT;\n"


def write(folder: Path, files_: dict[str, str]) -> Path:
    folder.mkdir(exist_ok=True)
    for name, text in files_.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def test_the_shipped_migrations_run_from_2_to_the_schema_version() -> None:
    folder = files("horkos.ledger.migrations").joinpath("sql")
    assert load_migrations(folder, SCHEMA_VERSION) == SCHEMA_MIGRATIONS
    assert [step.version for step in SCHEMA_MIGRATIONS] == list(range(2, SCHEMA_VERSION + 1))
    assert folder.joinpath("README.md").is_file()


def test_the_fakes_load_in_order() -> None:
    assert [
        (step.version, step.from_version, step.file, step.description) for step in FAKE_MIGRATIONS
    ] == [
        (2, 1, "0002_add_traces.sql", "Add a trace to each event, and the traces table"),
        (
            3,
            2,
            "0003_index_streams_and_types.sql",
            "Index events by stream and type, and show the trace in events_readable",
        ),
    ]


def test_plan_takes_the_steps_after_a_version() -> None:
    assert plan_schema(1, FAKE_MIGRATIONS) == FAKE_MIGRATIONS
    assert plan_schema(2, FAKE_MIGRATIONS) == FAKE_MIGRATIONS[1:]
    assert plan_schema(3, FAKE_MIGRATIONS) == ()
    assert plan_schema(SCHEMA_VERSION) == ()


@pytest.mark.parametrize(
    ("names", "message"),
    [
        (["0003_b.sql"], r"produce versions \[3\], but they must produce \[2, 3\]"),
        (["0002_a.sql", "0002_b.sql", "0003_c.sql"], r"produce versions \[2, 2, 3\]"),
        (["0002_a.sql"], r"produce versions \[2\], but they must produce \[2, 3\]"),
        (
            ["0002_a.sql", "0003_b.sql", "0004_c.sql"],
            r"\[2, 3, 4\], but they must produce \[2, 3\]",
        ),
    ],
)
def test_the_files_must_be_numbered_2_to_the_version(
    tmp_path: Path, names: list[str], message: str
) -> None:
    folder = write(tmp_path / "sql", dict.fromkeys(names, GOOD))
    with pytest.raises(ValueError, match=message):
        load_migrations(folder, 3)


def test_the_readme_is_skipped_and_a_folder_refused(tmp_path: Path) -> None:
    folder = write(tmp_path / "sql", {"README.md": "# Notes\n"})
    assert load_migrations(folder, 1) == ()
    (folder / "0002_more").mkdir()
    with pytest.raises(ValueError, match="0002_more is a folder"):
        load_migrations(folder, 2)


@pytest.mark.parametrize(
    "name", ["2_add.sql", "0002-add.sql", "0002_Add.sql", "0002_.sql", "0002_add.txt"]
)
def test_a_misnamed_file_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match=r"isn.t named NNNN_short_name\.sql"):
        read_migration(name, GOOD)


@pytest.mark.parametrize(
    "first", ["CREATE TABLE tags (name TEXT) STRICT;", "-- Add the tags table.", "--", "\n-- Add"]
)
def test_the_first_line_describes_it_without_a_full_stop(first: str) -> None:
    with pytest.raises(ValueError, match="one-line comment that describes it"):
        read_migration("0002_add_tags.sql", f"{first}\nCREATE TABLE tags (name TEXT) STRICT;\n")


def test_a_byte_order_mark_is_allowed() -> None:
    assert read_migration("0002_add_tags.sql", "﻿" + GOOD).description == "Add the tags table"


@pytest.mark.parametrize(
    "statement",
    [
        "BEGIN",
        "COMMIT",
        "end transaction",
        "ROLLBACK",
        "SAVEPOINT a",
        "RELEASE a",
        "VACUUM",
        "ATTACH 'other.db' AS other",
        "DETACH other",
        "PRAGMA user_version = 9",
    ],
)
def test_transaction_control_and_pragmas_are_the_runners(statement: str) -> None:
    with pytest.raises(ValueError, match="transaction control and pragmas are the runner's"):
        read_migration("0002_add_tags.sql", f"{GOOD}{statement};\n")


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE events SET actor = 'acme'",
        "UPDATE OR IGNORE events SET actor = 'acme'",
        "DELETE FROM events WHERE seq = 1",
        "INSERT INTO events (time) VALUES (1)",
        "INSERT OR REPLACE INTO events (time) VALUES (1)",
        "REPLACE INTO events (time) VALUES (1)",
        "DROP TABLE events",
        "drop table if exists events",
        "ALTER TABLE events RENAME TO old_events",
        "ALTER TABLE events DROP COLUMN key",
    ],
)
def test_event_rows_are_never_changed(statement: str) -> None:
    with pytest.raises(ValueError, match="never changes or deletes an event row"):
        read_migration("0002_add_tags.sql", f"{GOOD}{statement};\n")


@pytest.mark.parametrize(
    "statement",
    [
        "ALTER TABLE events ADD COLUMN trace TEXT",
        "INSERT INTO tags (name) SELECT DISTINCT type FROM events",
        "UPDATE tags SET name = 'acme'",
        "DROP VIEW events_readable",
        "DROP TRIGGER events_refuse_update",
        "CREATE INDEX events_by_actor_time ON events (actor, time)",
    ],
)
def test_what_a_migration_may_do(statement: str) -> None:
    assert read_migration("0002_add_tags.sql", f"{GOOD}{statement};\n").version == 2


def test_statements_keep_a_triggers_body_whole_and_drop_comments() -> None:
    sql = (
        "-- Add a trigger\n"
        "CREATE TRIGGER t BEFORE DELETE ON tags BEGIN SELECT RAISE(ABORT, 'no; never'); END;\n"
        "/* a note; with a semicolon */ CREATE INDEX i ON tags (name);\n"
        "-- trailing comment only\n"
    )
    assert statements(sql) == [
        "CREATE TRIGGER t BEFORE DELETE ON tags BEGIN SELECT RAISE(ABORT, 'no; never'); END",
        "CREATE INDEX i ON tags (name)",
    ]
