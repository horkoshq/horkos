"""export.py: JSON Lines in seq order, the same bytes every time, with the list's filters."""

import io
import json
from pathlib import Path

from horkos.ledger import EventFilter, LedgerReader, LedgerStore, export_jsonl
from horkos.ledger.query import MAX_PAGE
from tests.ledger.helpers import event, fill


def exported(reader: LedgerReader, where: EventFilter | None = None) -> bytes:
    out = io.BytesIO()
    export_jsonl(reader, out, where)
    return out.getvalue()


def test_the_same_bytes_every_time(store: LedgerStore, ledger_file: Path) -> None:
    store.append(event(1, key="ask-1", title="Café für Dana", zeta=[2.5, None]))
    fill(store, MAX_PAGE + 5)  # More than one page.
    with LedgerReader.open(ledger_file) as reader:
        first, second = exported(reader), exported(reader)
    assert first == second
    lines = first.split(b"\n")
    assert len(lines) == MAX_PAGE + 7  # One per event, each LF-ended.
    assert lines[-1] == b""
    assert (
        lines[0]
        == (
            '{"seq":1,"time":"2026-12-10T09:00:00.001000Z","stream":"room:R-1","type":"ask.created",'
            '"version":1,"actor":"dana","key":"ask-1",'
            '"payload":{"n":1,"title":"Café für Dana","zeta":[2.5,null]}}'
        ).encode()
    )
    assert [json.loads(line)["seq"] for line in lines[:-1]] == list(range(1, MAX_PAGE + 7))


def test_the_list_filters(store: LedgerStore) -> None:
    store.append_many([event(n, actor=("dana", "horkos")[n % 2]) for n in range(1, 8)])
    out = io.BytesIO()
    count = export_jsonl(store.reader, out, EventFilter(actor="horkos", before_seq=7))
    assert count == 3
    assert [json.loads(line)["seq"] for line in out.getvalue().splitlines()] == [1, 3, 5]
    assert exported(store.reader, EventFilter(after_seq=99)) == b""
