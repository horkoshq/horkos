"""horkos rooms and horkos rooms show: read from the ledger, with or without a server, and shown
exactly as the server would hold them."""

import json
from collections.abc import Generator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.ledger import LedgerStore, NewEvent
from horkos.rooms import RoomService, load_book
from tests.rooms.kit import ZONE, FakeClock, create, end, pause, rename, resume, settings
from tests.server.kit import write_config

runner = CliRunner()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project's horkos.yaml; its ledger, once made, is state/ledger.db beside it."""
    return write_config(tmp_path)


@pytest.fixture
def rooms(project: Path) -> Generator[RoomService]:
    """The project's rooms, written straight to its ledger, as a stopped server left them."""
    (project.parent / "state").mkdir(exist_ok=True)
    clock = FakeClock()
    store = LedgerStore.create(project.parent / "state" / "ledger.db", clock=clock)
    try:
        yield RoomService(store, settings(max_active=2), clock, ZONE, load_book(store.reader))
    finally:
        store.close()


def horkos(project: Path, *args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["--color=never", *args, "--config", str(project)])
    return result.exit_code, result.stdout, result.stderr


def three(rooms: RoomService) -> None:
    """R-1 ended, R-2 paused with a reason, R-3 active."""
    for each in (create(title="Search tuning"), create(title="Checkout", paused=True),
                 create(title="Docs")):  # fmt: skip
        rooms.handle(each)
    rooms.handle(rename("2", "Checkout redesign"))
    rooms.handle(pause("R-1", reason="Waiting on keys"))
    rooms.handle(end("R-1", reason="Merged into R-3"))
    rooms.handle(pause("R-3", reason="Lunch"))
    rooms.handle(resume("R-3"))


def test_no_ledger_yet_means_no_rooms(project: Path) -> None:
    """Before the server first starts there's no ledger: that's no rooms, not an error."""
    code, out, _ = horkos(project, "rooms")
    assert (code, out) == (0, "No rooms yet. Run horkos rooms new to open one.\n")


def test_the_list_hides_ended_rooms_unless_asked(project: Path, rooms: RoomService) -> None:
    """Active first, then paused; an ended room is counted, and --all shows it."""
    three(rooms)
    code, out, _ = horkos(project, "rooms")
    lines = out.splitlines()
    assert code == 0
    assert lines[0].split() == ["✓", "active", "R-3", "Docs"]
    assert lines[1].strip().startswith("since ")
    assert lines[1].endswith(", by dana (token)")
    assert lines[2].split() == ["·", "paused", "R-2", "Checkout", "redesign"]
    assert lines[-1] == ("2 rooms: 1 active, 1 paused. 1 ended room is hidden. Run horkos rooms "
                         "--all to show it.")  # fmt: skip
    _, everything, _ = horkos(project, "rooms", "--all")
    assert "R-1  Search tuning" in everything
    assert everything.splitlines()[-1] == "3 rooms: 1 active, 1 paused, 1 ended."


def test_several_hidden_rooms_are_counted(project: Path, rooms: RoomService) -> None:
    for each in ("1", "2"):
        rooms.handle(create(title=f"Room {each}"))
        rooms.handle(end(each, reason="Done"))
    _, out, _ = horkos(project, "rooms")
    assert out.splitlines()[-1] == ("0 rooms: 0 active, 0 paused. 2 ended rooms are hidden. Run "
                                    "horkos rooms --all to show them.")  # fmt: skip


def test_the_list_as_json(project: Path, rooms: RoomService) -> None:
    three(rooms)
    code, out, _ = horkos(project, "rooms", "--json")
    document = json.loads(out)
    assert code == 0
    assert set(document) == {"command", "ok", "rooms", "counts", "hidden"}
    assert (document["command"], document["ok"], document["hidden"]) == ("horkos rooms", True, 1)
    assert document["counts"] == {"active": 1, "paused": 1, "ended": 1}
    assert [room["id"] for room in document["rooms"]] == ["R-3", "R-2"]
    assert document["rooms"][1]["changed"]["by"] == "dana"
    every = json.loads(horkos(project, "rooms", "--all", "--json")[1])
    assert (every["hidden"], len(every["rooms"])) == (0, 3)


def test_show_gives_the_facts_and_the_history(project: Path, rooms: RoomService) -> None:
    three(rooms)
    code, out, _ = horkos(project, "rooms", "show", "r-1")
    lines = out.splitlines()
    assert code == 0
    assert lines[0].split() == ["Room", "R-1"]
    assert lines[1].split(maxsplit=1) == ["Title", "Search tuning"]
    assert lines[2].startswith("Status     ended, since ")
    assert lines[2].endswith(", by dana (token): Merged into R-3")
    assert "History, newest first" in lines
    history = lines[lines.index("History, newest first") + 1 :]
    assert [line.split()[6] for line in history] == ["ended", "paused", "created"]
    assert history[0].endswith("by dana (token): Merged into R-3")
    _, renamed, _ = horkos(project, "rooms", "show", "2")
    assert "from Checkout to Checkout redesign, by dana (token)" in renamed


def test_show_as_json_and_with_a_cursor(project: Path, rooms: RoomService) -> None:
    """A long history says how to read the rest, with the ledger's own paging."""
    three(rooms)
    document = json.loads(horkos(project, "rooms", "show", "R-1", "--json")[1])
    assert set(document) == {"command", "ok", "room", "entries", "cursor"}
    assert document["room"]["status"] == "ended"
    assert [entry["type"] for entry in document["entries"]] == [
        "room.ended", "room.paused", "room.created"]  # fmt: skip
    _, out, _ = horkos(project, "rooms", "show", "R-1", "--limit", "1")
    cursor = json.loads(horkos(project, "rooms", "show", "R-1", "--limit", "1", "--json")[1])
    assert out.splitlines()[-1] == (f"1 entries shown. Run horkos ledger list --stream room:R-1 "
                                    f"--before {cursor['cursor']} for older ones.")  # fmt: skip


def test_show_of_a_missing_room(project: Path, rooms: RoomService) -> None:
    code, _, err = horkos(project, "rooms", "show", "R-9")
    assert code == 1
    assert err.splitlines()[:2] == ["error: There's no room R-9.", "fix: run horkos rooms --all "
                                    "to list every room, with its id and number."]  # fmt: skip
    assert "rooms.not-found" in err


def test_an_impossible_history_is_refused(project: Path, rooms: RoomService) -> None:
    """The CLI never guesses a room's state any more than the server does."""
    rooms.store.append(NewEvent("room:R-9", "room.paused", "dana", {"reason": None, "via": "x"}))
    code, _, err = horkos(project, "rooms")
    assert code == 1
    assert "The ledger's room history is impossible at event 1" in err
    assert "rooms.bad-history" in err
