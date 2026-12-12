"""Paging covers everything: keyset pages over any filter give each matching event exactly once,
while events are appended between pages."""

from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from horkos.ledger import EventFilter, NewEvent, StoredEvent
from tests.ledger.properties.strategies import ACTORS, STREAMS, TYPES, events, new_ledger

filters = st.builds(
    EventFilter,
    stream=st.none() | st.sampled_from(STREAMS),
    type=st.none() | st.sampled_from([*TYPES, "ask.", "review."]),
    actor=st.none() | st.sampled_from(ACTORS),
)


def matches(where: EventFilter, event: StoredEvent) -> bool:
    """What `where` means, written plainly, to check the SQL against."""
    if where.stream is not None and event.stream != where.stream:
        return False
    if where.actor is not None and event.actor != where.actor:
        return False
    if where.type is None:
        return True
    return (
        event.type.startswith(where.type) if where.type.endswith(".") else event.type == where.type
    )


@given(
    st.lists(events(), max_size=40),
    filters,
    st.integers(1, 7),
    st.booleans(),
    st.lists(st.lists(events(), max_size=3), max_size=12),
)
def test_pages_cover_each_match_once_while_events_arrive(
    first: list[NewEvent],
    where: EventFilter,
    limit: int,
    newest_first: bool,
    arriving: list[list[NewEvent]],
) -> None:
    with new_ledger() as store:
        stored = store.append_many(first) if first else []
        expected = [event.seq for event in stored if matches(where, event)]
        seen: list[StoredEvent] = []
        page = store.page(where, limit, newest_first)
        pages = iter(arriving)
        while True:
            seen += page.events
            if page.cursor is None:
                break
            none: list[NewEvent] = []
            more = next(pages, none)
            if more:
                store.append_many(more)
            bound = {"before_seq": page.cursor} if newest_first else {"after_seq": page.cursor}
            page = store.page(replace(where, **bound), limit, newest_first)
        seqs = [event.seq for event in seen]
        assert len(seqs) == len(set(seqs))
        assert all(matches(where, event) for event in seen)
        if newest_first:  # Events that arrive are newer than the first page: never in it.
            assert seqs == sorted(expected, reverse=True)
        else:  # Oldest first reaches the events that arrive too, after the first ones.
            assert seqs[: len(expected)] == expected
            assert seqs == sorted(seqs)
