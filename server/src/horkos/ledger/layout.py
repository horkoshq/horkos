"""The ledger's schema on disk: applying schema.sql to a new file, and reading an existing one's
version.

`PRAGMA user_version` holds the schema's version, in the database header. schema.sql is always
the current schema, so a new ledger is made in one step; an older one is brought up to date by
the numbered files in migrations/sql/. A file with a newer version was written by a newer
Horkos, and is refused.
"""

import sqlite3
from importlib.resources import files
from pathlib import Path

from horkos.backup_names import newest_backup
from horkos.ledger.errors import LedgerError

SCHEMA_VERSION = 1
"""The version schema.sql stamps with PRAGMA user_version: the one this Horkos reads and writes.
Bump it with each new file in migrations/sql/. See "Changing the ledger" in CONTRIBUTING.md."""

USER_VERSION = "PRAGMA user_version"
HAS_EVENTS = "SELECT count(*) FROM sqlite_schema WHERE type = 'table' AND name = 'events'"
HAS_ANYTHING = "SELECT count(*) FROM sqlite_schema"

MIGRATE_FIX = "run horkos ledger migrate, which backs it up first."
SERVER_MIGRATES = "Once the room server writes the ledger, it does the same when it starts."


def schema_text() -> str:
    """schema.sql, as shipped in the package."""
    return files("horkos.ledger").joinpath("schema.sql").read_text(encoding="utf-8")


def user_version(connection: sqlite3.Connection) -> int:
    row: tuple[int] = connection.execute(USER_VERSION).fetchone()
    return row[0]


def ledger_version(connection: sqlite3.Connection, path: Path) -> int:
    """The schema version of the ledger at `path`, of any version. Raises LedgerError when the
    file isn't a ledger."""
    try:
        version = user_version(connection)
        tables: tuple[int] = connection.execute(HAS_EVENTS).fetchone()
    except sqlite3.DatabaseError as error:
        raise LedgerError(
            f"{path} isn't a ledger: {error}.", "check the path.", code="ledger.not-a-ledger"
        ) from error
    if version < 1 or not tables[0]:
        raise LedgerError(
            f"{path} isn't a ledger: it's an SQLite file without the ledger's tables.",
            "check the path.",
            code="ledger.not-a-ledger",
        )
    return version


def newer_error(path: Path, version: int) -> LedgerError:
    """The refusal of a ledger written by a newer Horkos, naming the backup it made, if any."""
    backup = newest_backup(path)
    return LedgerError(
        f"This ledger is version {version}, from a newer Horkos: {path}. This one reads "
        f"version {SCHEMA_VERSION}.",
        f"update Horkos, or restore the backup it made: {backup}."
        if backup is not None
        else f"update Horkos to a version that reads ledger version {version}.",
        code="ledger.newer-version",
    )


def older_error(path: Path, version: int, *, reader: bool) -> LedgerError:
    """The refusal of an older ledger. A reader's fix adds that the server migrates it too."""
    return LedgerError(
        f"This ledger is version {version}, and this Horkos reads version {SCHEMA_VERSION}: "
        f"{path}.",
        f"{MIGRATE_FIX} {SERVER_MIGRATES}" if reader else MIGRATE_FIX,
        code="ledger.older-version",
    )


def check_schema(connection: sqlite3.Connection, path: Path) -> None:
    """Raise LedgerError unless `path` is a ledger of this Horkos's version. For readers, which
    never migrate."""
    version = ledger_version(connection, path)
    if version > SCHEMA_VERSION:
        raise newer_error(path, version)
    if version < SCHEMA_VERSION:
        raise older_error(path, version, reader=True)


def apply_schema(connection: sqlite3.Connection, path: Path) -> None:
    """Create the ledger's tables in an empty file, or check the file holds a ledger already,
    of any version: the store decides what to do with an older or a newer one.

    Runs in one write transaction, so two processes creating the same file can't both apply it.
    """
    connection.execute("BEGIN IMMEDIATE")
    try:
        empty: tuple[int] = connection.execute(HAS_ANYTHING).fetchone()
        if not empty[0] and user_version(connection) == 0:
            # executescript runs every statement of schema.sql inside this transaction: with
            # autocommit=True, Python adds no COMMIT of its own.
            connection.executescript(schema_text())
        ledger_version(connection, path)
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")
