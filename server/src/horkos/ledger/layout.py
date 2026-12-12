"""The ledger's schema on disk: applying schema.sql to a new file, and checking an existing one.

`PRAGMA user_version` holds the schema's version. A file with a newer one was written by a newer
Horkos, and is refused. Migrating an older one comes with P0.8-2.
"""

import sqlite3
from importlib.resources import files
from pathlib import Path

from horkos.ledger.errors import LedgerError

SCHEMA_VERSION = 1
"""The version schema.sql stamps with PRAGMA user_version."""

USER_VERSION = "PRAGMA user_version"
HAS_EVENTS = "SELECT count(*) FROM sqlite_schema WHERE type = 'table' AND name = 'events'"
HAS_ANYTHING = "SELECT count(*) FROM sqlite_schema"


def schema_text() -> str:
    """schema.sql, as shipped in the package."""
    return files("horkos.ledger").joinpath("schema.sql").read_text(encoding="utf-8")


def user_version(connection: sqlite3.Connection) -> int:
    row: tuple[int] = connection.execute(USER_VERSION).fetchone()
    return row[0]


def check_schema(connection: sqlite3.Connection, path: Path) -> None:
    """Raise LedgerError unless `path` is a ledger this version of Horkos reads."""
    try:
        version = user_version(connection)
        tables: tuple[int] = connection.execute(HAS_EVENTS).fetchone()
    except sqlite3.DatabaseError as error:
        raise LedgerError(f"{path} isn't a ledger: {error}.", "check the path.") from error
    if version > SCHEMA_VERSION:
        raise LedgerError(
            f"{path} is a ledger of schema version {version}, written by a newer Horkos. "
            f"This one reads version {SCHEMA_VERSION}.",
            "update Horkos, then try again.",
        )
    if version < 1 or not tables[0]:
        raise LedgerError(
            f"{path} isn't a ledger: it's an SQLite file without the ledger's tables.",
            "check the path.",
        )


def apply_schema(connection: sqlite3.Connection, path: Path) -> None:
    """Create the ledger's tables in an empty file, or check the file holds a ledger already.

    Runs in one write transaction, so two processes creating the same file can't both apply it.
    """
    connection.execute("BEGIN IMMEDIATE")
    try:
        empty: tuple[int] = connection.execute(HAS_ANYTHING).fetchone()
        if not empty[0] and user_version(connection) == 0:
            # executescript runs every statement of schema.sql inside this transaction.
            connection.executescript(schema_text())
        check_schema(connection, path)
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")
