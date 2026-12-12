"""Export: events as JSON Lines, one per line, the same bytes every time for the same ledger.

Each line is one event: seq, time in ISO 8601 UTC, stream, type, version, actor, key and payload,
in that order, with no spaces and UTF-8 text, the payload as the ledger stores it, sorted by key.
Events go out in seq order, read a page at a time, so an export never holds the ledger in memory.
The export ends at the last event there was when it started. It's the events as recorded, the
audit truth; with `upcasters`, each is upcast to its type's latest version instead, and its line
gives recorded_version, the version on disk, after its version.

On a damaged ledger, export saves what it can: when a page can't be read, it goes on one event
at a time, writes every event it can read, then raises DamagedError naming the seqs it couldn't.
"""

import json
from dataclasses import replace
from typing import BinaryIO

from horkos.ledger.errors import DamagedError
from horkos.ledger.events import JsonData, StoredEvent, encode
from horkos.ledger.filters import EventFilter
from horkos.ledger.query import MAX_PAGE, LedgerReader
from horkos.ledger.salvage import describe, seq_ranges
from horkos.ledger.upcasting import Upcasters, upcast_event


def export_jsonl(
    reader: LedgerReader,
    out: BinaryIO,
    where: EventFilter | None = None,
    upcasters: Upcasters | None = None,
) -> int:
    """Write every event `where` matches to `out` as JSON Lines, as recorded, or upcast through
    `upcasters`. Returns how many."""
    where = where or EventFilter()
    end = reader.last_seq() + 1
    before = end if where.before_seq is None else min(where.before_seq, end)
    where = replace(where, before_seq=before)
    count = 0
    while True:
        try:
            page = reader.page(where, MAX_PAGE, newest_first=False)
        except DamagedError:
            return _salvage(reader, out, where, count, upcasters)
        for event in page.events:
            _write(out, event, upcasters)
        count += len(page.events)
        if page.cursor is None:
            return count
        where = replace(where, after_seq=page.cursor)


def _write(out: BinaryIO, event: StoredEvent, upcasters: Upcasters | None) -> None:
    # A recorded payload keeps the sorted order it was stored in, so no sort_keys here.
    data = event.to_data() if upcasters is None else _current(event, upcasters)
    out.write(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8") + b"\n")


def _salvage(
    reader: LedgerReader, out: BinaryIO, where: EventFilter, count: int, upcasters: Upcasters | None
) -> int:
    """Write the rest one event at a time. Raises DamagedError naming the seqs it couldn't read."""
    lost: list[int] = []
    last = (where.before_seq or 1) - 1
    for found in reader.salvage(where.after_seq or 0, last):
        if isinstance(found, int):
            lost.append(found)
        elif where.matches(found):
            _write(out, found, upcasters)
            count += 1
    if lost:
        raise DamagedError(
            f"The ledger is damaged: {len(lost)} event{'' if len(lost) == 1 else 's'} couldn't "
            f"be read, {describe(seq_ranges(lost))}. The {count} others were written.",
            "run horkos ledger check for details, and restore the newest backup if there is one.",
        )
    return count


def _current(event: StoredEvent, upcasters: Upcasters) -> dict[str, JsonData]:
    """The upcast event as data, its payload's keys sorted as a recorded one's are."""
    upcast = upcast_event(event, upcasters)
    data = upcast.to_data(recorded_version=True)
    data["payload"] = json.loads(encode(upcast.payload))
    return data
