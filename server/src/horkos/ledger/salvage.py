"""Salvage: reading a damaged ledger one event at a time, to keep every event that can be read.

A damaged page loses the events on it, but each other event can still be found by its seq,
through the pages above it. So when a page of events can't be read, export goes on one event at
a time from there, and the full check names the seqs that are lost. One query per event is slow
next to a page at a time, so it's only for a ledger already known to be damaged.
"""

import sqlite3
from collections.abc import Iterable, Iterator

from horkos.ledger.events import Row, StoredEvent, from_row

GET_EVENT = "SELECT seq, time, stream, type, version, actor, payload, key FROM events WHERE seq = ?"


def one_by_one(
    connection: sqlite3.Connection, after_seq: int, last_seq: int
) -> Iterator[StoredEvent | int]:
    """Each event after `after_seq` up to `last_seq`, read on its own, or its seq when it can't
    be read. A seq with no event, as after a delete, gives nothing."""
    for seq in range(after_seq + 1, last_seq + 1):
        try:
            row: Row | None = connection.execute(GET_EVENT, (seq,)).fetchone()
        except sqlite3.DatabaseError:
            yield seq
            continue
        if row is not None:
            yield from_row(row)


def seq_ranges(seqs: Iterable[int]) -> list[tuple[int, int]]:
    """Seqs in order, as runs: 3, 4, 5, 9 is [(3, 5), (9, 9)]."""
    runs: list[tuple[int, int]] = []
    for seq in seqs:
        if runs and runs[-1][1] == seq - 1:
            runs[-1] = (runs[-1][0], seq)
        else:
            runs.append((seq, seq))
    return runs


def describe(runs: list[tuple[int, int]]) -> str:
    """Runs of seqs in words: seq 3 to 5 and seq 9."""
    words = [f"seq {first}" if first == last else f"seq {first} to {last}" for first, last in runs]
    return ", ".join(words[:-1]) + f" and {words[-1]}" if len(words) > 1 else words[0]
