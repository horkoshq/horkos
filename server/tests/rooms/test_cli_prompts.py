"""The questions horkos rooms asks, and what it does without a server: a required reason asked
at a terminal and refused from a script, end's confirmation, no server, the retry of new, and the
home screen."""

import sys
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from horkos.access import AccessError
from horkos.cli import app
from horkos.client import ClientError, Reply, RoomClient, connect
from tests.access.live import Live, live_room
from tests.server.kit import write_config

runner = CliRunner()


@pytest.fixture
def live(tmp_path: Path) -> Generator[Live]:
    with live_room(tmp_path) as room:
        yield room


@pytest.fixture
def terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Standard input is a terminal: the questions are asked."""
    module = sys.modules["horkos.output.confirm"]  # The package's confirm is the function.

    def always(stream: object) -> bool:
        return True

    monkeypatch.setattr(module, "is_tty", always)


def horkos(config: Path, *args: str, stdin: str = "") -> tuple[int, str, str]:
    result = runner.invoke(app, ["--color=never", *args, "--config", str(config)], input=stdin)
    return result.exit_code, result.stdout, result.stderr


@pytest.mark.usefixtures("terminal")
def test_a_required_reason_is_asked_at_a_terminal(live: Live) -> None:
    """Ending needs a reason by default: a person is asked for it, then to confirm."""
    horkos(live.config, "rooms", "new", "--title", "Docs")
    code, out, _ = horkos(live.config, "rooms", "end", "1", stdin="Shipped in 2.4\ny\n")
    assert code == 0
    assert out.startswith("Why are you ending R-1? End R-1, Docs? An ended room can't be resumed")
    assert out.endswith("Ended R-1, Docs. Run horkos rooms show R-1 to read its history.\n")
    room = connect(live.folder).call("GET", "/api/rooms/R-1").data["room"]
    assert room["changed"]["reason"] == "Shipped in 2.4"


@pytest.mark.usefixtures("terminal")
def test_no_answer_and_a_declined_end_change_nothing(live: Live) -> None:
    horkos(live.config, "rooms", "new")
    code, _, err = horkos(live.config, "rooms", "end", "R-1", stdin="\n")
    assert code == 4
    assert "code: rooms.reason-required" in err
    code, out, _ = horkos(live.config, "rooms", "end", "R-1", "--reason", "Done", stdin="n\n")
    assert code == 1
    assert out.endswith("Nothing was changed.\n")
    assert horkos(live.config, "rooms", "pause", "R-1")[:2] == (
        0, "Paused R-1, Room 1. Run horkos rooms resume R-1 to resume it.\n")  # fmt: skip


def test_a_required_reason_is_refused_from_a_script(live: Live) -> None:
    """A script can't be asked: it's refused with the flag that gives the reason, exit 4."""
    horkos(live.config, "rooms", "new")
    code, out, err = horkos(live.config, "rooms", "end", "R-1")
    assert (code, out) == (4, "")
    assert err.splitlines() == [
        "error: Ending R-1 needs a reason: rooms.reason_required lists end.",
        'fix: give one with --reason, such as --reason "Shipped in 2.4".',
        "code: rooms.reason-required",
    ]


def test_no_server_gives_the_clients_fix(tmp_path: Path) -> None:
    """With no server there's no writer: the command says how to start one, exit 1."""
    code, _, err = horkos(write_config(tmp_path), "rooms", "pause", "R-1")
    assert code == 1
    assert err.splitlines()[:2] == ["error: No server runs for this project.",
                                    "fix: start one with horkos serve."]  # fmt: skip


def calls(monkeypatch: pytest.MonkeyPatch, *failures: Exception) -> list[dict[str, str] | None]:
    """RoomClient.call raising each of `failures` in turn, then calling the server: the headers
    of every call."""
    seen: list[dict[str, str] | None] = []
    real = RoomClient.call
    queue = list(failures)

    def call(self: RoomClient, method: str, path: str, body: Any = None,
             headers: dict[str, str] | None = None) -> Reply:  # fmt: skip
        seen.append(headers)
        if queue:
            raise queue.pop(0)
        return real(self, method, path, body, headers)

    monkeypatch.setattr(RoomClient, "call", call)
    return seen


def test_new_retries_once_with_the_same_key(live: Live, monkeypatch: pytest.MonkeyPatch) -> None:
    """A retry after a failed connection sends the same Idempotency-Key, so it can't open two."""
    seen = calls(monkeypatch, ClientError("Can't reach the server.", "wait.",
                                          code="client.cant-connect"))  # fmt: skip
    code, out, _ = horkos(live.config, "rooms", "new")
    assert (code, out.split(",")[0]) == (0, "Opened R-1")
    assert len(seen) == 2
    assert seen[0] == seen[1]
    assert seen[0] is not None
    assert len(seen[0]["Idempotency-Key"]) == 43


def test_an_answer_from_the_server_is_never_retried(
    live: Live, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 500 whose code the CLI doesn't know reads as cant-connect, but the server answered: a
    retry could do the work twice, so there's none."""
    answered = ClientError("The server answered 500.", "check.", code="client.cant-connect",
                           status=500)  # fmt: skip
    seen = calls(monkeypatch, answered)
    code, _, err = horkos(live.config, "rooms", "new")
    assert (code, len(seen)) == (1, 1)
    assert err.startswith("error: The server answered 500.")


def test_an_access_failure_ends_the_command(live: Live, monkeypatch: pytest.MonkeyPatch) -> None:
    calls(monkeypatch, AccessError("The token file went away.", "run it again.", code="auth.x"))
    code, _, err = horkos(live.config, "rooms", "rename", "R-1", "x")
    assert code == 1
    assert err.splitlines()[:2] == ["error: The token file went away.", "fix: run it again."]


def test_rooms_is_on_the_home_screen() -> None:
    """horkos rooms and each of its commands under Every day."""
    out = runner.invoke(app, ["--color=never"]).stdout
    every_day = out[out.index("Every day") : out.index("Checks")]
    for usage in ("horkos rooms ", "horkos rooms show <room>", "horkos rooms new",
                  "horkos rooms rename <room>", "horkos rooms pause <room>",
                  "horkos rooms resume <room>", "horkos rooms end <room>"):  # fmt: skip
        assert usage in every_day
