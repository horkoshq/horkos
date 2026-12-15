"""horkos threads new, rename, tag, complete and reopen, and horkos post, against a live room: each
result line and next step, the --room default and its refusal, --json, and the exit codes: 0 for
done or unchanged, 1 for not found or no server, 2 for usage, 4 for a refusal by a rule."""

import json
from collections.abc import Generator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.rooms import Create
from horkos.server.context import CONTEXT
from tests.access.live import Live, live_room

runner = CliRunner()


@pytest.fixture
def live(tmp_path: Path) -> Generator[Live]:
    with live_room(tmp_path) as room:
        room.app[CONTEXT].rooms.handle(Create(by="dana", via="token"))
        yield room


def horkos(live: Live, *args: str, stdin: str | None = None) -> tuple[int, str, str]:
    result = runner.invoke(app, ["--color=never", *args, "--config", str(live.config)],
                           input=stdin)  # fmt: skip
    return result.exit_code, result.stdout, result.stderr


def test_new_shows_the_made_id_and_the_next_step(live: Live) -> None:
    """Nobody has to guess the id a title made."""
    assert horkos(live, "threads", "new", "Checkout API", "--tag", "backend")[:2] == (
        0, 'Opened R-1/checkout-api, Checkout API. Run horkos post --room R-1 --thread '
           'checkout-api "<text>" to post in it.\n')  # fmt: skip
    code, out, _ = horkos(live, "threads", "new", "Checkout API")
    assert (code, out.split(",")[0]) == (0, "Opened R-1/checkout-api-2")
    code, out, err = horkos(live, "threads", "new", "Docs", "--id", "checkout-api")
    assert (code, out) == (4, "")
    assert err.splitlines() == [
        "error: R-1 has a thread checkout-api already: ids are never reused, even after a thread "
        "is completed.",
        "fix: give another id, or leave id out to have one made from the title.",
        "code: threads.id-taken",
    ]


def test_rename_tag_complete_and_reopen(live: Live) -> None:
    horkos(live, "threads", "new", "API", "--tag", "backend")
    steps = [
        (["rename", "api", "API v2"], "Renamed R-1/api to API v2.\n"),
        (["rename", "R-1/API", "API v2"], "R-1/api has that title already.\n"),
        (["tag", "api", "--add", "release", "--remove", "backend"], "Retagged R-1/api: release.\n"),
        (["tag", "api", "--add", "release", "--remove", "backend"],
         "R-1/api has those tags already.\n"),
        (["tag", "api", "--remove", "release"], "Retagged R-1/api: no tags.\n"),
        (["complete", "api", "--reason", "Shipped"],
         "Completed R-1/api. Run horkos threads reopen R-1/api to reopen it.\n"),
        (["complete", "api"], "R-1/api is completed already.\n"),
        (["reopen", "api", "--room", "R-1"],
         'Reopened R-1/api. Run horkos post --room R-1 --thread api "<text>" to post in it.\n'),
        (["reopen", "api"], "R-1/api is open already.\n"),
    ]  # fmt: skip
    for args, expected in steps:
        assert horkos(live, "threads", *args)[:2] == (0, expected), args


def test_refusals_exit_4_and_a_missing_thread_1(live: Live) -> None:
    code, _, err = horkos(live, "threads", "complete", "main")
    assert code == 4
    assert err.splitlines()[:2] == [
        "error: R-1/main is the room's main thread, so it can't be completed.",
        "fix: open a thread for one topic; main is the room's own conversation.",
    ]
    code, _, err = horkos(live, "threads", "rename", "R-1/nope", "x")
    assert (code, err.splitlines()[-1]) == (1, "code: threads.not-found")


def test_usage_errors_exit_2(live: Live) -> None:
    assert horkos(live, "threads", "tag", "main")[0] == 2
    assert horkos(live, "threads", "tag", "main", "--add", "a", "--remove", "a")[0] == 2
    code, _, err = horkos(live, "threads", "rename", "R-1/api", "x", "--room", "R-2")
    assert (code, err.splitlines()[0]) == (
        2, "error: The thread names the room R-1, and --room names R-2.")  # fmt: skip


def test_room_defaults_to_the_only_active_one_and_refuses_otherwise(live: Live) -> None:
    live.app[CONTEXT].rooms.handle(Create(by="dana", via="token", paused=True))
    assert horkos(live, "post", "Hello")[0] == 0  # R-2 is paused: R-1 is the only active room.
    live.app[CONTEXT].rooms.settings = live.app[CONTEXT].rooms.settings.model_copy(
        update={"max_active": 2})  # fmt: skip
    live.app[CONTEXT].rooms.handle(Create(by="dana", via="token"))
    code, _, err = horkos(live, "post", "Hello")
    assert (code, err.splitlines()) == (2, [
        "error: Which room? --room defaults to the only active room, and 2 rooms are active "
        "(R-1, R-3).",
        "fix: give one with --room, such as --room R-1.",
        "code: threads.which-room",
    ])  # fmt: skip
    assert horkos(live, "post", "Hello", "--room", "R-3")[0] == 0


def test_post_from_an_argument_from_dash_and_from_a_pipe(live: Live) -> None:
    """CliRunner's input isn't a terminal: with no TEXT, post reads it, as a pipe would."""
    code, out, _ = horkos(live, "post", "From an argument")
    assert code == 0
    assert out.startswith("Posted M-")
    assert out.endswith(" to R-1/main. Run horkos read --room R-1 --thread main to read the "
                        "thread.\n")  # fmt: skip
    assert horkos(live, "post", "-", stdin="From a dash\n")[0] == 0
    assert horkos(live, "post", stdin="Line one\n\n    code line\n")[0] == 0
    messages = [m for m in live.app[CONTEXT].ledger.reader.page().events
                if m.type == "message.posted"]  # fmt: skip
    assert [m.payload["text"] for m in messages] == [
        "Line one\n\n    code line", "From a dash", "From an argument"]  # fmt: skip


def test_post_refusals(live: Live) -> None:
    horkos(live, "threads", "new", "API")
    horkos(live, "threads", "complete", "api")
    code, _, err = horkos(live, "post", "--thread", "api", "late")
    assert (code, err.splitlines()[1]) == (
        4,
        "fix: reopen it first: horkos threads reopen R-1/api.",
    )
    code, _, err = horkos(live, "post", "\x1b[2J")
    assert (code, err.splitlines()[-1]) == (4, "code: messages.bad-text")
    horkos(live, "rooms", "end", "R-1", "--reason", "Done", "--yes")
    code, _, err = horkos(live, "post", "--room", "R-1", "after")
    assert (code, err.splitlines()[-1]) == (4, "code: messages.room-ended")
    code, _, err = horkos(live, "post", "after")
    assert (code, err.splitlines()[-1]) == (2, "code: threads.which-room")


def test_changes_as_json(live: Live) -> None:
    code, out, _ = horkos(live, "threads", "new", "API", "--json")
    document = json.loads(out)
    assert code == 0
    assert set(document) == {"command", "ok", "changed", "thread", "summary"}
    assert (document["command"], document["thread"]["ref"]) == ("horkos threads new", "R-1/api")
    again = json.loads(horkos(live, "threads", "complete", "api", "--json")[1])
    assert (again["changed"], again["summary"]) == (True, "Completed R-1/api.")
    same = json.loads(horkos(live, "threads", "complete", "api", "--json")[1])
    assert (same["changed"], same["summary"]) == (False, "R-1/api is completed already.")
    post = json.loads(horkos(live, "post", "Hi", "--json")[1])
    assert (post["command"], post["ok"], post["message"]["text"]) == ("horkos post", True, "Hi")
    assert post["summary"] == f"Posted {post['message']['id']} to R-1/main."
