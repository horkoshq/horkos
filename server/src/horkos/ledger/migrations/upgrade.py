"""Upgrading a ledger: a checked backup first, then each pending migration.

The store runs this when opened with migrate="auto", which is how horkos ledger migrate runs it,
and how the room server will open its ledger (P1.1-1).
"""

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from horkos.ledger import layout
from horkos.ledger.backup import backup_ledger
from horkos.ledger.migrations import migrate_schema
from horkos.ledger.migrations.registry import SchemaMigration
from horkos.ledger.migrations.runner import MigrationError


@dataclass(frozen=True, slots=True)
class Migrated:
    """What opening a ledger with migrate="auto" did: from which version to which, the backup
    made first, and the steps run."""

    from_version: int
    to_version: int
    backup: Path
    steps: tuple[SchemaMigration, ...]


def upgrade_ledger(path: Path, connection: sqlite3.Connection, from_version: int) -> Migrated:
    """Back up the ledger at `path`, then migrate it on `connection`, its writer.

    Raises LedgerError when the backup fails, before anything changes, and MigrationError,
    whose fix names the backup, when a step fails.
    """
    backup = backup_ledger(path, from_version)
    try:
        steps = migrate_schema(connection)
    except MigrationError as failed:
        failed.backup = backup
        failed.fix = (
            f"the backup made first is {backup}. Report the error at "
            "https://github.com/horkoshq/horkos/issues/new/choose, with this output: a migration "
            "that fails is a bug in Horkos."
        )
        raise
    return Migrated(from_version, layout.SCHEMA_VERSION, backup, steps)
