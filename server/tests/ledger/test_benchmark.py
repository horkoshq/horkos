"""A benchmark of the ledger at 100,000 events: appends in batches and one at a time, paging,
replay, export and the integrity checks. It prints numbers and asserts nothing about time.

It takes about 10 minutes, almost all of it in the 100,000 single appends: each commits on its
own, and synchronous = FULL syncs the WAL on every commit. Skipped unless HORKOS_BENCHMARK is
set:

    HORKOS_BENCHMARK=1 uv --directory server run --locked pytest -m slow -s --no-cov \\
        tests/ledger/test_benchmark.py
"""

import io
import os
import platform
import sqlite3
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from horkos.ledger import (
    EventFilter,
    LedgerStore,
    NewEvent,
    export_jsonl,
    fold,
    full_check,
    iter_events,
    quick_check,
)

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(not os.environ.get("HORKOS_BENCHMARK"), reason="set HORKOS_BENCHMARK"),
]

COUNT = 100_000
BATCH = 100


def make(n: int) -> NewEvent:
    return NewEvent(
        f"unit:U-{n % 500}",
        ("ask.created", "unit.queued", "review.verdict", "go.given")[n % 4],
        ("dana", "reviewer", "planner", "horkos")[n % 4],
        {"n": n, "title": f"Acme task {n}", "sha": f"{n:040x}"},
        key=f"k-{n}" if n % 10 == 0 else None,
    )


def timed(label: str, work: Callable[[], object]) -> object:
    start = time.perf_counter()
    result = work()
    seconds = time.perf_counter() - start
    print(f"{label:<42} {seconds:8.2f} s")
    return result


def page_through(store: LedgerStore, where: EventFilter, limit: int) -> int:
    """Read every page `where` matches, newest first. Returns how many events."""
    seen, page = 0, store.page(where, limit)
    while page.cursor is not None:
        seen += len(page.events)
        page = store.page(replace(where, before_seq=page.cursor), limit)
    return seen + len(page.events)


def test_benchmark(tmp_path: Path) -> None:
    print(
        f"\n{platform.platform()}, {platform.processor() or platform.machine()}, "
        f"Python {platform.python_version()}, SQLite {sqlite3.sqlite_version}"
    )
    batched = tmp_path / "batched.db"
    with LedgerStore.create(batched) as store:
        events = [make(n) for n in range(COUNT)]
        timed(
            f"append {COUNT:,} in batches of {BATCH}",
            lambda: [store.append_many(events[i : i + BATCH]) for i in range(0, COUNT, BATCH)],
        )
        timed(
            "retry every keyed event (10,000), no writes",
            lambda: [
                store.append_many([e for e in events[i : i + BATCH] if e.key])
                for i in range(0, COUNT, BATCH)
            ],
        )
        assert store.stats().count == COUNT
        assert (
            timed(
                "page all, newest first, 50 a page", lambda: page_through(store, EventFilter(), 50)
            )
            == COUNT
        )
        assert (
            timed(
                "page one stream (200 events), 50 a page",
                lambda: page_through(store, EventFilter(stream="unit:U-7"), 50),
            )
            == 200
        )
        assert (
            timed(
                "page a type prefix (25,000), 50 a page",
                lambda: page_through(store, EventFilter(type="review."), 50),
            )
            == 25_000
        )
        timed("one page of a type prefix", lambda: store.page(EventFilter(type="review."), 50))
        timed("stats", store.stats)
        assert (
            timed("fold over every event", lambda: fold(store, 0, lambda total, _: total + 1))
            == COUNT
        )
        assert sum(1 for _ in iter_events(store)) == COUNT
        out = io.BytesIO()
        timed("export every event as JSON Lines", lambda: export_jsonl(store.reader, out))
        print(f"{'export size':<42} {len(out.getvalue()) / 2**20:8.1f} MiB")
    print(f"{'database size, after close':<42} {batched.stat().st_size / 2**20:8.1f} MiB")
    connection = sqlite3.connect(batched)
    try:
        timed("quick_check, as at every open to write", lambda: quick_check(connection, batched))
    finally:
        connection.close()
    assert timed("full_check, as horkos ledger check runs it", lambda: full_check(batched)) == []
    single = tmp_path / "single.db"
    with LedgerStore.create(single) as store:
        timed(f"append {COUNT:,} one at a time", lambda: [store.append(event) for event in events])
