"""horkos serve: the flags, the ready line, and the errors with their fixes and exit codes."""

import json
import os
import re
import signal
import socket
import sqlite3
import sys
import threading
import urllib.request
from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.config import LoadedConfig
from horkos.ledger import LedgerStore
from horkos.output import ExitCode
from horkos.server import ServeError, ServeOptions
from horkos.server import lifecycle as real
from horkos.state import StateLock
from tests.server.kit import write_config

runner = CliRunner()
pytestmark = pytest.mark.usefixtures("logs")  # Puts the loggers back after run_server.

type Seen = list[tuple[LoadedConfig, ServeOptions]]


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> Seen:
    """Records what serve would run, and pretends it listened on 127.0.0.1:8787."""
    calls: Seen = []

    def fake(loaded: LoadedConfig, options: ServeOptions) -> None:
        calls.append((loaded, options))
        options.on_ready(("http://127.0.0.1:8787",))

    monkeypatch.setattr("horkos.server.commands.run_server", fake)
    return calls


def serve(folder: Path, *args: str) -> tuple[int, str, str]:
    config = write_config(folder)
    result = runner.invoke(app, ["serve", "--config", str(config), *args])
    return result.exit_code, result.stdout, result.stderr


def test_the_ready_line_says_where_it_listens(tmp_path: Path, seen: Seen) -> None:
    code, out, _ = serve(tmp_path)
    assert code == 0
    assert out == "Horkos is listening on http://127.0.0.1:8787\n"
    loaded, options = seen[0]
    assert (options.ledger, options.log_level, options.log_format) == (None, None, None)
    assert loaded.config.server.port == 8787


def test_json_mode_prints_one_document(tmp_path: Path, seen: Seen) -> None:
    code, out, _ = serve(tmp_path, "--json")
    assert code == 0
    assert json.loads(out) == {"command": "horkos serve", "listening": ["http://127.0.0.1:8787"]}


def test_flags_set_keys_through_the_flag_layer(tmp_path: Path, seen: Seen) -> None:
    code, _, _ = serve(
        tmp_path,
        *("--host", "::1", "--port", "0", "--socket", "run/room.sock"),
        *("--ledger", "acme.db", "--log-level", "debug", "--log-format", "text"),
    )
    assert code == 0
    loaded, options = seen[0]
    server = loaded.config.server
    assert (server.host, server.port, server.socket) == ("::1", 0, "run/room.sock")
    assert loaded.source_of("server.port").kind == "flag"
    assert (options.ledger, options.log_level, options.log_format) == (
        Path("acme.db"),
        "debug",
        "text",
    )


def test_a_network_host_is_refused_by_the_config_with_exit_3(tmp_path: Path, seen: Seen) -> None:
    code, out, _ = serve(tmp_path, "--host", "0.0.0.0")  # noqa: S104
    assert code == 3
    assert "0.0.0.0 isn't a loopback address" in out
    assert "Behind a proxy" in out
    assert seen == []


def test_a_serve_error_prints_its_fix_and_exits_with_its_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(loaded: LoadedConfig, options: ServeOptions) -> None:
        raise ServeError(
            "Port 8787 on 127.0.0.1 is in use.", "pick another port.", code="server.port-in-use"
        )

    monkeypatch.setattr("horkos.server.commands.run_server", refused)
    code, _, err = serve(tmp_path)
    assert code == 3
    assert "Port 8787 on 127.0.0.1 is in use." in err
    assert "pick another port." in err
    assert err.splitlines()[-1] == "code: server.port-in-use"  # Not logged here: no id.


def test_a_port_in_use_exits_3_with_the_fix(tmp_path: Path) -> None:
    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen()
    try:
        code, _, err = serve(tmp_path, "--port", str(taken.getsockname()[1]))
    finally:
        taken.close()
    assert code == 3
    assert "is in use." in err
    assert "0 picks a free one" in err


def test_a_newer_ledger_exits_1_with_the_fix(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.db"
    LedgerStore.create(ledger).close()
    with sqlite3.connect(ledger) as connection:
        connection.execute("PRAGMA user_version = 99")
    connection.close()
    code, _, err = serve(tmp_path, "--ledger", str(ledger), "--port", "0")
    assert code == 1
    assert "from a newer Horkos" in err
    assert "update Horkos" in err


@pytest.mark.skipif(sys.platform == "win32", reason="the stop comes from a POSIX signal")
def test_serve_runs_for_real_until_ctrl_c(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """End to end: the ready line, a request, Ctrl+C, an orderly stop and exit 0."""
    answers: list[int] = []

    def run_server(loaded: LoadedConfig, options: ServeOptions) -> None:
        def ready(where: tuple[str, ...]) -> None:
            options.on_ready(where)
            threading.Thread(target=_request_then_interrupt(where[0], answers.append)).start()

        real.run_server(loaded, ServeOptions(options.ledger, "info", "json", ready))

    monkeypatch.setattr("horkos.server.commands.run_server", run_server)
    code, out, err = serve(tmp_path, "--port", "0")
    assert code == 0
    assert out.startswith("Horkos is listening on http://127.0.0.1:")
    assert answers == [200]
    events = [json.loads(line)["event"] for line in err.splitlines()]
    assert events == [
        "server.starting",
        "rooms.created",  # The first room, opened once per ledger.
        "rooms.first_created",
        "rooms.loaded",
        "threads.loaded",
        "files.loaded",
        "repos.loaded",
        "repos.check_problem",  # The test's repo, ~/code/acme, isn't there: it starts anyway.
        "auth.token_created",
        "server.listening",
        "request.completed",
        "server.stopping",
        "server.stopped",
    ]
    assert (tmp_path / "state" / "ledger.db").is_file()


def _request_then_interrupt(url: str, answer: Callable[[int], object]) -> Callable[[], None]:
    def run() -> None:
        with urllib.request.urlopen(f"{url}/healthz", timeout=10) as response:  # noqa: S310
            answer(response.status)
        signal.raise_signal(signal.SIGINT)

    return run


def test_a_held_state_folder_is_refused_with_exit_4_and_who_holds_it(tmp_path: Path) -> None:
    """The whole refusal, word for word, while a server in this process holds the folder."""
    (tmp_path / "state").mkdir()
    with StateLock.acquire(tmp_path / "state", "server") as lock:
        lock.record(listening=("http://127.0.0.1:8787",))
        code, out, err = serve(tmp_path, "--port", "0")
    started = lock.holder.started.astimezone()
    assert (code, out) == (ExitCode.REFUSED, "")
    printed = [line for line in err.splitlines() if not line.startswith("{")]  # Not the log.
    assert printed[:-1] == [
        "error: Another Horkos server is already using this state folder.",
        f"  Process {os.getpid()} started at {started:%H:%M} (just now), Horkos "
        f"{lock.holder.version}, listening on http://127.0.0.1:8787.",
        "fix: stop that server (horkos stop, or Ctrl+C in its terminal), or point this one at "
        "another state folder with paths.state or --ledger.",
    ]
    assert re.fullmatch(r"code: state\.locked · id: [0-9a-f]{8}", printed[-1])
    assert not (tmp_path / "state" / "ledger.db").exists()


def test_json_mode_carries_the_holders_fields(tmp_path: Path) -> None:
    (tmp_path / "state").mkdir()
    with StateLock.acquire(tmp_path / "state", "ledger migrate") as lock:
        code, out, _ = serve(tmp_path, "--port", "0", "--json")
    assert code == ExitCode.REFUSED
    document = json.loads(out)
    assert document == {
        "command": "horkos serve",
        "ok": False,
        "error": "The command horkos ledger migrate is already using this state folder.",
        "fix": [
            "wait for it to finish, or point this one at another state folder with paths.state "
            "or --ledger."
        ],
        "holder": lock.holder.data(),
        "code": "state.locked",
        "error_id": document["error_id"],
    }
    assert re.fullmatch(r"[0-9a-f]{8}", document["error_id"])


def test_json_mode_reports_any_serve_error_as_one_document(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refused(loaded: LoadedConfig, options: ServeOptions) -> None:
        raise ServeError(
            "Port 8787 on 127.0.0.1 is in use.", "pick another port.", code="server.port-in-use"
        )

    monkeypatch.setattr("horkos.server.commands.run_server", refused)
    code, out, _ = serve(tmp_path, "--json")
    assert code == ExitCode.CONFIG
    assert json.loads(out) == {
        "command": "horkos serve",
        "ok": False,
        "error": "Port 8787 on 127.0.0.1 is in use.",
        "fix": ["pick another port."],
        "code": "server.port-in-use",
        "error_id": None,
    }
