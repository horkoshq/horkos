"""A thread's lifecycle history: newest first, from its own stream, with each entry's facts."""

from pathlib import Path

from horkos.rooms import Create
from horkos.threads.history import thread_history
from tests.threads import kit


def test_history_lists_the_lifecycle_newest_first_and_pages(tmp_path: Path) -> None:
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        handle = books.threads.handle
        handle(kit.open_thread("R-1", "API", tags=("backend",)))
        handle(kit.post("R-1", "api", "Not in the history"))
        handle(kit.rename("R-1", "api", "API v2"))
        handle(kit.tag("R-1", "api", add=("release",), remove=("backend",)))
        handle(kit.complete("R-1", "api", reason="Shipped"))
        thread = books.threads.book.threads[("R-1", "api")]
        page = thread_history(books.store.reader, thread, 2)
        older = thread_history(books.store.reader, thread, 2, page.cursor)
        main = books.threads.book.thread(books.rooms.book, "R-1", "main", "Main")
        assert main is not None
        assert thread_history(books.store.reader, main).entries == ()
    kinds = [e["type"] for e in (*page.entries, *older.entries)]
    assert kinds == ["thread.completed", "thread.tagged", "thread.renamed", "thread.opened"]
    assert older.cursor is None
    completed, tagged = page.entries
    assert completed["reason"] == "Shipped"
    assert (tagged["tags"], tagged["added"], tagged["removed"]) == (
        ["release"], ["release"], ["backend"])  # fmt: skip
    renamed, opened = older.entries
    assert (renamed["title"], renamed["previous"]) == ("API v2", "API")
    assert (opened["title"], opened["tags"], opened["by"], opened["via"]) == (
        "API", ["backend"], "dana", "token")  # fmt: skip
    assert str(opened["at"]).endswith("Z")
