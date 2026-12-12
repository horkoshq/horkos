"""Replay: every event in seq order, at its type's latest version, to rebuild a state.

Events are read in batches with fetchmany, so only one batch is in memory at a time, however
long the ledger is. One replay reads one snapshot: events appended while it runs come after it.
Each event is upcast as it's read; the ledger itself never changes.
"""

import sqlite3
from collections.abc import Callable, Generator

from horkos.ledger import upcasters as shipped
from horkos.ledger.events import Row, StoredEvent, from_row
from horkos.ledger.integrity import read_error
from horkos.ledger.query import LedgerReader
from horkos.ledger.store import LedgerStore
from horkos.ledger.upcasting import Upcasters, upcast_event

BATCH = 1000


def upcast(event: StoredEvent, upcasters: Upcasters | None = None) -> StoredEvent:
    """The event as its type's latest version reads it, through `upcasters`, or the ones
    Horkos ships. Raises LedgerError for a version newer than they know."""
    return upcast_event(event, shipped.SHIPPED if upcasters is None else upcasters)


def iter_events(
    source: LedgerReader | LedgerStore,
    after_seq: int = 0,
    batch: int = BATCH,
    upcasters: Upcasters | None = None,
) -> Generator[StoredEvent]:
    """Every event after `after_seq`, in seq order, upcast. Close it to stop early."""
    reader = source.reader if isinstance(source, LedgerStore) else source
    known = shipped.SHIPPED if upcasters is None else upcasters
    cursor = reader.scan(after_seq)
    try:
        while rows := _fetch(cursor, reader, batch):
            for row in rows:
                yield upcast_event(from_row(row), known)
    finally:
        cursor.close()


def _fetch(cursor: sqlite3.Cursor, reader: LedgerReader, batch: int) -> list[Row]:
    """The next batch of rows. Raises LedgerError, DamagedError when SQLite finds damage."""
    try:
        rows: list[Row] = cursor.fetchmany(batch)
    except sqlite3.DatabaseError as error:
        raise read_error(reader.path, error) from error
    return rows


def fold[S](
    source: LedgerReader | LedgerStore,
    initial: S,
    apply: Callable[[S, StoredEvent], S],
    after_seq: int = 0,
    upcasters: Upcasters | None = None,
) -> S:
    """Rebuild a state: start from `initial` and apply each event after `after_seq` in order,
    upcast."""
    state = initial
    for event in iter_events(source, after_seq, upcasters=upcasters):
        state = apply(state, event)
    return state
