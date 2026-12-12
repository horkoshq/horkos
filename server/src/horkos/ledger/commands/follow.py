"""horkos ledger list --follow: the latest events, then each new one, until Ctrl-C.

It asks the ledger for events after the last one it showed about once a second. Each check
reads only the index entries after that seq, so following costs next to nothing while the
room is quiet.
"""

import json
from collections.abc import Sequence
from dataclasses import replace
from time import sleep

from horkos.ledger import MAX_PAGE, EventFilter, LedgerReader, StoredEvent
from horkos.ledger.commands.rows import event_data, event_items
from horkos.output import Console

INTERVAL = 1.0
"""Seconds between checks for new events."""


def _show(out: Console, events: Sequence[StoredEvent]) -> None:
    if out.json_mode:  # One JSON object per line, so a tool can read each as it comes.
        for event in events:
            out.emit(json.dumps(event_data(event), ensure_ascii=True, separators=(",", ":")))
    else:
        out.items(event_items(out, events))


def _show_new(out: Console, reader: LedgerReader, where: EventFilter, after: int) -> int:
    """Show the events after seq `after` up to the last one now. Returns that last seq."""
    top = reader.last_seq()
    window = replace(where, after_seq=after, before_seq=top + 1)
    while top > after:
        page = reader.page(window, MAX_PAGE, newest_first=False)
        _show(out, page.events)
        if page.cursor is None:
            break
        window = replace(window, after_seq=page.cursor)
    return max(top, after)


def follow(out: Console, reader: LedgerReader, where: EventFilter, limit: int) -> None:
    """Show the latest `limit` events oldest first, then poll for new ones until Ctrl-C."""
    last = reader.last_seq()
    latest = reader.page(replace(where, before_seq=last + 1), limit)
    _show(out, latest.events[::-1])
    try:
        while True:
            sleep(INTERVAL)
            last = _show_new(out, reader, where, last)
    except KeyboardInterrupt:
        return
