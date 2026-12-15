"""LedgerReader: reading a ledger without ever writing to it, while the server writes.

A reader opens the file read-only, with query_only on, so it can't write and never takes the
write lock. In WAL mode a reader sees the ledger as of its last commit and never waits for the
writer. Pages are found by seq, never by OFFSET: the next page starts after the last seq shown,
so an event appended meanwhile can't shift a page, and no page is skipped or repeated.

A reader may be shared between threads: Python's sqlite3 connections are serialized
(sqlite3.threadsafety is 3), and nothing here keeps state between calls.
"""

import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import Concatenate, Self

from horkos.ledger.connect import open_reader
from horkos.ledger.errors import LedgerError
from horkos.ledger.events import Row, StoredEvent, from_row
from horkos.ledger.filters import LAST_SEQ, EventFilter, keys_sql
from horkos.ledger.integrity import read_error
from horkos.ledger.layout import check_schema, user_version
from horkos.ledger.salvage import one_by_one
from horkos.ledger.stats import Stats, read_stats

MAX_PAGE = 1000
# A page: the seqs the filter's query finds in an index, then each event by seq. {keys} is the
# query from keys_sql, itself made of constants.
PAGE_NEWEST = (
    "SELECT seq, time, stream, type, version, actor, payload, key FROM events "
    "WHERE seq IN ({keys}) ORDER BY seq DESC"
)
PAGE_OLDEST = (
    "SELECT seq, time, stream, type, version, actor, payload, key FROM events "
    "WHERE seq IN ({keys}) ORDER BY seq"
)
GET_EVENT = "SELECT seq, time, stream, type, version, actor, payload, key FROM events WHERE seq = ?"
KEY_EVENT = (  # events_by_key, the partial unique index on key
    "SELECT seq, time, stream, type, version, actor, payload, key FROM events WHERE key = ?"
)
LAST_EVENT_SEQ = "SELECT max(seq) FROM events"  # the rowid: the last entry of the table
# The first seq at or after a time. Times never go back as seq goes up, so this is where a time
# range starts or stops in seq. Reads only events_by_time.
FIRST_SEQ_FROM = "SELECT seq FROM events WHERE time >= ? ORDER BY time, seq LIMIT 1"
EVENTS_AFTER = (  # the rowid
    "SELECT seq, time, stream, type, version, actor, payload, key FROM events "
    "WHERE seq > ? ORDER BY seq"
)


def reading[**P, R](
    method: Callable[Concatenate["LedgerReader", P], R],
) -> Callable[Concatenate["LedgerReader", P], R]:
    """Raise LedgerError, with its fix, for an error from SQLite: DamagedError when it finds
    the file damaged."""

    @wraps(method)
    def read(self: "LedgerReader", *args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return method(self, *args, **kwargs)
        except sqlite3.DatabaseError as error:
            raise read_error(self.path, error) from error

    return read


@dataclass(frozen=True, slots=True)
class Page:
    """A page of events, and the cursor for the next page: None when there is no next page.

    Pass the cursor as before_seq for the next page newest first, or as after_seq oldest first.
    """

    events: tuple[StoredEvent, ...]
    cursor: int | None


class LedgerReader:
    """Read-only access to one ledger file. Open it with LedgerReader.open(path)."""

    def __init__(self, path: Path, connection: sqlite3.Connection) -> None:
        self.path = path
        self._connection = connection

    @classmethod
    def open(cls, path: Path) -> Self:
        """Open the ledger at `path` to read. Raises LedgerError when it isn't a ledger."""
        connection = open_reader(path)
        try:
            check_schema(connection, path)
        except LedgerError:
            connection.close()
            raise
        return cls(path, connection)

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @reading
    def get(self, seq: int) -> StoredEvent | None:
        """The event numbered `seq`, or None."""
        row: Row | None = self._connection.execute(GET_EVENT, (seq,)).fetchone()
        return from_row(row) if row is not None else None

    @reading
    def find_key(self, key: str) -> StoredEvent | None:
        """The event stored with `key`, or None: one lookup in the key index, which holds only
        events that have a key. A writer's retry check reads it, such as a message post's
        Idempotency-Key (horkos.threads)."""
        row: Row | None = self._connection.execute(KEY_EVENT, (key,)).fetchone()
        return from_row(row) if row is not None else None

    @reading
    def last_seq(self) -> int:
        """The seq of the last event, or 0 when the ledger is empty."""
        row: tuple[int | None] = self._connection.execute(LAST_EVENT_SEQ).fetchone()
        return row[0] or 0

    def _first_seq_from(self, time: int) -> int | None:
        row: tuple[int] | None = self._connection.execute(FIRST_SEQ_FROM, (time,)).fetchone()
        return row[0] if row is not None else None

    def seq_bounds(self, where: EventFilter) -> tuple[int, int]:
        """The exclusive seq bounds of `where`, its times included."""
        after = where.after_seq if where.after_seq is not None else 0
        before = where.before_seq if where.before_seq is not None else LAST_SEQ
        if where.since is not None:
            first = self._first_seq_from(where.since)
            after = max(after, first - 1) if first is not None else LAST_SEQ
        if where.until is not None:
            stop = self._first_seq_from(where.until)
            before = min(before, stop) if stop is not None else before
        return after, before

    @reading
    def page(
        self, where: EventFilter | None = None, limit: int = 50, newest_first: bool = True
    ) -> Page:
        """Up to `limit` events that `where` matches, newest or oldest first."""
        if not 1 <= limit <= MAX_PAGE:
            raise LedgerError(
                f"A page holds 1 to {MAX_PAGE} events, not {limit}.", code="ledger.bad-write"
            )
        where = where or EventFilter()
        after, before = self.seq_bounds(where)
        if after >= before - 1:
            return Page((), None)
        keys, parameters = keys_sql(where, after, before, newest_first)
        # One statement: the seqs from the index, then each row by seq, in one snapshot.
        sql = (PAGE_NEWEST if newest_first else PAGE_OLDEST).format(keys=keys)
        rows: list[Row] = self._connection.execute(sql, (*parameters, limit + 1)).fetchall()
        events = tuple(from_row(row) for row in rows[:limit])
        return Page(events, events[-1].seq if len(rows) > limit else None)

    @reading
    def stats(self) -> Stats:
        """How many events, when, of which types, and the file's size and versions."""
        return read_stats(self._connection, self.path, user_version(self._connection))

    @reading
    def scan(self, after_seq: int = 0) -> sqlite3.Cursor:
        """A cursor over every event after `after_seq`, in seq order, for fetchmany. It reads
        one snapshot of the ledger until it is closed or runs out."""
        return self._connection.execute(EVENTS_AFTER, (after_seq,))

    def salvage(self, after_seq: int, last_seq: int) -> Iterator[StoredEvent | int]:
        """Each event after `after_seq` up to `last_seq`, read one at a time from a damaged
        ledger, or its seq when it can't be read. See horkos.ledger.salvage."""
        return one_by_one(self._connection, after_seq, last_seq)
