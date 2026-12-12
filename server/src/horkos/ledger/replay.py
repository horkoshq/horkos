"""Replay: every event in seq order, to rebuild a state from the ledger.

Events are read in batches with fetchmany, so only one batch is in memory at a time, however
long the ledger is. One replay reads one snapshot: events appended while it runs come after it.
"""

from collections.abc import Callable, Generator

from horkos.ledger.events import Row, StoredEvent, from_row
from horkos.ledger.query import LedgerReader
from horkos.ledger.store import LedgerStore

BATCH = 1000


def upcast(event: StoredEvent) -> StoredEvent:
    """The event as its type's current version reads it.

    Every event is at version 1 today, so it comes back as it is. Upcasting older versions, by
    type, comes with P0.8-2: it goes here, so every replay gets it.
    """
    return event


def iter_events(
    source: LedgerReader | LedgerStore, after_seq: int = 0, batch: int = BATCH
) -> Generator[StoredEvent]:
    """Every event after `after_seq`, in seq order, upcast. Close it to stop early."""
    reader = source.reader if isinstance(source, LedgerStore) else source
    cursor = reader.scan(after_seq)
    try:
        while rows := cursor.fetchmany(batch):
            batch_rows: list[Row] = rows
            for row in batch_rows:
                yield upcast(from_row(row))
    finally:
        cursor.close()


def fold[S](
    source: LedgerReader | LedgerStore,
    initial: S,
    apply: Callable[[S, StoredEvent], S],
    after_seq: int = 0,
) -> S:
    """Rebuild a state: start from `initial` and apply each event after `after_seq` in order."""
    state = initial
    for event in iter_events(source, after_seq):
        state = apply(state, event)
    return state
