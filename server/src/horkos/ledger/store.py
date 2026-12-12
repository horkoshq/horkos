"""LedgerStore: the ledger's one writer, which appends events and never changes them.

One store object is one writer: its appends take a lock, so threads that share it write one
transaction at a time. Two processes must not write to the same file; the state folder's lock
that keeps them apart comes with P1.1-2. Reads go through a read-only connection of their own,
so they never wait for a write.
"""

import sqlite3
import threading
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Self

from horkos.ledger.connect import close_writer, open_writer
from horkos.ledger.errors import LedgerError
from horkos.ledger.events import NewEvent, StoredEvent
from horkos.ledger.filters import EventFilter
from horkos.ledger.layout import apply_schema, check_schema
from horkos.ledger.query import LedgerReader, Page
from horkos.ledger.stats import Stats
from horkos.ledger.transaction import Transaction

type Clock = Callable[[], int]
"""Returns the time now, in microseconds since 1970-01-01, UTC."""

LAST_TIME = "SELECT max(time) FROM events"  # one entry of events_by_time


def system_clock() -> int:
    """The system's clock, in microseconds since the epoch."""
    return time.time_ns() // 1000


class LedgerStore:
    """Appends to one ledger file. Open it with LedgerStore.create(path) or .open(path)."""

    def __init__(self, path: Path, writer: sqlite3.Connection, clock: Clock) -> None:
        self.path = path
        self._writer = writer
        self._clock = clock
        self._lock = threading.RLock()
        self.reader = LedgerReader.open(path)
        """A read-only connection to the same file."""

    @classmethod
    def create(cls, path: Path, *, clock: Clock = system_clock) -> Self:
        """Create the ledger at `path`, or open it if it's there already."""
        writer = open_writer(path, create=True)
        return cls._ready(path, writer, clock, apply_schema)

    @classmethod
    def open(cls, path: Path, *, clock: Clock = system_clock) -> Self:
        """Open the ledger at `path`. Raises LedgerError when there is none, or it isn't one."""
        if not path.is_file():
            raise LedgerError(f"There's no ledger at {path}.", "check the path to the ledger file.")
        writer = open_writer(path, create=False)
        return cls._ready(path, writer, clock, check_schema)

    @classmethod
    def _ready(
        cls,
        path: Path,
        writer: sqlite3.Connection,
        clock: Clock,
        prepare: Callable[[sqlite3.Connection, Path], None],
    ) -> Self:
        try:
            prepare(writer, path)
            return cls(path, writer, clock)
        except BaseException:
            writer.close()
            raise

    def close(self) -> None:
        """Close the reader and the writer. PRAGMA optimize runs first."""
        with self._lock:
            self.reader.close()
            close_writer(self._writer)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Generator[Transaction]:
        """One write transaction: every append and number in it is kept, or none is.

        Inside it, `next_number` and `append_numbered` give out ids, and `append` writes.
        An error, or an exception out of the block, rolls it all back.
        """
        with self._lock:
            if self._writer.in_transaction:
                raise LedgerError(
                    "A transaction is open on this store already.",
                    "append through the open transaction instead.",
                )
            self._writer.execute("BEGIN IMMEDIATE")
            work: Transaction | None = None
            try:
                # Times never go back: when the clock steps back, events keep the last time.
                last: tuple[int | None] = self._writer.execute(LAST_TIME).fetchone()
                work = Transaction(self._writer, max(self._clock(), last[0] or 0))
                yield work
                self._writer.execute("COMMIT")
            except BaseException:
                if self._writer.in_transaction:
                    self._writer.execute("ROLLBACK")
                raise
            finally:
                if work is not None:
                    work.open = False

    def append(self, event: NewEvent) -> StoredEvent:
        """Append one event in a transaction of its own. See Transaction.append."""
        with self.transaction() as work:
            return work.append(event)

    def append_many(self, events: list[NewEvent]) -> list[StoredEvent]:
        """Append every event in one transaction: all of them are kept, or none."""
        with self.transaction() as work:
            return work.append_many(events)

    def next_number(self, name: str) -> int:
        """Advance the sequence called `name`, in a transaction of its own."""
        with self.transaction() as work:
            return work.next_number(name)

    def get(self, seq: int) -> StoredEvent | None:
        return self.reader.get(seq)

    def page(
        self, where: EventFilter | None = None, limit: int = 50, newest_first: bool = True
    ) -> Page:
        return self.reader.page(where, limit, newest_first)

    def stats(self) -> Stats:
        return self.reader.stats()
