"""query.py and filters.py: get, keyset pages with every filter, and stats."""

from pathlib import Path

import pytest

from horkos.ledger import EventFilter, LedgerError, LedgerReader, LedgerStore, TypeCount
from tests.ledger.helpers import START, event, fill


def seqs(store: LedgerStore, where: EventFilter | None = None, limit: int = 50) -> list[int]:
    return [each.seq for each in store.page(where, limit).events]


@pytest.fixture
def mixed(store: LedgerStore) -> LedgerStore:
    """Twelve events across two streams, three types and two actors, one batch each."""
    for n in range(1, 13):
        store.append(
            event(
                n,
                stream=f"unit:U-{n % 2}",
                type_=("ask.created", "ask.closed", "unit.queued")[n % 3],
                actor=("dana", "horkos")[n % 4 == 0],
            )
        )
    return store


def test_get(mixed: LedgerStore) -> None:
    assert mixed.get(3) is not None
    assert mixed.get(99) is None


def test_find_key(store: LedgerStore) -> None:
    """A retry check finds the event its key wrote, and nothing for a key never used: the danger
    is a lookup that matches events without a key, or the wrong one."""
    store.append(event(1))
    written = store.append(event(2, key="messages.post:abc"))
    store.append(event(3, key="messages.post:abd"))
    found = store.reader.find_key("messages.post:abc")
    assert found is not None
    assert (found.seq, found.key, found.payload) == (written.seq, written.key, written.payload)
    assert store.reader.find_key("messages.post:ab") is None
    assert store.reader.find_key("") is None


def test_pages_newest_and_oldest_first(mixed: LedgerStore) -> None:
    page = mixed.page(limit=5)
    assert [each.seq for each in page.events] == [12, 11, 10, 9, 8]
    assert page.cursor == 8
    assert seqs(mixed, EventFilter(before_seq=8), limit=5) == [7, 6, 5, 4, 3]
    last = mixed.page(EventFilter(before_seq=3), limit=5)
    assert ([each.seq for each in last.events], last.cursor) == ([2, 1], None)
    oldest = mixed.page(EventFilter(after_seq=9), limit=2, newest_first=False)
    assert ([each.seq for each in oldest.events], oldest.cursor) == ([10, 11], 11)


@pytest.mark.parametrize(
    ("where", "expected"),
    [
        (EventFilter(stream="unit:U-0"), [12, 10, 8, 6, 4, 2]),
        (EventFilter(type="unit.queued"), [11, 8, 5, 2]),
        (EventFilter(type="ask."), [12, 10, 9, 7, 6, 4, 3, 1]),
        (EventFilter(actor="horkos"), [12, 8, 4]),
        (EventFilter(stream="unit:U-0", type="ask.", actor="dana"), [10, 6]),
        (EventFilter(since=START + 5000), [12, 11, 10, 9, 8, 7, 6, 5]),
        (EventFilter(until=START + 3000), [2, 1]),
        (EventFilter(since=START + 3000, until=START + 5000, type="ask."), [4, 3]),
        (EventFilter(since=START + 99_000), []),
        (EventFilter(after_seq=5, before_seq=6), []),
        (EventFilter(before_seq=0), []),
    ],
)
def test_filters(mixed: LedgerStore, where: EventFilter, expected: list[int]) -> None:
    assert seqs(mixed, where, limit=50) == expected


def test_until_after_the_last_event(mixed: LedgerStore) -> None:
    assert len(seqs(mixed, EventFilter(until=START + 99_000))) == 12


def test_keyset_pages_have_no_gap_or_repeat_while_events_arrive(store: LedgerStore) -> None:
    fill(store, 25)
    seen: list[int] = []
    page = store.page(limit=7)
    while True:
        seen += [each.seq for each in page.events]
        fill(store, 3)  # New events between pages never shift the next page.
        if page.cursor is None:
            break
        page = store.page(EventFilter(before_seq=page.cursor), limit=7)
    assert seen == list(range(25, 0, -1))


@pytest.mark.parametrize(
    ("where", "message"),
    [
        ({"type": "Ask"}, "isn't a type or a prefix"),
        ({"type": "ask.*"}, "isn't a type or a prefix"),
        ({"stream": "room R-1"}, "whitespace"),
        ({"actor": ""}, "1 to 200 characters"),
    ],
)
def test_a_bad_filter(where: dict[str, str], message: str) -> None:
    with pytest.raises(LedgerError, match=message):
        EventFilter(**where)  # type: ignore[arg-type]


@pytest.mark.parametrize("limit", [0, 1001])
def test_a_page_size_out_of_range(store: LedgerStore, limit: int) -> None:
    with pytest.raises(LedgerError, match="1 to 1000 events"):
        store.page(limit=limit)


def test_stats(mixed: LedgerStore, ledger_file: Path) -> None:
    stats = mixed.stats()
    assert (stats.count, stats.first_time, stats.last_time) == (12, START + 1000, START + 12_000)
    assert stats.types == (  # Most first, then by name.
        TypeCount("ask.closed", 4, START + 1000, START + 10_000),
        TypeCount("ask.created", 4, START + 3000, START + 12_000),
        TypeCount("unit.queued", 4, START + 2000, START + 11_000),
    )
    assert (stats.user_version, stats.file_size) == (1, ledger_file.stat().st_size)


def test_stats_of_an_empty_ledger(store: LedgerStore) -> None:
    stats = store.stats()
    assert (stats.count, stats.first_time, stats.last_time, stats.types) == (0, None, None, ())


def test_a_reader_on_its_own(mixed: LedgerStore, ledger_file: Path) -> None:
    with LedgerReader.open(ledger_file) as reader:
        assert reader.last_seq() == 12
        assert reader.get(12) == mixed.get(12)


def test_an_empty_reader(store: LedgerStore, ledger_file: Path) -> None:
    with LedgerReader.open(ledger_file) as reader:
        assert reader.last_seq() == 0
        assert reader.page().events == ()
