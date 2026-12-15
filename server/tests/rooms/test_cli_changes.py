"""horkos rooms new, rename, pause, resume and end against a live room: each result line, the
next step, and the exit codes: 0 for done or unchanged, 1 for not found or no server, 4 for a
refusal by a rule."""

import json
from collections.abc import Generator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from tests.access.live import Live, live_room

runner = CliRunner()


@pytest.fixture
def live(tmp_path: Path) -> Generator[Live]:
    with live_room(tmp_path) as room:
        yield room


def horkos(live: Live, *args: str, stdin: str = "") -> tuple[int, str, str]:
    result = runner.invoke(app, ["--color=never", *args, "--config", str(live.config)],
                           input=stdin)  # fmt: skip
    return result.exit_code, result.stdout, result.stderr


def test_new_opens_a_room(live: Live) -> None:
    opened = "Opened R-1, Search tuning, active. Run horkos rooms to see every room.\n"
    assert horkos(live, "rooms", "new", "--title", "Search tuning") == (0, opened, "")
    code, out, _ = horkos(live, "rooms", "new", "--paused")
    assert (code, out) == (0, "Opened R-2, Room 2, paused. Run horkos rooms resume R-2 to make it "
                              "active.\n")  # fmt: skip


def test_new_beyond_max_active_is_refused_with_4(live: Live) -> None:
    """A second active room is refused by the rule, naming the active one and the ways out."""
    horkos(live, "rooms", "new")
    code, out, err = horkos(live, "rooms", "new", "--title", "Search tuning")
    assert (code, out) == (4, "")
    assert err.splitlines() == [
        "error: Can't open an active room: 1 room is active already (R-1), and rooms.max_active "
        "allows 1.",
        "fix: pause or end an active room first, open the room paused, or raise "
        "rooms.max_active in horkos.yaml.",
        "code: rooms.too-many-active",
    ]


def test_rename_changed_and_unchanged(live: Live) -> None:
    horkos(live, "rooms", "new", "--title", "Search tuning")
    assert horkos(live, "rooms", "rename", "1", "Search ranking")[:2] == (
        0, "Renamed R-1 to Search ranking.\n")  # fmt: skip
    assert horkos(live, "rooms", "rename", "r-1", " Search  ranking ")[:2] == (
        0, "R-1 has that title already.\n")  # fmt: skip


def test_pause_resume_and_end(live: Live) -> None:
    """Each change says what it did and the next step; a repeat says it's already so, exit 0."""
    horkos(live, "rooms", "new", "--title", "Docs")
    assert horkos(live, "rooms", "pause", "R-1", "--reason", "Lunch")[:2] == (
        0, "Paused R-1, Docs. Run horkos rooms resume R-1 to resume it.\n")  # fmt: skip
    assert horkos(live, "rooms", "pause", "1")[:2] == (0, "R-1 is paused already.\n")
    assert horkos(live, "rooms", "resume", "r-1")[:2] == (
        0, "Resumed R-1, Docs. Run horkos rooms pause R-1 to pause it.\n")  # fmt: skip
    assert horkos(live, "rooms", "resume", "R-1")[:2] == (0, "R-1 is active already.\n")
    assert horkos(live, "rooms", "end", "R-1", "--reason", "Shipped", "--yes")[:2] == (
        0, "Ended R-1, Docs. Run horkos rooms show R-1 to read its history.\n")  # fmt: skip
    assert horkos(live, "rooms", "end", "R-1")[:2] == (0, "R-1 has ended already.\n")


def test_resuming_an_ended_room_is_refused_with_4(live: Live) -> None:
    horkos(live, "rooms", "new")
    horkos(live, "rooms", "end", "1", "--reason", "Done", "--yes")
    code, _, err = horkos(live, "rooms", "resume", "R-1")
    assert code == 4
    assert err.splitlines()[0] == "error: R-1 has ended, so it can't be resumed."
    assert "code: rooms.ended" in err


@pytest.mark.parametrize("args", [["rename", "R-9", "x"], ["pause", "R-9"], ["end", "9"]])
def test_a_missing_room_exits_1(live: Live, args: list[str]) -> None:
    code, _, err = horkos(live, "rooms", *args)
    assert code == 1
    assert err.splitlines()[0] == f"error: There's no room {args[1]}."
    assert "code: rooms.not-found" in err


def test_a_change_as_json(live: Live) -> None:
    horkos(live, "rooms", "new", "--title", "Docs")
    code, out, _ = horkos(live, "rooms", "pause", "R-1", "--json")
    document = json.loads(out)
    assert code == 0
    assert set(document) == {"command", "ok", "changed", "room", "summary"}
    assert (document["command"], document["ok"], document["changed"]) == (
        "horkos rooms pause", True, True)  # fmt: skip
    assert document["room"]["status"] == "paused"
    assert document["summary"] == "Paused R-1, Docs."
    again = json.loads(horkos(live, "rooms", "pause", "R-1", "--json")[1])
    assert (again["changed"], again["summary"]) == (False, "R-1 is paused already.")
    made = json.loads(horkos(live, "rooms", "new", "--paused", "--json")[1])
    assert (made["changed"], made["room"]["id"]) == (True, "R-2")


def test_ending_as_json_needs_yes(live: Live) -> None:
    """--json has no one to ask, so ending a room for good needs --yes: a usage error."""
    horkos(live, "rooms", "new")
    code, out, _ = horkos(live, "rooms", "end", "R-1", "--reason", "Done", "--json")
    assert code == 2
    assert json.loads(out)["error"] == "--json can't ask before writing."
