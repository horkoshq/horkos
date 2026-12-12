"""Properties of appending and replaying: replay is deterministic, batching doesn't change what
is stored, and a keyed append is written once however often it's retried."""

import tempfile
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from horkos.ledger import LedgerReader, LedgerStore, NewEvent, backup_ledger, fold
from tests.ledger.helpers import FakeClock
from tests.ledger.properties.strategies import (
    Op,
    Row,
    as_row,
    events,
    new_ledger,
    replayed,
    run,
    runs,
)


@given(runs())
def test_replay_is_deterministic(ops: list[Op]) -> None:
    """Folding twice, after reopening, and from a backup's copy all give the same state."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = Path(folder) / "ledger.db"
        with LedgerStore.create(path, clock=FakeClock()) as store:
            run(store, ops)
            state = replayed(store)
            assert replayed(store) == state
        with LedgerStore.open(path) as store:
            assert replayed(store) == state
        copy = backup_ledger(path, 1)
        with LedgerReader.open(copy) as reader:
            nothing: list[Row] = []
            assert fold(reader, nothing, lambda rows, event: [*rows, as_row(event)]) == state


@given(st.lists(events(), min_size=1, max_size=15), st.data())
def test_batching_doesnt_change_the_rows(batch: list[NewEvent], data: st.DataObject) -> None:
    """The same events appended one by one or in batches give the same rows, apart from times."""
    keyed = [
        NewEvent(e.stream, e.type, e.actor, e.payload, key=f"key-{n}" if n % 2 else None)
        for n, e in enumerate(batch)
    ]
    sizes = data.draw(st.lists(st.integers(1, 5), min_size=len(keyed), max_size=len(keyed)))
    with new_ledger() as one_by_one, new_ledger() as batched:
        for each in keyed:
            one_by_one.append(each)
        start = 0
        for size in sizes:
            if start < len(keyed):
                batched.append_many(keyed[start : start + size])
            start += size
        assert replayed(batched) == replayed(one_by_one)


@given(events(key="ask-1"), st.lists(st.booleans(), min_size=1, max_size=6), st.booleans())
def test_a_retried_keyed_append_is_written_once(
    event: NewEvent, retries: list[bool], numbered: bool
) -> None:
    """Any number of retries leaves one row, and returns the same seq and the same number."""
    with new_ledger() as store:
        store.append(NewEvent("room:R-1", "unit.queued", "dana", {}))
        results: list[tuple[int, int | None]] = []
        for in_a_batch in [False, *retries]:
            if numbered:
                with store.transaction() as work:
                    stored, number = work.append_numbered("ask", event)
                results.append((stored.seq, number))
            elif in_a_batch:
                results.append((store.append_many([event, event])[1].seq, None))
            else:
                results.append((store.append(event).seq, None))
        assert set(results) == {(2, 1 if numbered else None)}
        assert store.stats().count == 2
        if numbered:
            assert store.next_number("ask") == 2  # A retry never used up a number.
