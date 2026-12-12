"""The ledger: the append-only record of everything that happens in a room, in SQLite.

Every ask, queue move, verdict, GO, hold and config change is an event, appended and never
changed. A room's state is rebuilt by replaying them. LedgerStore appends; LedgerReader reads
without ever writing, while the server writes. See docs/adr/0005-sqlite-event-store.md and
docs/reference/ledger.md. Import from this package, never from its modules.
"""

from horkos.ledger.errors import LedgerError
from horkos.ledger.events import JsonData, NewEvent, StoredEvent, iso_time
from horkos.ledger.export import export_jsonl
from horkos.ledger.filters import EventFilter
from horkos.ledger.query import MAX_PAGE, LedgerReader, Page
from horkos.ledger.replay import fold, iter_events, upcast
from horkos.ledger.stats import Stats, TypeCount
from horkos.ledger.store import Clock, LedgerStore, system_clock
from horkos.ledger.transaction import Transaction

__all__ = [
    "MAX_PAGE",
    "Clock",
    "EventFilter",
    "JsonData",
    "LedgerError",
    "LedgerReader",
    "LedgerStore",
    "NewEvent",
    "Page",
    "Stats",
    "StoredEvent",
    "Transaction",
    "TypeCount",
    "export_jsonl",
    "fold",
    "iso_time",
    "iter_events",
    "system_clock",
    "upcast",
]
