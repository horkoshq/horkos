"""load_book: the rooms rebuilt from room events alone, a page at a time, equal to the live book."""

from pathlib import Path

import pytest

from horkos.ledger import NewEvent
from horkos.rooms import ReplayError, load_book
from tests.rooms import kit


def test_a_rebuild_over_many_pages_equals_the_live_book(tmp_path: Path) -> None:
    """The book the server holds and the one rebuilt from the ledger are the same, however many
    pages the history takes."""
    with kit.service_in(tmp_path, max_active=3) as service:
        service.handle(kit.create(title="Search"))
        service.handle(kit.create(paused=True, key="rooms.create:k"))
        service.handle(kit.rename("1", "Search ranking"))
        service.handle(kit.pause("R-1", reason="Keys"))
        service.handle(kit.end("2", reason="Merged"))
        for size in (1, 2, 1000):
            assert load_book(service.store.reader, page_size=size) == service.book


def test_other_events_are_never_read_into_rooms(tmp_path: Path) -> None:
    """Asks, units and the rest share the ledger: a room rebuild must skip them."""
    with kit.service_in(tmp_path) as service:
        service.store.append(NewEvent("ask:A-1", "ask.created", "dana", {"n": 1}))
        service.handle(kit.create(title="Search"))
        service.store.append(NewEvent("room:R-1", "roomy.thing", "dana", {"n": 2}))
        assert load_book(service.store.reader, page_size=1) == service.book
        assert list(service.book.rooms) == ["R-1"]


def test_an_empty_ledger_has_no_rooms(tmp_path: Path) -> None:
    """A new ledger rebuilds to the empty book."""
    with kit.service_in(tmp_path) as service:
        assert load_book(service.store.reader).rooms == {}


def test_an_impossible_history_stops_the_rebuild_with_its_seq(tmp_path: Path) -> None:
    """A change to a room that was never opened, written by another tool, names its seq."""
    with kit.service_in(tmp_path) as service:
        service.handle(kit.create(title="Search"))
        bad = NewEvent("room:R-7", "room.paused", "dana", {"reason": None, "via": "token"})
        seq = service.store.append(bad).seq
        with pytest.raises(ReplayError) as refused:
            load_book(service.store.reader)
    assert refused.value.seq == seq == 2
