"""Finding the numbered migration files and checking them, before any of them runs.

Each file is sql/NNNN_short_name.sql, where NNNN is the version it produces: 0002 takes a ledger
from version 1, which schema.sql made, to 2. Its first line is a comment that describes it in one
line, shown before migrating. The files must be numbered 2, 3, 4 and on, with no gap and no
repeat, up to SCHEMA_VERSION. Each statement in them is checked against the rules in
sql/README.md: no transaction control or pragma, since the runner does those, and no change to
an event row.

Sources, checked 12 Dec 2026: https://docs.python.org/3.12/library/importlib.resources.html,
and sqlite3.complete_statement, to split a file into statements, triggers' bodies included.
"""

import re
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from importlib.resources.abc import Traversable

FILE_NAME = re.compile(r"(\d{4})_([a-z0-9]+(?:_[a-z0-9]+)*)\.sql")
OTHER_FILES = {"README.md"}
DESCRIPTION = re.compile(r"-- *(\S.*)")
COMMENT = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
# Statements the runner owns: a file that ran one would end its transaction or its version.
RUNNER_ONLY = re.compile(
    r"(BEGIN|COMMIT|END|ROLLBACK|SAVEPOINT|RELEASE|VACUUM|ATTACH|DETACH|PRAGMA)\b", re.IGNORECASE
)
# Statements that would change or delete event rows. A change in what an event means is an
# upcaster instead: see horkos.ledger.upcasters.
CHANGES_EVENTS = re.compile(
    r"(UPDATE\s+(OR\s+\w+\s+)?events\b"
    r"|DELETE\s+FROM\s+events\b"
    r"|(INSERT|REPLACE)\b.*?\bINTO\s+events\b"
    r"|DROP\s+TABLE\s+(IF\s+EXISTS\s+)?events\b"
    r"|ALTER\s+TABLE\s+events\s+(RENAME|DROP)\b)",
    re.IGNORECASE | re.DOTALL,
)


@dataclass(frozen=True, slots=True)
class SchemaMigration:
    """One numbered SQL file: the version it produces, its file's name, its description and
    its SQL."""

    version: int
    file: str
    description: str
    sql: str

    @property
    def from_version(self) -> int:
        return self.version - 1


def statements(sql: str) -> list[str]:
    """The statements of `sql`, each whole: a trigger's body stays with its CREATE TRIGGER."""
    found: list[str] = []
    pending = ""
    for piece in sql.split(";"):
        pending += piece + ";"
        if sqlite3.complete_statement(pending):
            text = COMMENT.sub(" ", pending).strip().rstrip(";").strip()
            if text:
                found.append(text)
            pending = ""
    return found


def _broken_rule(statement: str) -> str | None:
    if RUNNER_ONLY.match(statement):
        return "transaction control and pragmas are the runner's"
    if CHANGES_EVENTS.match(statement):
        return "a migration never changes or deletes an event row"
    return None


def read_migration(name: str, sql: str) -> SchemaMigration:
    """The migration in the file called `name`. Raises ValueError when it breaks a rule."""
    matched = FILE_NAME.fullmatch(name)
    if matched is None:
        raise ValueError(f"{name} isn't named NNNN_short_name.sql, such as 0002_add_tags.sql")
    first = sql.lstrip("﻿").split("\n", 1)[0].strip()
    described = DESCRIPTION.fullmatch(first)
    if described is None or described.group(1).endswith("."):
        raise ValueError(
            f"{name} must start with a one-line comment that describes it, with no full stop, "
            "such as -- Add the tags table"
        )
    for statement in statements(sql):
        rule = _broken_rule(statement)
        if rule is not None:
            raise ValueError(f"{name} has a statement it may not: {rule}: {statement[:60]}")
    return SchemaMigration(int(matched.group(1)), name, described.group(1).strip(), sql)


def check_versions(migrations: Iterable[SchemaMigration], current: int) -> None:
    """Raise ValueError unless the migrations produce versions 2 to `current`, in order, with
    no gap and no repeat."""
    found = [each.version for each in migrations]
    expected = list(range(2, current + 1))
    if found != expected:
        raise ValueError(
            f"the ledger's migrations produce versions {found}, but they must produce "
            f"{expected}: one file for each version after 1, up to SCHEMA_VERSION, {current}"
        )


def load_migrations(folder: Traversable, current: int) -> tuple[SchemaMigration, ...]:
    """Every migration in `folder`, in order, checked. Raises ValueError on any broken rule."""
    found: list[SchemaMigration] = []
    for entry in folder.iterdir():
        if entry.name in OTHER_FILES or entry.name == "__pycache__":
            continue
        if not entry.is_file():
            raise ValueError(f"{entry.name} is a folder: migrations are files")
        found.append(read_migration(entry.name, entry.read_text(encoding="utf-8")))
    found.sort(key=lambda each: (each.version, each.file))
    check_versions(found, current)
    return tuple(found)
