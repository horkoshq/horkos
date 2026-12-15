"""The questions the thread commands ask, and what they do without a server: a required reason
asked at a terminal and refused from a script, post with nothing to post, and no server."""

import json
import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.rooms import Create
from horkos.server.context import CONTEXT
from horkos.threads import OpenThread, Settings
from tests.access.live import Live, live_room
from tests.server.kit import write_config

runner = CliRunner()


@pytest.fixture
def live(tmp_path: Path) -> Generator[Live]:
    """A live room whose config, and server, need a reason to complete a thread."""
    with live_room(tmp_path) as room:
        data = json.loads(room.config.read_text(encoding="utf-8"))
        data["threads"] = {"reason_required": ["complete"]}
        room.config.write_text(json.dumps(data), encoding="utf-8")
        context = room.app[CONTEXT]
        context.threads.settings = Settings(
            context.threads.settings.threads.model_copy(update={"reason_required": ("complete",)}),
            context.threads.settings.messages,
        )
        context.rooms.handle(Create(by="dana", via="token"))
        context.threads.handle(OpenThread(by="dana", via="token", room="R-1", title="API"))
        yield room


@pytest.fixture
def terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Standard input is a terminal: the questions are asked, and post doesn't read it."""

    def always(stream: object) -> bool:
        return True

    monkeypatch.setattr(sys.modules["horkos.output.confirm"], "is_tty", always)
    monkeypatch.setattr(sys.modules["horkos.threads.talk"], "is_tty", always)


def horkos(config: Path, *args: str, stdin: str = "") -> tuple[int, str, str]:
    result = runner.invoke(app, ["--color=never", *args, "--config", str(config)], input=stdin)
    return result.exit_code, result.stdout, result.stderr


@pytest.mark.usefixtures("terminal")
def test_a_required_reason_is_asked_at_a_terminal(live: Live) -> None:
    code, out, _ = horkos(live.config, "threads", "complete", "api", stdin="Shipped\n")
    assert (code, out) == (0, "Why are you completing R-1/api? Completed R-1/api. Run horkos "
                              "threads reopen R-1/api to reopen it.\n")  # fmt: skip
    thread = live.app[CONTEXT].threads.book.threads[("R-1", "api")]
    assert thread.changed.reason == "Shipped"


def test_a_required_reason_is_refused_from_a_script(live: Live) -> None:
    code, _, err = horkos(live.config, "threads", "complete", "api")
    assert code == 4
    assert err.splitlines() == [
        "error: Completing R-1/api needs a reason: threads.reason_required lists complete.",
        'fix: give one with --reason, such as --reason "Shipped in 2.4".',
        "code: threads.reason-required",
    ]
    code, out, _ = horkos(live.config, "threads", "complete", "api", "--json")
    assert (code, json.loads(out)["code"]) == (4, "threads.reason-required")


@pytest.mark.usefixtures("terminal")
def test_post_with_nothing_to_post_at_a_terminal_is_a_usage_error(live: Live) -> None:
    code, _, err = horkos(live.config, "post")
    assert code == 2
    assert "give the message as TEXT, or pipe it in on standard input." in err


def test_no_server_exits_1_with_the_clients_fix(tmp_path: Path) -> None:
    config = write_config(tmp_path)
    for args in (["post", "Hi", "--room", "R-1"], ["threads", "new", "x", "--room", "R-1"],
                 ["threads", "complete", "R-1/x"]):  # fmt: skip
        code, _, err = horkos(config, *args)
        assert code == 1, args
        assert "code: client.no-server" in err
