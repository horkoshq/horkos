"""horkos serve: the flags, the ready line, and the errors with their fixes and exit codes."""

import json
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
from horkos.server import ServeError, ServeOptions
from horkos.server import lifecycle as real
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
    assert (options.ledger, options.log_level, options.log_format) == (None, "info", None)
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
        raise ServeError("Port 8787 on 127.0.0.1 is in use.", "pick another port.")

    monkeypatch.setattr("horkos.server.commands.run_server", refused)
    code, _, err = serve(tmp_path)
    assert code == 3
    assert "Port 8787 on 127.0.0.1 is in use." in err
    assert "pick another port." in err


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
    messages = [json.loads(line)["message"] for line in err.splitlines()]
    assert messages == [
        "Listening",
        "Request",
        "Stopping: waiting for requests in progress",
        "Stopped",
    ]
    assert (tmp_path / "state" / "ledger.db").is_file()


def _request_then_interrupt(url: str, answer: Callable[[int], object]) -> Callable[[], None]:
    def run() -> None:
        with urllib.request.urlopen(f"{url}/healthz", timeout=10) as response:  # noqa: S310
            answer(response.status)
        signal.raise_signal(signal.SIGINT)

    return run
