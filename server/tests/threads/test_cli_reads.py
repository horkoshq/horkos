"""horkos threads, threads show and horkos read: read from the ledger with no server running,
shown exactly as the server would hold them, and printed so no text can drive the terminal."""

import json
from collections.abc import Generator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.json_data import JsonData
from horkos.ledger import NewEvent
from horkos.rooms import Create, End
from tests.files import records_kit
from tests.server.kit import write_config
from tests.threads import kit

runner = CliRunner()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project's horkos.yaml; its ledger, once made, is state/ledger.db beside it."""
    return write_config(tmp_path)


@pytest.fixture
def books(project: Path) -> Generator[kit.Books]:
    """The project's rooms and threads, written straight to its ledger, as a stopped server left
    them: R-1 with main, api (tagged backend) and done (completed)."""
    (project.parent / "state").mkdir(exist_ok=True)
    with kit.books_in(project.parent / "state") as found:
        found.rooms.handle(Create(**kit.WHO))
        found.threads.handle(kit.open_thread("R-1", "API", tags=("backend",)))
        found.threads.handle(kit.open_thread("R-1", "Done"))
        found.threads.handle(kit.complete("R-1", "done", reason="Shipped"))
        yield found


def horkos(project: Path, *args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["--color=never", *args, "--config", str(project)])
    return result.exit_code, result.stdout, result.stderr


def test_no_ledger_yet_means_no_active_room(project: Path) -> None:
    code, _, err = horkos(project, "threads")
    assert (code, err.splitlines()[0]) == (
        2,
        "error: Which room? --room defaults to the only active room, and no room is active.",
    )


def test_the_list_hides_completed_threads_unless_asked(project: Path, books: kit.Books) -> None:
    books.threads.handle(kit.post("R-1", "api", "Hello"))
    code, out, _ = horkos(project, "threads")
    lines = out.splitlines()
    assert code == 0
    assert lines[0].split() == ["·", "open", "main", "Main"]
    assert lines[1].strip() == "no messages yet"
    assert lines[2].split() == ["✓", "open", "api", "API"]
    assert lines[3].strip() == "tags: backend"
    assert lines[4].strip().startswith("last M-")
    assert lines[4].endswith(", by dana")
    assert lines[-1] == ("2 threads in R-1: 2 open, 1 completed. Run horkos threads --room R-1 "
                         "--all to show completed ones.")  # fmt: skip
    _, everything, _ = horkos(project, "threads", "--all", "--room", "1")
    assert "done  Done" in everything.replace("   ", "  ")
    assert everything.splitlines()[-1].startswith("3 threads in R-1: 2 open, 1 completed. Run")
    _, tagged, _ = horkos(project, "threads", "--tag", "backend")
    assert tagged.splitlines()[0].split() == ["✓", "open", "api", "API"]


def test_the_list_as_json(project: Path, books: kit.Books) -> None:
    code, out, _ = horkos(project, "threads", "--all", "--json")
    document = json.loads(out)
    assert code == 0
    assert set(document) == {"command", "ok", "room", "threads", "counts", "hidden"}
    assert [t["id"] for t in document["threads"]] == ["main", "api", "done"]
    assert (document["counts"], document["hidden"]) == ({"open": 2, "completed": 1}, 0)


def test_show_gives_the_facts_and_the_history(project: Path, books: kit.Books) -> None:
    books.threads.handle(kit.rename("R-1", "done", "Done and dusted"))
    code, out, _ = horkos(project, "threads", "show", "R-1/done")
    lines = out.splitlines()
    assert code == 0
    assert lines[0].split() == ["Thread", "R-1/done"]
    assert lines[2].startswith("Status         completed, since ")
    assert lines[2].endswith(", by dana (token): Shipped")
    assert lines[3].split() == ["Tags", "none"]
    assert lines[6].split() == ["Last", "message", "none", "yet"]
    history = lines[lines.index("History, newest first") + 1 :]
    assert history[0].endswith("from Done to Done and dusted, by dana (token)")
    assert "renamed" in history[0]
    assert "completed" in history[1]
    assert history[1].endswith("by dana (token): Shipped")
    assert history[2].endswith("as Done, by dana (token)")
    document = json.loads(horkos(project, "threads", "show", "done", "--json")[1])
    assert (document["thread"]["title"], len(document["entries"])) == ("Done and dusted", 3)


def test_show_main_points_to_read(project: Path, books: kit.Books) -> None:
    code, out, _ = horkos(project, "threads", "show", "main")
    assert code == 0
    assert out.splitlines()[-1] == ("main is the room's own conversation: it has no history of "
                                    "its own. Run horkos read --room R-1 to read it.")  # fmt: skip


def test_show_a_missing_thread_or_room_exits_1(project: Path, books: kit.Books) -> None:
    code, _, err = horkos(project, "threads", "show", "nope")
    assert (code, err.splitlines()[-1]) == (1, "code: threads.not-found")
    code, _, err = horkos(project, "threads", "show", "R-9/main")
    assert (code, err.splitlines()[-1]) == (1, "code: rooms.not-found")


def test_read_prints_a_page_oldest_to_newest_with_the_before_above(
    project: Path, books: kit.Books
) -> None:
    seqs: list[int] = []
    for number in range(5):
        done = books.threads.handle(kit.post("R-1", "main", f"Message {number}\n  indented"))
        assert done.posted is not None
        seqs.append(done.posted.seq)
    code, out, _ = horkos(project, "read", "--limit", "2")
    lines = out.splitlines()
    assert code == 0
    assert lines[0] == (f"Older messages in R-1/main. Run horkos read --room R-1 --thread main "
                        f"--before M-{seqs[3]} to read them.")  # fmt: skip
    assert lines[1].split()[1] == f"M-{seqs[3]}"
    assert lines[1].endswith("by dana (token)")
    assert lines[2:4] == ["  Message 3", "    indented"]
    assert lines[4].split()[1] == f"M-{seqs[4]}"
    assert lines[-1] == "2 messages in R-1/main, oldest first."
    _, older, _ = horkos(project, "read", "--limit", "2", "--before", f"m-{seqs[3]}")
    assert [line.split()[1] for line in older.splitlines() if " M-" in line[:8]] == [
        f"M-{seqs[1]}", f"M-{seqs[2]}"]  # fmt: skip
    _, first, _ = horkos(project, "read", "--before", str(seqs[0]))
    assert first == (f"No messages before {seqs[0]} in R-1/main. Run horkos post --room R-1 "
                     '--thread main "<text>" to post one.\n')  # fmt: skip
    document = json.loads(horkos(project, "read", "--limit", "2", "--json")[1])
    assert [m["seq"] for m in document["messages"]] == seqs[3:]
    assert document["before"] == f"M-{seqs[3]}"
    assert horkos(project, "read", "--before", "R-3")[0] == 2


def test_read_json_shows_a_messages_files_with_no_server(project: Path, books: kit.Books) -> None:
    """A script reading a thread with the server stopped must see the same attachments the API
    shows, from the ledger alone: the file store is never opened or swept by a read."""
    files = records_kit.services(books.store, project.parent / "store", 1000, books.clock).files
    record = files.handle(records_kit.record("R-1", records_kit.stored("abc", "bug.png"))).record
    books.threads.file_book = lambda: files.book
    books.threads.handle(kit.post("R-1", "main", "See this", files=(record.id,)))
    document = json.loads(horkos(project, "read", "--json")[1])
    (shown,) = document["messages"][0]["files"]
    assert (shown["id"], shown["name"], shown["room"]) == (record.id, "bug.png", "R-1")
    assert not (project.parent / "state" / "files").exists()


def test_read_shows_a_hand_made_escape_as_its_code_point(project: Path, books: kit.Books) -> None:
    """The danger: a ledger written by something else, holding ESC sequences that clear the
    screen or set the window title, printed raw into the operator's terminal."""
    payload: dict[str, JsonData] = {
        "room": "R-1",
        "thread": "main",
        "text": "hi\x1b[2J\x1b]0;pwned\x07\u202e",
        "via": "token",
    }
    books.store.append(NewEvent("messages:R-1/main", "message.posted", "eve", payload))
    code, out, _ = horkos(project, "read")
    assert code == 0
    assert "\x1b" not in out
    assert "\u202e" not in out
    assert "  hi[U+001B][2J[U+001B]]0;pwned[U+0007][U+202E]" in out.splitlines()


def test_reads_name_the_room_of_a_thread_and_work_after_the_room_ended(
    project: Path, books: kit.Books
) -> None:
    books.threads.handle(kit.post("R-1", "api", "Before the end"))
    books.rooms.handle(End(**kit.WHO, room="R-1", reason="Done"))
    assert horkos(project, "threads", "--room", "R-1", "--all")[0] == 0
    code, out, _ = horkos(project, "read", "--thread", "R-1/api")
    assert code == 0
    assert "  Before the end" in out.splitlines()
    assert horkos(project, "read")[0] == 2  # No active room: --room is needed.


def test_show_a_retag_a_last_message_and_older_history(project: Path, books: kit.Books) -> None:
    for tag in ("a", "b", "c"):
        books.threads.handle(kit.tag("R-1", "api", add=(tag,)))
    books.threads.handle(kit.tag("R-1", "api", remove=("a", "b", "backend", "c")))
    done = books.threads.handle(kit.post("R-1", "api", "Hi"))
    assert done.posted is not None
    _, out, _ = horkos(project, "threads", "show", "api", "--limit", "2")
    lines = out.splitlines()
    assert lines[6].startswith(f"Last message   M-{done.posted.seq}, ")
    assert lines[6].endswith(", by dana (token)")
    history = lines[lines.index("History, newest first") + 1 :]
    assert history[0].endswith("tagged  to no tags, by dana (token)")
    assert history[1].endswith("tagged  to a, b, backend, c, by dana (token)")
    assert history[-1].startswith("2 entries shown. Run horkos ledger list --stream "
                                  "thread:R-1/api --before ")  # fmt: skip


def test_reads_with_a_ledger_and_no_config_use_the_defaults(
    project: Path, books: kit.Books
) -> None:
    ledger = str(project.parent / "state" / "ledger.db")
    result = runner.invoke(app, ["--color=never", "threads", "--ledger", ledger])
    assert result.exit_code == 0
    assert result.stdout.splitlines()[0].split() == ["·", "open", "main", "Main"]


def test_an_impossible_history_stops_a_read(project: Path, books: kit.Books) -> None:
    payload: dict[str, JsonData] = {
        "room": "R-1",
        "thread": "api",
        "title": "x",
        "tags": [],
        "via": "token",
    }
    books.store.append(NewEvent("thread:R-1/api", "thread.opened", "eve", payload))
    code, _, err = horkos(project, "threads")
    assert code == 1
    assert "it opens R-1/api again" in err
    assert err.splitlines()[-1] == "code: threads.bad-history"


def test_read_prints_each_attachment_under_its_message_safely(
    project: Path, books: kit.Books
) -> None:
    """The danger: attachments a reader never sees, or a file name, text a person typed, holding
    an ESC or a bidi control that drives the operator's terminal."""
    files = records_kit.services(books.store, project.parent / "store", 10**6, books.clock).files
    shot = files.handle(records_kit.record("R-1", records_kit.stored("a" * 49357, "shot.png")))
    named = records_kit.stored("b" * 2150, "trace\x1b[2J‮.txt")
    trace = files.handle(records_kit.record("R-1", named))
    books.threads.file_book = lambda: files.book
    books.threads.handle(kit.post("R-1", "main", "The retry path fails here.",
                                  files=(shot.record.id, trace.record.id)))  # fmt: skip
    code, out, _ = horkos(project, "read")
    lines = out.splitlines()
    assert code == 0
    assert lines[1:4] == [
        "  The retry path fails here.",
        f"  ↳ {shot.record.id}  shot.png  ·  image, 48.2 KiB",
        f"  ↳ {trace.record.id}  trace[U+001B][2J[U+202E].txt  ·  image, 2.1 KiB",
    ]
    assert "\x1b" not in out
    assert f"  -> {shot.record.id}  shot.png  |  image, 48.2 KiB" in horkos(
        project, "read", "--ascii")[1].splitlines()  # fmt: skip


def test_read_shows_a_file_with_no_record(project: Path, books: kit.Books) -> None:
    """The danger: a ledger changed by hand, naming a file no record holds, crashing a read or
    showing nothing where the attachment should be."""
    payload: dict[str, JsonData] = {"room": "R-1", "thread": "main", "text": "See", "via": "token",
                                    "files": [9999]}  # fmt: skip
    books.store.append(NewEvent("messages:R-1/main", "message.posted", "eve", payload, 2))
    assert "  ↳ F-9999  (no record)" in horkos(project, "read")[1].splitlines()
    document = json.loads(horkos(project, "read", "--json")[1])
    assert document["messages"][0]["files"] == [{"id": "F-9999", "seq": 9999, "missing": True}]
