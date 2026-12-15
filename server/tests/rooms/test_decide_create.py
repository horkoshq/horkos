"""decide: retries by creation key, If-Match, the default title's date, and purity."""

import time
from datetime import timedelta
from pathlib import Path

import pytest

from horkos.rooms import Write, decide
from horkos.rooms.decide import Opening
from horkos.rooms.events import create_key
from tests.rooms import kit
from tests.rooms.books import NOW, decided, refusal, three_rooms, unchanged

KEY = create_key("a1b2")


def test_a_retried_key_gives_the_room_it_made_even_after_changes(tmp_path: Path) -> None:
    """The danger: a client's retry after a timeout opening a second room, or refused because
    the room was renamed or paused since."""
    with kit.service_in(tmp_path) as service:
        made = service.handle(kit.create(title="Search", key=KEY)).room
        service.handle(kit.rename(made.id, "Search ranking"))
        service.handle(kit.pause(made.id))
        again = decided(service, kit.create(title="Search", key=KEY))
        assert unchanged(again) == f"{made.id} was opened by this request already."
        assert getattr(again, "room") == service.book.rooms[made.id]  # noqa: B009


def test_a_retry_with_no_title_matches_a_room_titled_by_default(tmp_path: Path) -> None:
    """The danger: a retry with no title refused, though the first had none either. Its date is
    the day the room was opened, so a retry after midnight still matches."""
    with kit.service_in(tmp_path, default_title="Room {number} of {date}") as service:
        made = service.handle(kit.create(key=KEY)).room
        assert made.title == f"Room 1 of {kit.LOCAL_DAY}"
        later = decide(service.book, kit.create(key=KEY), service.settings, NOW + timedelta(2))
        assert unchanged(later) == "R-1 was opened by this request already."
        assert unchanged(decided(service, kit.create(title=made.title, key=KEY),
                                 default_title="Room {number} of {date}"))  # fmt: skip


@pytest.mark.parametrize("change", [{"title": "Other"}, {"paused": True}, {}])
def test_a_key_reused_for_another_request_is_refused(
    tmp_path: Path, change: dict[str, object]
) -> None:
    """The danger: one key quietly standing for two different rooms."""
    with kit.service_in(tmp_path) as service:
        service.handle(kit.create(title="Search", key=KEY))
        found = decided(service, kit.create(**({"title": "Search"} | change), key=KEY))
        if not change:
            found = decided(service, kit.create(key=KEY))  # No title: Room 1, not Search.
        assert refusal(found) == ("rooms.key-reused", 409, "This Idempotency-Key opened R-1, "
                                  "with a different title or status.")  # fmt: skip
        assert getattr(found, "error").extra == {"room": "R-1"}  # noqa: B009


@pytest.mark.parametrize("if_match", [None, (1,), (999, 1), (1, 2)])
def test_a_fresh_if_match_passes(tmp_path: Path, if_match: tuple[int, ...] | None) -> None:
    """The danger: a change from a current view refused. Any tag in the list may match."""
    with kit.service_in(tmp_path) as service:
        service.handle(kit.create())
        assert isinstance(decided(service, kit.pause("R-1", if_match=if_match)), Write)


@pytest.mark.parametrize("if_match", [(999,), ()])
def test_a_stale_if_match_is_refused_with_the_current_revision(
    tmp_path: Path, if_match: tuple[int, ...]
) -> None:
    """The danger: a change based on a stale view applied over someone else's. () is what an
    If-Match of weak tags only sends: none can match strongly."""
    with three_rooms(tmp_path) as service:
        found = decided(service, kit.rename("R-2", "New", if_match=if_match))
        assert refusal(found) == ("rooms.changed", 412, "R-2 has changed since you read it: its "
                                  "revision is 2 now.")  # fmt: skip
        assert getattr(found, "error").extra == {"revision": 2}  # noqa: B009


def test_the_default_title_takes_the_local_date_of_now(tmp_path: Path) -> None:
    """The danger: {date} in UTC, a day off for a room opened in the evening west of it."""
    with kit.service_in(tmp_path) as service:
        found = decided(service, kit.create(), default_title="{date} room {number}")
        assert isinstance(found, Write)
        assert isinstance(found.event, Opening)
        assert found.event.event(12).payload["title"] == f"{kit.LOCAL_DAY} room 12"


def test_decide_is_pure_and_reads_no_clock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The danger: decide depending on anything but its inputs, so a rebuild or a test would
    see a different answer from the live server."""

    def no_clock(*_: object) -> int:
        raise AssertionError("decide read a clock")

    with three_rooms(tmp_path) as service:
        actions = [kit.create(), kit.create(paused=True), kit.rename("R-2", "X"),
                   kit.pause("R-1"), kit.resume("R-2"), kit.end("R-3"), kit.end("R-1"),
                   kit.pause("R-9"), kit.rename("R-1", "\x07")]  # fmt: skip
        with monkeypatch.context() as patch:
            for name in ("time", "time_ns", "monotonic", "monotonic_ns"):
                patch.setattr(time, name, no_clock)
            patch.setattr("horkos.ledger.store.system_clock", no_clock)
            first = [decided(service, each) for each in actions]
            second = [decided(service, each) for each in actions]
        assert first == second
