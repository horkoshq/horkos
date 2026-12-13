"""Running migrations: each file in a transaction of its own, which also stamps its version.

A step runs in BEGIN IMMEDIATE, so it holds the write lock from its start. Its SQL and
`PRAGMA user_version = N` run in that one transaction, and COMMIT keeps both. On any error the
step is rolled back, its DDL and its version with it, so the ledger stays at the version before
it, and the steps after it don't run. Running again continues from there.

Sources, checked 12 Dec 2026:
- https://www.sqlite.org/lang_transaction.html: BEGIN IMMEDIATE starts the write at once; CREATE
  and DROP start a write transaction like any other write. That DDL and user_version roll back
  with it is proven by this package's tests.
- https://docs.python.org/3.12/library/sqlite3.html: with autocommit=True, executescript adds no
  COMMIT of its own, so the file's statements stay inside the step's transaction.
"""

import sqlite3
from collections.abc import Iterable
from pathlib import Path

from horkos.ledger.errors import LedgerError
from horkos.ledger.migrations.registry import SchemaMigration


class MigrationError(LedgerError):
    """A step failed and was rolled back: the ledger is at `version`, as before that step."""

    code = "ledger.migration-failed"

    def __init__(self, step: SchemaMigration, version: int, error: Exception) -> None:
        super().__init__(
            f"The migration {step.file} failed: {error}. The ledger was left at version {version}.",
        )
        self.step = step
        self.version = version
        self.error = error
        self.backup: Path | None = None
        """The backup made before the first step, when there was one."""


def run_step(connection: sqlite3.Connection, step: SchemaMigration) -> None:
    """Run one step and stamp its version, all in one transaction."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        connection.executescript(step.sql)
        # A pragma takes no parameters; the version is an int from the file's name.
        connection.execute(f"PRAGMA user_version = {int(step.version)}")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")


def run_steps(
    connection: sqlite3.Connection, steps: Iterable[SchemaMigration]
) -> tuple[SchemaMigration, ...]:
    """Run each step in order. Returns the steps run. Raises MigrationError on the first that
    fails, after rolling it back."""
    done: list[SchemaMigration] = []
    for step in steps:
        try:
            run_step(connection, step)
        except sqlite3.Error as error:
            raise MigrationError(step, step.from_version, error) from error
        done.append(step)
    return tuple(done)
