"""LedgerStore: the ledger's one writer, which appends events and never changes them.

One store object is one writer: its appends take a lock, so threads that share it write one
transaction at a time. Two processes must not write to the same file: whoever opens a store
holds the state folder's lock first (horkos.state), as the room server and horkos ledger migrate
do. Reads go through a read-only connection of their own, so they never wait for a write.

Opening a ledger to write quick-checks it first, and refuses a damaged one before anything
writes to it. A ledger of an older schema is refused, or, with migrate="auto", backed up and
migrated: the room server opens its ledger with "auto" (P1.1-1), and each CLI command that
writes decides for itself. A ledger of a newer schema is always refused.
"""

import sqlite3
import threading
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal, Self

from horkos.ledger import layout
from horkos.ledger.connect import close_writer, open_writer
from horkos.ledger.errors import LedgerError
from horkos.ledger.events import NewEvent, StoredEvent
from horkos.ledger.filters import EventFilter
from horkos.ledger.integrity import quick_check
from horkos.ledger.migrations.upgrade import Migrated, upgrade_ledger
from horkos.ledger.query import LedgerReader, Page
from horkos.ledger.stats import Stats
from horkos.ledger.transaction import Transaction

type Clock = Callable[[], int]
"""Returns the time now, in microseconds since 1970-01-01, UTC."""

LAST_TIME = "SELECT max(time) FROM events"  # one entry of events_by_time

type Migrate = Literal["refuse", "auto"]
"""What opening does with a ledger of an older schema: refuse it, or back it up and migrate it."""


def system_clock() -> int:
    """The system's clock, in microseconds since the epoch."""
    return time.time_ns() // 1000


class LedgerStore:
    """Appends to one ledger file. Open it with LedgerStore.create(path) or .open(path)."""

    def __init__(
        self, path: Path, writer: sqlite3.Connection, clock: Clock, migrated: Migrated | None
    ) -> None:
        self.path = path
        self._writer = writer
        self._clock = clock
        self._lock = threading.RLock()
        self.migrated = migrated
        """What opening with migrate="auto" did, or None when the ledger was up to date."""
        self.reader = LedgerReader.open(path)
        """A read-only connection to the same file."""
        self.closed = False
        """Whether close() has run: the room server's health check reads it."""

    @classmethod
    def create(
        cls, path: Path, *, migrate: Migrate = "refuse", clock: Clock = system_clock
    ) -> Self:
        """Create the ledger at `path`, or open it as `open` does if it's there already."""
        writer = open_writer(path, create=True, check=quick_check)
        return cls._ready(path, writer, clock, migrate, create=True)

    @classmethod
    def open(cls, path: Path, *, migrate: Migrate = "refuse", clock: Clock = system_clock) -> Self:
        """Open the ledger at `path`. Raises LedgerError when there is none, it isn't one, it's
        damaged, or its schema is newer, or older and `migrate` is "refuse"."""
        if not path.is_file():
            raise LedgerError(
                f"There's no ledger at {path}.",
                "check the path to the ledger file.",
                code="ledger.missing",
            )
        writer = open_writer(path, create=False, check=quick_check)
        return cls._ready(path, writer, clock, migrate, create=False)

    @classmethod
    def _ready(
        cls, path: Path, writer: sqlite3.Connection, clock: Clock, migrate: Migrate, *, create: bool
    ) -> Self:
        try:
            if create:
                layout.apply_schema(writer, path)
            version = layout.ledger_version(writer, path)
            if version > layout.SCHEMA_VERSION:
                raise layout.newer_error(path, version)
            migrated = None
            if version < layout.SCHEMA_VERSION:
                if migrate != "auto":
                    raise layout.older_error(path, version, reader=False)
                migrated = upgrade_ledger(path, writer, version)
            return cls(path, writer, clock, migrated)
        except BaseException:
            writer.close()
            raise

    def close(self) -> None:
        """Close the reader and the writer. PRAGMA optimize runs first."""
        with self._lock:
            self.reader.close()
            close_writer(self._writer)
            self.closed = True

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
                    code="ledger.bad-write",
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
