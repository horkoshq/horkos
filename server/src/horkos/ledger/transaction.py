"""Transaction: the appends and numbers of one write transaction, all kept or none.

Every write the store makes runs in one of these. The store opens it with BEGIN IMMEDIATE, so it
holds the write lock from the start, and commits it, or rolls it back on any error.

Idempotency: an event whose key is stored already is not written again. When its stream, type,
actor, version and payload match the stored event, that event is returned; when they differ,
LedgerError says the key was used for a different event. So a retry after a crash or a timeout
is safe.
"""

import json
import sqlite3
from dataclasses import replace

from horkos.ledger.errors import LedgerError
from horkos.ledger.events import NewEvent, Row, StoredEvent, check_name, from_row

INSERT_EVENT = (
    "INSERT INTO events (time, stream, type, version, actor, payload, key) "
    "VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING seq"
)
FIND_KEY = (  # events_by_key
    "SELECT seq, time, stream, type, version, actor, payload, key FROM events WHERE key = ?"
)
ADVANCE_SEQUENCE = "UPDATE sequences SET last = last + 1 WHERE name = ? RETURNING last"
START_SEQUENCE = "INSERT INTO sequences (name, last) VALUES (?, 1) RETURNING last"


class Transaction:
    """One write transaction. Use it only inside the `with` block that made it."""

    def __init__(self, connection: sqlite3.Connection, time: int) -> None:
        self._connection = connection
        self.time = time
        """When this transaction's events are recorded, in microseconds: one time for all."""
        self.open = True

    def _execute(self, sql: str, parameters: tuple[object, ...]) -> sqlite3.Cursor:
        if not self.open:
            raise LedgerError(
                "This transaction has ended.",
                "open a new one with transaction().",
                code="ledger.bad-write",
            )
        try:
            return self._connection.execute(sql, parameters)
        except sqlite3.IntegrityError as error:
            raise LedgerError(
                f"The ledger refused the write: {error}.", code="ledger.bad-write"
            ) from error

    def _find(self, key: str | None) -> Row | None:
        """The stored event with `key`, as a row, if there's one."""
        return self._execute(FIND_KEY, (key,)).fetchone() if key is not None else None

    def _same(self, row: Row, event: NewEvent) -> StoredEvent:
        """The stored event in `row`, when `event` is the same; LedgerError when it isn't."""
        if row[2:7] != (event.stream, event.type, event.version, event.actor, event.encoded):
            raise LedgerError(
                f"The key {event.key} was used for a different event, seq {row[0]}.",
                "give each new event its own key, and reuse a key only to retry the same event.",
                code="ledger.bad-write",
            )
        return from_row(row)

    def append(self, event: NewEvent) -> StoredEvent:
        """Append `event`, or return the stored event with its key."""
        row = self._find(event.key)
        if row is not None:
            return self._same(row, event)
        values = (self.time, event.stream, event.type, event.version, event.actor)
        inserted = self._execute(INSERT_EVENT, (*values, event.encoded, event.key))
        seq: tuple[int] = inserted.fetchone()
        payload = json.loads(event.encoded)
        return StoredEvent(seq[0], self.time, *values[1:], payload=payload, key=event.key)

    def append_many(self, events: list[NewEvent]) -> list[StoredEvent]:
        """Append each event in order. A key seen earlier in the batch returns that event."""
        return [self.append(event) for event in events]

    def next_number(self, name: str) -> int:
        """Advance the sequence called `name` and return its new number: 1 the first time."""
        check_name("sequence name", name)
        advanced: tuple[int] | None = self._execute(ADVANCE_SEQUENCE, (name,)).fetchone()
        row: tuple[int] = advanced or self._execute(START_SEQUENCE, (name,)).fetchone()
        return row[0]

    def append_numbered(
        self, name: str, event: NewEvent, field: str = "number"
    ) -> tuple[StoredEvent, int]:
        """Give `event` the next number of sequence `name`, in its payload's `field`, and append
        it. Returns the event and its number.

        When `event` has a key that is stored already, nothing advances: the stored event and the
        number it recorded come back, so a retry never uses up a number.
        """
        if field in event.payload:
            raise LedgerError(
                f"The payload has a {field} already: the sequence sets it.", code="ledger.bad-write"
            )
        row = self._find(event.key)
        if row is not None:
            recorded = json.loads(row[6]).get(field)
            retried = replace(event, payload={**event.payload, field: recorded})
            stored = self._same(row, retried)
            if not isinstance(recorded, int):  # The same event, but its number isn't one.
                raise LedgerError(
                    f"The event with key {event.key} has no whole {field}.", code="ledger.bad-write"
                )
            return stored, recorded
        number = self.next_number(name)
        return self.append(replace(event, payload={**event.payload, field: number})), number
