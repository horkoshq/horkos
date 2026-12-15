"""decide for an action on a thread that exists: every action from every status, on main, and
in every status of room, then the thread's own rules: max_open, the tag vocabulary, max_tags and
required reasons. Each danger is a change written where the rules say none may be."""

from collections.abc import Generator

import pytest

from horkos.threads.actions import ThreadAction
from tests.threads import kit
from tests.threads.books import code, decided, refusal, three_rooms, unchanged, written


@pytest.fixture(scope="module")
def books(tmp_path_factory: pytest.TempPathFactory) -> Generator[kit.Books]:
    with three_rooms(tmp_path_factory.mktemp("books")) as found:
        yield found


def actions(room: str, thread: str) -> dict[str, ThreadAction]:
    return {
        "rename": kit.rename(room, thread, "New title"),
        "tag": kit.tag(room, thread, add=("release",)),
        "complete": kit.complete(room, thread),
        "reopen": kit.reopen(room, thread),
    }


TABLE = {
    # (room, thread): what each of rename, tag, complete and reopen does.
    ("R-1", "open-one"): ("thread.renamed", "thread.tagged", "thread.completed",
                          "R-1/open-one is open already."),
    ("R-1", "done"): ("thread.renamed", "thread.tagged", "R-1/done is completed already.",
                      "thread.reopened"),
    ("R-1", "main"): ("threads.main-fixed",) * 4,
    ("R-2", "paused-talk"): ("thread.renamed", "thread.tagged", "thread.completed",
                             "R-2/paused-talk is open already."),
    ("R-2", "main"): ("threads.main-fixed",) * 4,
    ("R-3", "was-open"): ("threads.room-ended",) * 4,
    ("R-3", "was-done"): ("threads.room-ended",) * 4,
    ("R-3", "main"): ("threads.room-ended",) * 4,
}  # fmt: skip
CASES = [
    (room, thread, kind, outcome)
    for (room, thread), outcomes in TABLE.items()
    for kind, outcome in zip(("rename", "tag", "complete", "reopen"), outcomes, strict=True)
]


@pytest.mark.parametrize(("room", "thread", "kind", "expected"), CASES)
def test_every_action_from_every_status(
    books: kit.Books, room: str, thread: str, kind: str, expected: str
) -> None:
    """A paused room works as an active one; an ended room refuses every change; main refuses
    every change; already so is unchanged."""
    decision = decided(books, actions(room, thread)[kind])
    if expected.startswith("thread."):
        event = written(decision)
        assert (event.type, event.stream) == (expected, f"thread:{room}/{thread}")
        assert (event.payload["room"], event.payload["thread"]) == (room, thread)
    elif expected.startswith("threads."):
        assert code(decision) == expected
    else:
        assert unchanged(decision) == expected


def test_the_refusals_say_what_and_why(books: kit.Books) -> None:
    assert refusal(decided(books, kit.complete("R-1", "main"))) == (
        "threads.main-fixed",
        409,
        "R-1/main is the room's main thread, so it can't be completed.",
    )
    assert refusal(decided(books, kit.rename("R-3", "was-open", "x"))) == (
        "threads.room-ended",
        409,
        "R-3 has ended, so its threads can't change.",
    )
    assert refusal(decided(books, kit.tag("1", "nope", add=("x",)))) == (
        "threads.not-found",
        404,
        "R-1 has no thread nope.",
    )
    assert refusal(decided(books, kit.rename("R-9", "main", "x")))[:2] == ("rooms.not-found", 404)


def test_a_thread_is_found_by_its_id_in_any_case_and_its_room_by_any_reference(
    books: kit.Books,
) -> None:
    assert written(decided(books, kit.rename("r-1", "OPEN-One", "Next"))).stream == (
        "thread:R-1/open-one"
    )
    assert written(decided(books, kit.rename("1", "open-one", "Next"))).payload["previous"] == (
        "Open one"
    )


def test_same_title_and_no_op_tags_are_unchanged(books: kit.Books) -> None:
    """Never silent: nothing is written, and the result says so."""
    assert unchanged(decided(books, kit.rename("R-1", "open-one", " Open  one "))) == (
        "R-1/open-one has that title already."
    )
    no_op = kit.tag("R-1", "open-one", add=("backend",), remove=("release",))
    assert unchanged(decided(books, no_op)) == "R-1/open-one has those tags already."


def test_a_retag_records_the_tags_after_and_what_changed(books: kit.Books) -> None:
    event = written(decided(books, kit.tag("R-1", "open-one", add=("release", "api"),
                                           remove=("backend",))))  # fmt: skip
    assert event.payload == {
        "room": "R-1",
        "thread": "open-one",
        "tags": ["api", "release"],
        "added": ["api", "release"],
        "removed": ["backend"],
        "via": "token",
    }


def test_if_match_names_the_revision(books: kit.Books) -> None:
    """The danger: a change applied to a view of the thread someone else has changed since."""
    thread = books.threads.book.threads[("R-1", "open-one")]
    current = kit.rename("R-1", "open-one", "Next", if_match=(thread.revision,))
    assert written(decided(books, current)).type == "thread.renamed"
    stale = kit.complete("R-1", "open-one", if_match=(thread.revision - 1,))
    assert refusal(decided(books, stale)) == (
        "threads.changed",
        412,
        f"R-1/open-one has changed since you read it: its revision is {thread.revision} now.",
    )
    assert decided(books, stale).error.extra == {"revision": thread.revision}  # type: ignore[union-attr]


def test_main_has_the_rooms_creation_as_its_revision(books: kit.Books) -> None:
    room = books.rooms.book.rooms["R-1"]
    stale = kit.rename("R-1", "main", "x", if_match=(room.created_seq + 1,))
    assert code(decided(books, stale)) == "threads.changed"
    current = kit.rename("R-1", "main", "x", if_match=(room.created_seq,))
    assert code(decided(books, current)) == "threads.main-fixed"


def test_reopening_counts_main_against_max_open(books: kit.Books) -> None:
    """R-1 has main and open-one open: a third is allowed at 3, refused at 2."""
    assert written(decided(books, kit.reopen("R-1", "done"), max_open=3)).type == (
        "thread.reopened"
    )
    assert refusal(decided(books, kit.reopen("R-1", "done"), max_open=2)) == (
        "threads.too-many-open", 409,
        "Can't reopen R-1/done: R-1 has 2 open threads (main, open-one), main included, and "
        "threads.max_open allows 2.")  # fmt: skip


def test_tags_meet_the_vocabulary_only_when_added(books: kit.Books) -> None:
    """Taking backend off the list never untags open-one, and a retag that keeps it works."""
    keep = kit.tag("R-1", "open-one", add=("release",))
    assert written(decided(books, keep, tags=["release"])).payload["tags"] == [
        "backend", "release"]  # fmt: skip
    unknown = kit.tag("R-1", "open-one", add=("ops",))
    assert refusal(decided(books, unknown, tags=["release", "infra"])) == (
        "threads.unknown-tag", 422,
        "ops isn't one of the tags threads.tags allows: release, infra.")  # fmt: skip


def test_max_tags_meets_only_a_change_that_adds(books: kit.Books) -> None:
    """open-one carries backend: adding a second past max_tags 1 is refused; swapping, or
    removing at 0, still works, since lowering a limit never blocks taking tags off."""
    more = kit.tag("R-1", "open-one", add=("release",))
    assert refusal(decided(books, more, max_tags=1)) == (
        "threads.too-many-tags", 422,
        "That gives R-1/open-one 2 tags, and threads.max_tags allows 1.")  # fmt: skip
    swap = kit.tag("R-1", "open-one", add=("release",), remove=("backend",))
    assert written(decided(books, swap, max_tags=1)).type == "thread.tagged"
    off = kit.tag("R-1", "open-one", remove=("backend",))
    assert written(decided(books, off, max_tags=0)).payload["tags"] == []


@pytest.mark.parametrize(("kind", "thread"), [("complete", "open-one"), ("reopen", "done")])
def test_a_required_reason(books: kit.Books, kind: str, thread: str) -> None:
    action = actions("R-1", thread)[kind]
    found = refusal(decided(books, action, reason_required=[kind]))
    gerund = "Completing" if kind == "complete" else "Reopening"
    assert found == (
        "threads.reason-required",
        422,
        f"{gerund} R-1/{thread} needs a reason: threads.reason_required lists {kind}.",
    )
    given = kit.complete("R-1", thread, reason=" Shipped ") if kind == "complete" else \
        kit.reopen("R-1", thread, reason=" Shipped ")  # fmt: skip
    assert written(decided(books, given, reason_required=[kind])).payload["reason"] == "Shipped"
    assert written(decided(books, actions("R-1", thread)[kind])).payload["reason"] is None


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        (kit.rename("R-1", "open-one", ""), "threads.bad-title"),
        (kit.rename("R-1", "open-one", "a\u202eb"), "threads.bad-title"),
        (kit.complete("R-1", "open-one", reason="\x1b"), "threads.bad-reason"),
        (kit.tag("R-1", "open-one", add=("Bad Tag",)), "threads.bad-tag"),
        (kit.tag("R-1", "open-one", remove=("x" * 25,)), "threads.bad-tag"),
    ],
)
def test_text_that_breaks_a_rule(books: kit.Books, action: ThreadAction, expected: str) -> None:
    assert refusal(decided(books, action))[:2] == (expected, 422)


def test_decide_is_pure(books: kit.Books) -> None:
    """The same inputs give equal answers, refusals included, and nothing is written."""
    before = books.store.reader.last_seq()
    for action in (kit.complete("R-1", "main"), kit.rename("R-1", "open-one", "Next"),
                   kit.reopen("R-1", "open-one")):  # fmt: skip
        assert decided(books, action) == decided(books, action)
    assert books.store.reader.last_seq() == before
