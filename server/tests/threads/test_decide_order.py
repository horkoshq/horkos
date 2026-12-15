"""The orders of checks: for each pair of problems, the earlier check's answer wins, so a request
with two problems always gets the same one. The danger is an answer that depends on which
problem the code happened to look at first."""

from collections.abc import Generator
from typing import Any

import pytest

from horkos.ledger import StoredEvent
from horkos.threads.actions import ThreadAction
from tests.threads import kit
from tests.threads.books import code, decided, three_rooms, unchanged


@pytest.fixture(scope="module")
def books(tmp_path_factory: pytest.TempPathFactory) -> Generator[kit.Books]:
    with three_rooms(tmp_path_factory.mktemp("books")) as found:
        found.threads.handle(kit.open_thread("R-1", "Keyed", key="threads.open:k"))
        yield found


def stale(books: kit.Books, room: str, thread: str) -> tuple[int, ...]:
    found = books.threads.book.thread(books.rooms.book, room, thread, "Main")
    assert found is not None
    return (found.revision + 1,)


# Each case: the action, the settings, and the code the earlier check gives.
def on_thread_pairs(books: kit.Books) -> list[tuple[str, ThreadAction, dict[str, Any], str]]:
    return [
        ("1 body before 2 room", kit.rename("R-9", "x", ""), {}, "threads.bad-title"),
        ("1 tag before 2 room", kit.tag("R-9", "x", add=("Bad",)), {}, "threads.bad-tag"),
        ("1 reason before 4 if-match", kit.complete("R-1", "open-one", reason="\x07",
         if_match=stale(books, "R-1", "open-one")), {}, "threads.bad-reason"),
        ("2 room before 3 thread", kit.rename("R-9", "nope", "x"), {}, "rooms.not-found"),
        ("3 thread before 4 if-match", kit.rename("R-1", "nope", "x", if_match=(1,)), {},
         "threads.not-found"),
        ("4 if-match before 5 ended", kit.rename("R-3", "was-open", "x",
         if_match=stale(books, "R-3", "was-open")), {}, "threads.changed"),
        ("4 if-match before 6 main", kit.complete("R-1", "main",
         if_match=stale(books, "R-1", "main")), {}, "threads.changed"),
        ("5 ended before 6 main", kit.complete("R-3", "main"), {}, "threads.room-ended"),
        ("5 ended before 7 already", kit.complete("R-3", "was-done"), {}, "threads.room-ended"),
        ("6 main before 7 already", kit.reopen("R-1", "main"), {}, "threads.main-fixed"),
        ("8 open before 9 reason", kit.reopen("R-1", "done"),
         {"max_open": 2, "reason_required": ["reopen"]}, "threads.too-many-open"),
        ("8 unknown tag before too many", kit.tag("R-1", "open-one", add=("a", "b")),
         {"tags": ["backend", "a"], "max_tags": 1}, "threads.unknown-tag"),
    ]  # fmt: skip


def test_each_pair_on_a_thread(books: kit.Books) -> None:
    for name, action, fields, expected in on_thread_pairs(books):
        assert code(decided(books, action, **fields)) == expected, name


def test_7_already_comes_before_8_and_9(books: kit.Books) -> None:
    """Already so writes nothing, so no rule or reason is asked of it."""
    done = kit.complete("R-1", "done")
    assert unchanged(decided(books, done, reason_required=["complete"]))
    reopen = kit.reopen("R-1", "open-one")
    assert unchanged(decided(books, reopen, max_open=1))
    kept = kit.tag("R-1", "open-one", add=("backend",))
    assert unchanged(decided(books, kept, tags=["release"], max_tags=0))


OPEN_PAIRS: list[tuple[str, ThreadAction, dict[str, Any], str]] = [
    ("1 body before 2 room", kit.open_thread("R-9", "", tags=("ok",)), {}, "threads.bad-title"),
    ("1 id before 2 room", kit.open_thread("R-9", "x", id="Bad"), {}, "threads.bad-id"),
    ("2 room before retry", kit.open_thread("R-9", "Keyed", key="threads.open:k"), {},
     "rooms.not-found"),
    ("retry before 5 ended", kit.open_thread("R-1", "Other", key="threads.open:k"), {},
     "threads.key-reused"),
    ("5 ended before the id", kit.open_thread("R-3", "x", id="was-open"), {}, "threads.room-ended"),
    ("the id before 8", kit.open_thread("R-1", "x", id="done", tags=("zzz",)),
     {"tags": ["a"], "max_open": 1}, "threads.id-taken"),
    ("8 open before tags", kit.open_thread("R-1", "x", tags=("zzz",)),
     {"tags": ["a"], "max_open": 1}, "threads.too-many-open"),
    ("8 unknown before too many", kit.open_thread("R-1", "x", tags=("zzz", "a")),
     {"tags": ["a"], "max_tags": 1}, "threads.unknown-tag"),
]  # fmt: skip


@pytest.mark.parametrize(("name", "action", "fields", "expected"), OPEN_PAIRS)
def test_each_pair_on_opening(
    books: kit.Books, name: str, action: ThreadAction, fields: dict[str, Any], expected: str
) -> None:
    assert code(decided(books, action, **fields)) == expected, name


def test_a_retry_comes_before_the_rules(books: kit.Books) -> None:
    """A retried opening answers with its thread, whatever the limits are now."""
    retry = kit.open_thread("R-1", "Keyed", key="threads.open:k")
    assert unchanged(decided(books, retry, max_open=1))


def test_each_pair_on_a_post(books: kit.Books) -> None:
    posted = books.threads.handle(kit.post("R-1", "main", "Hi", key="messages.post:p")).posted
    assert isinstance(posted, StoredEvent)
    pairs: list[tuple[str, ThreadAction, StoredEvent | None, str]] = [
        ("1 text before 2 room", kit.post("R-9", "main", ""), None, "messages.bad-text"),
        ("2 room before 3 thread", kit.post("R-9", "nope", "x"), None, "rooms.not-found"),
        ("3 thread before retry", kit.post("R-1", "nope", "Hi"), posted, "threads.not-found"),
        ("retry before 5 ended", kit.post("R-3", "main", "Hi"), posted, "messages.key-reused"),
        ("retry before 6 completed", kit.post("R-1", "done", "Hi"), posted,
         "messages.key-reused"),
        ("5 ended before 6 completed", kit.post("R-3", "was-done", "x"), None,
         "messages.room-ended"),
    ]  # fmt: skip
    for name, action, previous, expected in pairs:
        assert code(decided(books, action, previous)) == expected, name
