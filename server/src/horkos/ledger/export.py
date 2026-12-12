"""Export: events as JSON Lines, one per line, the same bytes every time for the same ledger.

Each line is one event: seq, time in ISO 8601 UTC, stream, type, version, actor, key and payload,
in that order, with no spaces and UTF-8 text, the payload as the ledger stores it, sorted by key.
Events go out in seq order, read a page at a time, so an export never holds the ledger in memory.
The export ends at the last event there was when it started.
"""

import json
from dataclasses import replace
from typing import BinaryIO

from horkos.ledger.filters import EventFilter
from horkos.ledger.query import MAX_PAGE, LedgerReader


def export_jsonl(reader: LedgerReader, out: BinaryIO, where: EventFilter | None = None) -> int:
    """Write every event `where` matches to `out` as JSON Lines. Returns how many."""
    where = where or EventFilter()
    end = reader.last_seq() + 1
    before = end if where.before_seq is None else min(where.before_seq, end)
    where = replace(where, before_seq=before)
    count = 0
    while True:
        page = reader.page(where, MAX_PAGE, newest_first=False)
        for event in page.events:
            # The payload keeps the sorted order it was stored in, so no sort_keys here.
            line = json.dumps(event.to_data(), separators=(",", ":"), ensure_ascii=False)
            out.write(line.encode("utf-8") + b"\n")
        count += len(page.events)
        if page.cursor is None:
            return count
        where = replace(where, after_seq=page.cursor)
