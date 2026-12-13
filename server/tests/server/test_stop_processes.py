"""Every way to stop a real `horkos serve`, each a separate process started with sys.executable, on
the system it belongs to: horkos stop everywhere; SIGTERM, SIGINT and SIGHUP on Linux and macOS;
Ctrl+Break on Windows; and a second request, which forces the exit.

Each clean stop is checked the same way: exit 0, the reason in the server's log, the ledger closed
(SQLite removes ledger.db-wal when its last connection closes), server.json gone, the lock free.
The console-close path is in test_stopping.py and test_lifecycle.py, which call the handler as
Windows does. On Windows, Ctrl+Break reaches only processes in the group that "share the same
console as the calling process" (GenerateConsoleCtrlEvent), so the test gives itself a console
first when it has none, and starts the server in a group of its own, CREATE_NEW_PROCESS_GROUP.
"""

import contextlib
import json
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import pytest

from horkos.access import ACCESS_TOKEN, read_token
from horkos.output import ExitCode
from horkos.state import SERVER, StateLock, running_server
from horkos.state.holder import HOLDER_NAME
from tests.server.kit import write_config
from tests.state.processes import Process, horkos

SERVE = """
import sys
import horkos.server.lifecycle as lifecycle
from tests.server.kit import add_test_routes

real = lifecycle.create_app

def with_test_routes(*args):
    app = real(*args)
    add_test_routes(app)
    return app

lifecycle.create_app = with_test_routes
from horkos.cli import app
app(sys.argv[1:], prog_name="horkos")
"""
"""horkos serve, with the kit's test-only routes added, so a slow request can be in flight."""
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
WINDOWS_ONLY = pytest.mark.skipif(sys.platform != "win32", reason="Windows' console events")


def _console_group() -> int:  # pragma: no cover - Windows only
    """CREATE_NEW_PROCESS_GROUP, once this process has a console to share."""
    if sys.platform != "win32":
        return 0
    import ctypes

    ctypes.WinDLL("kernel32").AllocConsole()  # Fails, harmlessly, when there is one already.
    return subprocess.CREATE_NEW_PROCESS_GROUP


@contextmanager
def room(tmp_path: Path, *, group: bool = False) -> Generator[tuple[Process, str, Path]]:
    """A real server on a config with no paths.state, so in its standard state folder: the
    process, its URL and its state folder. Stopped hard if a test leaves it running."""
    config = write_config(tmp_path)
    text = json.loads(config.read_text(encoding="utf-8"))
    del text["paths"]["state"]
    config.write_text(json.dumps(text), encoding="utf-8")
    flags = _console_group() if group else 0
    args = ("-c", SERVE, "serve", "--config", str(config), "--port", "0", "--log-format", "json")
    process = Process(*args, creationflags=flags)
    try:
        ready = process.line()
        assert ready.startswith("Horkos is listening on "), (ready, process.errors())
        found = horkos("state", "path", "--config", str(config), "--json")
        yield (
            process,
            ready.removeprefix("Horkos is listening on "),
            Path(json.loads(found.stdout)["folder"]),
        )
    finally:
        if process.popen.poll() is None:
            process.kill()


def _stopped_cleanly(process: Process, folder: Path, reason: str) -> None:
    code = process.popen.wait(60)
    process.stop()  # Only reads its logs and removes its files now.
    lines = [json.loads(line) for line in process.logged.splitlines() if line.startswith("{")]
    reasons = [line["fields"].get("reason") for line in lines if line["event"] == "server.stopping"]
    assert code == ExitCode.OK, process.logged
    assert reason in reasons, process.logged
    assert "Stopped" in process.logged
    assert not (folder / "ledger.db-wal").exists()  # The ledger was closed.
    assert (folder / "ledger.db").is_file()
    assert not (folder / HOLDER_NAME).exists()
    assert not (folder / ACCESS_TOKEN).exists()  # Removed after the listeners closed.
    assert running_server(folder) is None
    StateLock.acquire(folder, SERVER).release()


def test_horkos_stop_stops_it_cleanly(tmp_path: Path) -> None:
    with room(tmp_path) as (process, _, folder):
        result = horkos("stop", "--config", str(tmp_path / "horkos.yaml"))
        assert (result.returncode, result.stdout) == (0, "Stopped.\n"), result.stderr
        reason = (
            "horkos stop"
            if sys.platform == "win32"
            else "SIGTERM: horkos stop or a service manager"
        )
        _stopped_cleanly(process, folder, reason)
    again = horkos("stop", "--config", str(tmp_path / "horkos.yaml"), "--json")
    assert json.loads(again.stdout) == {
        "command": "horkos stop", "ok": True, "outcome": "not running", "pid": None
    }  # fmt: skip


@POSIX_ONLY
@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("SIGTERM", "SIGTERM: horkos stop or a service manager"),
        ("SIGINT", "Ctrl+C (SIGINT)"),
        ("SIGHUP", "the terminal closed (SIGHUP)"),
    ],
)
def test_each_posix_signal_stops_it_cleanly(tmp_path: Path, name: str, reason: str) -> None:
    with room(tmp_path) as (process, _, folder):
        process.popen.send_signal(signal.Signals[name])
        _stopped_cleanly(process, folder, reason)


@WINDOWS_ONLY
def test_ctrl_break_stops_it_cleanly(tmp_path: Path) -> None:  # pragma: no cover - Windows only
    with room(tmp_path, group=True) as (process, _, folder):
        _ask(process)  # Ctrl+Break, on Windows.
        _stopped_cleanly(process, folder, "Ctrl+Break")


def _ask(process: Process) -> None:
    """One stop request, the way a person or a tool sends it on this system."""
    if sys.platform == "win32":  # pragma: no cover - Windows only
        process.popen.send_signal(signal.CTRL_BREAK_EVENT)
    else:
        process.popen.send_signal(signal.SIGTERM)


def test_a_second_request_forces_the_exit(tmp_path: Path) -> None:
    """With a slow request in flight the first request waits for it, up to shutdown_timeout; a
    second one exits at once, with 1, and the OS frees the lock."""
    with room(tmp_path, group=True) as (process, url, folder):
        thread = threading.Thread(target=_slow, args=(url, read_token(folder)), daemon=True)
        thread.start()
        time.sleep(0.5)  # The request is in flight.
        _ask(process)
        time.sleep(0.5)
        assert process.popen.poll() is None  # Still waiting for the request.
        _ask(process)
        assert process.popen.wait(30) == ExitCode.FAILED
        process.stop()
        assert "Stopping now: a second stop request" in process.logged
    deadline = time.monotonic() + 5
    while running_server(folder) is not None and time.monotonic() < deadline:
        time.sleep(0.1)  # pragma: no cover - Windows frees a dead process's lock "soon"
    assert running_server(folder) is None


def _slow(url: str, token: str) -> None:
    """A request to the test's own server that takes 30 seconds, unless the server ends first."""
    headers = {"Authorization": f"Bearer {token}"}
    request = urllib.request.Request(  # noqa: S310
        f"{url}/test/slow?seconds=30", data=b"", method="POST", headers=headers
    )
    with contextlib.suppress(OSError):  # Cut off by the forced exit: URLError is an OSError.
        urllib.request.urlopen(request, timeout=60).close()  # noqa: S310
