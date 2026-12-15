"""The threads' and messages' log records: the facts of each change and post, and never the words
people typed. The ledger keeps the words; the log keeps the facts."""

from pathlib import Path
from typing import cast

import pytest

from horkos.logs import KEYS, current_context, log_context
from horkos.rooms import Create, End, RoomError
from horkos.threads import ThreadChange
from tests.log_kit import Logs
from tests.threads import kit

TITLE = "Quokka-Zephyr checkout"
REASON = "Marmalade-Obsidian shipped"
TAG = "pelican-turmeric"
TEXT = "Narwhal-Saffron says the retry path needs a test"
KEY = "KEY-Gazelle-Cinnabar-4412"


def test_each_change_and_post_is_logged_with_its_facts(tmp_path: Path, logs: Logs) -> None:
    """The danger: a change no one can find in the log, or one logged without who and how."""
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        handle = books.threads.handle
        handle(kit.open_thread("R-1", "API"))
        handle(kit.rename("R-1", "api", "API v2"))
        handle(kit.tag("R-1", "api", add=("backend",)))
        handle(kit.complete("R-1", "api", reason="Done"))
        handle(kit.reopen("R-1", "api"))
        posted = handle(kit.post("R-1", "api", "Hello there"))
    for name, verb in (("threads.opened", "Opened"), ("threads.renamed", "Renamed"),
                       ("threads.tagged", "Retagged"), ("threads.completed", "Completed"),
                       ("threads.reopened", "Reopened")):  # fmt: skip
        record = logs.one(name)
        assert (record["level"], record["message"]) == ("info", f"{verb} R-1/api, by dana.")
        assert record["fields"] == {"room": "R-1", "thread": "api", "by": "dana", "via": "token",
                                    "has_reason": name == "threads.completed"}  # fmt: skip
    assert posted.posted is not None
    message = f"M-{posted.posted.seq}"
    record = logs.one("messages.posted")
    assert record["message"] == f"Posted {message} to R-1/api, by dana."
    assert record["fields"] == {"room": "R-1", "thread": "api", "message": message, "by": "dana",
                                "via": "token", "chars": 11, "files": 0}  # fmt: skip


def test_no_record_holds_a_title_a_reason_a_tag_a_text_or_a_key(tmp_path: Path, logs: Logs) -> None:
    """The danger: what people typed, or a retry key, copied into log files that are kept for
    weeks, shared in bug reports, and read by anyone debugging."""

    def broken(change: ThreadChange) -> None:
        raise RuntimeError("the live view fell over")

    with kit.books_in(tmp_path, tags=[TAG], reason_required=["complete"]) as books:
        books.rooms.handle(Create(**kit.WHO))
        books.threads.subscribe(broken)
        handle = books.threads.handle
        opened = kit.open_thread("R-1", TITLE, tags=(TAG,), key=f"threads.open:{KEY}")
        handle(opened)
        handle(opened)  # A retry: unchanged.
        handle(kit.post("R-1", "main", TEXT, key=f"messages.post:{KEY}"))
        handle(kit.post("R-1", "main", TEXT, key=f"messages.post:{KEY}"))
        refusals = [
            kit.open_thread("R-1", TITLE + " v2", key=f"threads.open:{KEY}"),
            kit.open_thread("R-1", TITLE, tags=(TAG + "-x",)),
            kit.rename("R-1", "quokka-zephyr-checkout", TITLE + "\u202e"),
            kit.complete("R-1", "quokka-zephyr-checkout"),
            kit.complete("R-1", "quokka-zephyr-checkout", reason=REASON + "\x07"),
            kit.post("R-1", "main", TEXT + " v2", key=f"messages.post:{KEY}"),
            kit.post("R-1", "main", TEXT + "\x1b[2J"),
        ]
        for action in refusals:
            with pytest.raises(RoomError):
                handle(action)
        handle(kit.complete("R-1", "quokka-zephyr-checkout", reason=REASON))
        handle(kit.reopen("R-1", "quokka-zephyr-checkout", reason=REASON))
        handle(kit.tag("R-1", "quokka-zephyr-checkout", remove=(TAG,)))
        books.rooms.handle(End(**kit.WHO, room="R-1", reason="Done"))
        with pytest.raises(RoomError):
            handle(kit.post("R-1", "main", TEXT))
    assert len(logs.events("threads.listener_failed")) == 5
    everything = logs.text + "\n".join(str(each) for each in logs.files())
    for word in ("Quokka", "Zephyr", "Marmalade", "Obsidian", "pelican", "Turmeric", "turmeric",
                 "Narwhal", "Saffron", "Gazelle", "Cinnabar"):  # fmt: skip
        assert word not in everything, word
    failed = cast(dict[str, object], logs.events("threads.listener_failed")[0]["fields"])
    assert (failed["room"], failed["thread"]) == ("R-1", "quokka-zephyr-checkout")


def test_a_thread_is_part_of_a_records_context() -> None:
    """The routes enter log_context(room=..., thread=...): every record inside names both."""
    with log_context(room="R-1", thread="checkout-api"):
        assert current_context() == {"room": "R-1", "thread": "checkout-api"}
    assert KEYS.index("thread") == KEYS.index("room") + 1
