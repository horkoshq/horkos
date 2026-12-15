"""Books for the decide tests, made through the real services on a real ledger:

    R-1  active   main; open-one, open, tagged backend; done, completed
    R-2  paused   main; paused-talk, open
    R-3  ended    main; was-open, open when the room ended; was-done, completed before

so every action can be tried from every status, on main, and in every status of room.
"""

from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from horkos.files import FileBook
from horkos.ledger import NewEvent, StoredEvent
from horkos.rooms import Create, End, Pause
from horkos.threads import Decision, Refused, Unchanged, Write, decide
from horkos.threads.actions import ThreadAction
from tests.threads import kit

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)


@contextmanager
def three_rooms(folder: Path, **threads: Any) -> Generator[kit.Books]:
    """R-1 active, R-2 paused and R-3 ended, each with the threads above."""
    with kit.books_in(folder, **threads) as books:
        for _ in range(3):
            books.rooms.handle(Create(**kit.WHO))
        handle = books.threads.handle
        handle(kit.open_thread("R-1", "Open one", tags=("backend",)))
        handle(kit.open_thread("R-1", "Done"))
        handle(kit.complete("R-1", "done"))
        handle(kit.open_thread("R-2", "Paused talk"))
        handle(kit.open_thread("R-3", "Was open"))
        handle(kit.open_thread("R-3", "Was done"))
        handle(kit.complete("R-3", "was-done"))
        books.rooms.handle(Pause(**kit.WHO, room="R-2"))
        books.rooms.handle(End(**kit.WHO, room="R-3", reason="Done"))
        yield books


def decided(books: kit.Books, action: ThreadAction, previous: StoredEvent | None = None,
            messages: dict[str, Any] | None = None, files: FileBook = kit.NO_FILES,
            **threads: Any) -> Decision:  # fmt: skip
    """What decide makes of `action` on the books and `files`, with these settings."""
    found = kit.settings(messages, **threads)
    return decide(books.rooms.book, books.threads.book, action, found, NOW, previous, files=files)


def refusal(decision: Decision) -> tuple[str, int, str]:
    """A refusal's code, status and message; fails the test for anything else."""
    assert isinstance(decision, Refused), decision
    return decision.error.code, decision.error.status, decision.error.what


def code(decision: Decision) -> str:
    return refusal(decision)[0]


def unchanged(decision: Decision) -> str:
    assert isinstance(decision, Unchanged), decision
    return decision.message


def written(decision: Decision) -> NewEvent:
    assert isinstance(decision, Write), decision
    return decision.event
