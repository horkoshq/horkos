"""Stats: how many events a ledger holds, when, and of which types, with its size and versions.

Counting reads the indexes only, never the events' payloads. Every number comes from one read
transaction, so they agree with each other.
"""

import sqlite3
from dataclasses import dataclass
from pathlib import Path

COUNT = "SELECT count(*) FROM events"  # the smallest index, covering
# min() and max() of an indexed column each read one entry of events_by_time, when each is a
# query of its own.
TIMES = "SELECT (SELECT min(time) FROM events), (SELECT max(time) FROM events)"
# Count per type from events_by_type alone, then read the first and last event of each by seq.
TYPES = """
SELECT counted.type, counted.count, first_event.time, last_event.time
FROM (
    SELECT type, count(*) AS count, min(seq) AS first_seq, max(seq) AS last_seq
    FROM events
    GROUP BY type
) AS counted
JOIN events AS first_event ON first_event.seq = counted.first_seq
JOIN events AS last_event ON last_event.seq = counted.last_seq
ORDER BY counted.count DESC, counted.type
"""


@dataclass(frozen=True, slots=True)
class TypeCount:
    """One type of event: how many, and when the first and the last were recorded."""

    type: str
    count: int
    first_time: int
    last_time: int


@dataclass(frozen=True, slots=True)
class Stats:
    """A ledger's numbers. Times are microseconds since the epoch, None when it's empty."""

    count: int
    first_time: int | None
    last_time: int | None
    types: tuple[TypeCount, ...]
    """Most events first."""
    file_size: int
    """The database file's size in bytes, not counting its WAL file."""
    user_version: int
    sqlite_version: str


def read_stats(connection: sqlite3.Connection, path: Path, version: int) -> Stats:
    """The stats of the ledger open on `connection`, in one read transaction."""
    connection.execute("BEGIN")
    try:
        count: tuple[int] = connection.execute(COUNT).fetchone()
        times: tuple[int | None, int | None] = connection.execute(TIMES).fetchone()
        types: list[tuple[str, int, int, int]] = connection.execute(TYPES).fetchall()
    finally:
        connection.execute("COMMIT")
    return Stats(
        count=count[0],
        first_time=times[0],
        last_time=times[1],
        types=tuple(TypeCount(*row) for row in types),
        file_size=path.stat().st_size,
        user_version=version,
        sqlite_version=sqlite3.sqlite_version,
    )
