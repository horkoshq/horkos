"""The ledger: the append-only record of everything that happens in a room, in SQLite.

Every ask, queue move, verdict, GO, hold and config change is an event, appended and never
changed. A room's state is rebuilt by replaying them. LedgerStore appends; LedgerReader reads
without ever writing, while the server writes. See docs/adr/0005-sqlite-event-store.md and
docs/reference/ledger.md. Import from this package, never from its modules.
"""

from horkos.ledger.backup import backup_ledger
from horkos.ledger.errors import LedgerError
from horkos.ledger.events import JsonData, NewEvent, StoredEvent, iso_time
from horkos.ledger.export import export_jsonl
from horkos.ledger.filters import EventFilter
from horkos.ledger.integrity import Finding, full_check, quick_check
from horkos.ledger.layout import SCHEMA_VERSION
from horkos.ledger.migrations import (
    SCHEMA_MIGRATIONS,
    MigrationError,
    SchemaMigration,
    migrate_schema,
    plan_schema,
)
from horkos.ledger.migrations.upgrade import Migrated
from horkos.ledger.query import MAX_PAGE, LedgerReader, Page
from horkos.ledger.replay import fold, iter_events, upcast
from horkos.ledger.stats import Stats, TypeCount
from horkos.ledger.store import Clock, LedgerStore, Migrate, system_clock
from horkos.ledger.transaction import Transaction
from horkos.ledger.upcasters import UPCASTERS
from horkos.ledger.upcasting import Payload, Upcaster, Upcasters, upcast_event

__all__ = [
    "MAX_PAGE",
    "SCHEMA_MIGRATIONS",
    "SCHEMA_VERSION",
    "UPCASTERS",
    "Clock",
    "EventFilter",
    "Finding",
    "JsonData",
    "LedgerError",
    "LedgerReader",
    "LedgerStore",
    "Migrate",
    "Migrated",
    "MigrationError",
    "NewEvent",
    "Page",
    "Payload",
    "SchemaMigration",
    "Stats",
    "StoredEvent",
    "Transaction",
    "TypeCount",
    "Upcaster",
    "Upcasters",
    "backup_ledger",
    "export_jsonl",
    "fold",
    "full_check",
    "iso_time",
    "iter_events",
    "migrate_schema",
    "plan_schema",
    "quick_check",
    "system_clock",
    "upcast",
    "upcast_event",
]
