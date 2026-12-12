"""Schema migrations: the numbered SQL files that bring an older ledger up to SCHEMA_VERSION.

schema.sql is always the current schema, and makes a new ledger in one step. A ledger made by
an older Horkos is migrated by each file in sql/ after its version, one transaction each, after
a checked backup. The store does it when opened with migrate="auto", and horkos ledger migrate
does it on request. See sql/README.md for the rules a file follows, and "Changing the ledger"
in CONTRIBUTING.md. Import from horkos.ledger.
"""

import sqlite3
from collections.abc import Sequence
from importlib.resources import files

from horkos.ledger import layout
from horkos.ledger.migrations.registry import SchemaMigration, load_migrations
from horkos.ledger.migrations.runner import MigrationError, run_steps

SCHEMA_MIGRATIONS: tuple[SchemaMigration, ...] = load_migrations(
    files("horkos.ledger.migrations").joinpath("sql"), layout.SCHEMA_VERSION
)
"""Every migration Horkos ships, in order: none yet, since version 1 is the first."""


def plan_schema(
    from_version: int, migrations: Sequence[SchemaMigration] | None = None
) -> tuple[SchemaMigration, ...]:
    """The steps that take a ledger of `from_version` to SCHEMA_VERSION, in order."""
    known = SCHEMA_MIGRATIONS if migrations is None else migrations
    return tuple(step for step in known if step.version > from_version)


def migrate_schema(
    connection: sqlite3.Connection, migrations: Sequence[SchemaMigration] | None = None
) -> tuple[SchemaMigration, ...]:
    """Run every step after the version of the ledger open on `connection`, its writer. Returns
    the steps run. Raises MigrationError when one fails: the steps before it stay done."""
    return run_steps(connection, plan_schema(layout.user_version(connection), migrations))


__all__ = [
    "SCHEMA_MIGRATIONS",
    "MigrationError",
    "SchemaMigration",
    "load_migrations",
    "migrate_schema",
    "plan_schema",
]
