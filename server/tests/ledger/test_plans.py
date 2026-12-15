"""Every query the ledger runs uses the index meant for it, and none scans the whole table where
a filter is given. EXPLAIN QUERY PLAN proves it, on the SQLite this Python runs.

SQLite's docs warn that the plan's wording can change between versions, so each check looks for
the index's name and for a full scan, not for a whole line.
Source: https://www.sqlite.org/eqp.html, checked 12 Dec 2026.
"""

import itertools
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from horkos.ledger import EventFilter, LedgerStore
from horkos.ledger.filters import LAST_SEQ, keys_sql
from horkos.ledger.query import (
    EVENTS_AFTER,
    FIRST_SEQ_FROM,
    GET_EVENT,
    KEY_EVENT,
    LAST_EVENT_SEQ,
    PAGE_NEWEST,
    PAGE_OLDEST,
)
from horkos.ledger.stats import COUNT, TIMES, TYPES
from horkos.ledger.store import LAST_TIME
from horkos.ledger.transaction import ADVANCE_SEQUENCE, FIND_KEY


@pytest.fixture
def connection(store: LedgerStore, ledger_file: Path) -> Iterator[sqlite3.Connection]:
    opened = sqlite3.connect(ledger_file)
    yield opened
    opened.close()


def plan(connection: sqlite3.Connection, sql: str, parameters: tuple[object, ...] = ()) -> str:
    rows = connection.execute(f"EXPLAIN QUERY PLAN {sql}", parameters).fetchall()
    return "\n".join(str(row[3]) for row in rows)


def full_scan(text: str) -> bool:
    """A line that reads the whole table: SCAN events, without an index."""
    return any(line == "SCAN events" for line in text.splitlines())


FILTERS = {
    "stream": {"stream": "room:R-1"},
    "type": {"type": "ask.created"},
    "type prefix": {"type": "ask."},
    "actor": {"actor": "dana"},
}
INDEXES = {
    "stream": "events_by_stream",
    "type": "events_by_type",
    "type prefix": "events_by_type",
    "actor": "events_by_actor",
}
SHAPES = [
    (names, newest)
    for size in range(4)
    for names in itertools.combinations(("stream", "type", "type prefix", "actor"), size)
    if not {"type", "type prefix"} <= set(names)
    for newest in (True, False)
]


@pytest.mark.parametrize(("names", "newest"), SHAPES)
def test_every_page_shape(
    connection: sqlite3.Connection, names: tuple[str, ...], newest: bool
) -> None:
    fields: dict[str, str] = {}
    for name in names:
        fields |= FILTERS[name]
    keys, parameters = keys_sql(EventFilter(**fields), 0, LAST_SEQ, newest)  # type: ignore[arg-type]
    sql = (PAGE_NEWEST if newest else PAGE_OLDEST).format(keys=keys)
    text = plan(connection, sql, (*parameters, 51))
    assert not full_scan(text), text
    # Each event is read by seq, the rowid, after its seq is found.
    assert "SEARCH events USING INTEGER PRIMARY KEY (rowid=?)" in text, text
    if not names:
        assert "SEARCH events USING INTEGER PRIMARY KEY (rowid>? AND rowid<?)" in text, text
    elif len(names) == 1:
        # One filter: its index alone finds the seqs, already in order but for a type prefix.
        assert f"USING COVERING INDEX {INDEXES[names[0]]}" in text, text
        assert ("TEMP B-TREE" in text) == (names[0] == "type prefix"), text
    else:
        assert any(INDEXES[name] in text for name in names), text


@pytest.mark.parametrize(
    ("sql", "parameters", "expected"),
    [
        (GET_EVENT, (1,), "SEARCH events USING INTEGER PRIMARY KEY (rowid=?)"),
        (EVENTS_AFTER, (0,), "SEARCH events USING INTEGER PRIMARY KEY (rowid>?)"),
        (FIND_KEY, ("ask-1",), "SEARCH events USING INDEX events_by_key (key=?)"),
        (KEY_EVENT, ("ask-1",), "SEARCH events USING INDEX events_by_key (key=?)"),
        (FIRST_SEQ_FROM, (0,), "SEARCH events USING COVERING INDEX events_by_time (time>?)"),
        (LAST_TIME, (), "SEARCH events USING COVERING INDEX events_by_time"),
        (LAST_EVENT_SEQ, (), "SEARCH events"),
        (TIMES, (), "SEARCH events USING COVERING INDEX events_by_time"),
        (
            ADVANCE_SEQUENCE,
            ("ask",),
            "SEARCH sequences USING INDEX sqlite_autoindex_sequences_1 (name=?)",
        ),
    ],
)
def test_every_lookup(
    connection: sqlite3.Connection, sql: str, parameters: tuple[object, ...], expected: str
) -> None:
    text = plan(connection, sql, parameters)
    assert expected in text.splitlines(), text


def test_stats_count_from_indexes_only(connection: sqlite3.Connection) -> None:
    # Counting reads a whole index, which is the point; it never reads the table.
    assert "USING COVERING INDEX" in plan(connection, COUNT)
    text = plan(connection, TYPES)
    assert "SCAN events USING COVERING INDEX events_by_type" in text, text
    assert "SEARCH first_event USING INTEGER PRIMARY KEY (rowid=?)" in text, text
    assert "SEARCH last_event USING INTEGER PRIMARY KEY (rowid=?)" in text, text
