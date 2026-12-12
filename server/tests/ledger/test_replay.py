"""replay.py: events in seq order, a batch at a time, from one snapshot, and fold."""

from pathlib import Path

from horkos.ledger import LedgerReader, LedgerStore, StoredEvent, fold, iter_events, upcast
from tests.ledger.helpers import event, fill


def test_every_event_in_order_across_batches(store: LedgerStore) -> None:
    fill(store, 10)
    assert [each.seq for each in iter_events(store, batch=3)] == list(range(1, 11))
    assert [each.seq for each in iter_events(store, after_seq=7, batch=3)] == [8, 9, 10]


def test_a_replay_reads_one_snapshot(store: LedgerStore, ledger_file: Path) -> None:
    fill(store, 5)
    with LedgerReader.open(ledger_file) as reader:
        events = iter_events(reader, batch=2)
        assert next(events).seq == 1
        fill(store, 5)  # Appended after the replay began: not part of it.
        assert [each.seq for each in events] == [2, 3, 4, 5]
        assert [each.seq for each in iter_events(reader)] == list(range(1, 11))


def test_a_replay_stopped_early_closes_its_cursor(store: LedgerStore) -> None:
    fill(store, 5)
    events = iter_events(store, batch=2)
    assert next(events).seq == 1
    events.close()
    assert store.stats().count == 5


def test_fold_rebuilds_a_state(store: LedgerStore) -> None:
    store.append_many([event(n, stream=f"unit:U-{n % 3}") for n in range(1, 10)])

    def count(state: dict[str, int], each: StoredEvent) -> dict[str, int]:
        return state | {each.stream: state.get(each.stream, 0) + 1}

    assert fold(store, {}, count) == {"unit:U-1": 3, "unit:U-2": 3, "unit:U-0": 3}
    assert fold(store, 0, lambda total, _: total + 1, after_seq=4) == 5


def test_upcast_keeps_every_event_today(store: LedgerStore) -> None:
    stored = store.append(event(1))
    assert upcast(stored) is stored
