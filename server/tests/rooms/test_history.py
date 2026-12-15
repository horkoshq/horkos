"""A room's history: its own events, newest first, a page at a time, in plain fields."""

from pathlib import Path

from horkos.ledger import iso_time
from horkos.rooms.history import room_history
from tests.rooms import kit


def test_the_history_is_the_rooms_own_events_newest_first(tmp_path: Path) -> None:
    """Another room's events never show in this one's history, and the newest comes first."""
    with kit.service_in(tmp_path, max_active=2) as service:
        first = service.handle(kit.create(title="Search")).room
        service.handle(kit.create(title="Other"))
        service.handle(kit.rename("1", "Search ranking"))
        service.handle(kit.pause("1", reason="Keys"))
        room = service.book.rooms[first.id]
        page = room_history(service.store.reader, room)
        events = service.store.reader.get(4)
    assert events is not None
    assert [each["type"] for each in page.entries] == [
        "room.paused",
        "room.renamed",
        "room.created",
    ]
    assert page.cursor is None
    assert page.entries[0] == {
        "seq": 4, "at": iso_time(events.time), "type": "room.paused", "by": "dana",
        "via": "token", "reason": "Keys",
    }  # fmt: skip
    assert page.entries[1]["title"] == "Search ranking"
    assert page.entries[1]["previous"] == "Search"
    assert "title" not in page.entries[2]


def test_a_page_has_a_cursor_to_the_next(tmp_path: Path) -> None:
    """limit cuts the page, and its cursor, passed as before, gives the rest without repeats."""
    with kit.service_in(tmp_path) as service:
        service.handle(kit.create(title="Search"))
        for count in range(3):
            service.handle(kit.rename("1", f"Search {count}"))
        room = service.book.rooms["R-1"]
        first = room_history(service.store.reader, room, limit=2)
        rest = room_history(service.store.reader, room, limit=2, before=first.cursor)
    assert [each["seq"] for each in first.entries] == [4, 3]
    assert first.cursor == 3
    assert [each["seq"] for each in rest.entries] == [2, 1]
    assert rest.cursor is None
