"""lifecycle.py: the listen plan, the orderly stop, the second request, and run_server itself, with
the state folder's lock taken first and released last."""

import asyncio
import os
import signal
import socket
import sys
import tempfile
import threading
import time
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from aiohttp import ClientSession, ServerDisconnectedError, UnixConnector, WSMsgType

from horkos.config import LoadedConfig, TlsFiles
from horkos.output import ExitCode
from horkos.server import ServeError, ServeOptions, run_server, stopping
from horkos.server.context import CONTEXT, ServerContext, open_context
from horkos.server.lifecycle import listen_plan, serve
from horkos.server.listeners import ListenPlan
from horkos.server.stopping import MARGIN, StopRequest
from horkos.state import Holder, StateLock, read_holder, running_server
from tests.log_kit import Logs
from tests.server.kit import (
    AUTH,
    SLOW_STARTED,
    add_test_routes,
    loaded_config,
    make_app,
    self_signed,
)

pytestmark = pytest.mark.usefixtures("logs")  # Puts the loggers back after run_server.
HEALTH = "http://localhost/healthz"
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals and sockets")


class Running:
    """serve() running as a task, with where it listens once it does, and forced exits recorded."""

    def __init__(self, folder: Path, plan: ListenPlan | None = None, **server: object) -> None:
        self.app = make_app(folder, **server)
        self.forced: list[int] = []
        timeout = server.get("shutdown_timeout", 10)
        assert isinstance(timeout, int | float)
        self.stop = StopRequest(float(timeout), force=self.forced.append)
        self.ready = asyncio.Event()
        self.url = ""
        options = ServeOptions(on_ready=self._ready)
        plan = plan or ListenPlan("127.0.0.1", 0, tcp=True)
        self.task = asyncio.create_task(serve(self.app, plan, options, self.stop))

    def _ready(self, where: tuple[str, ...]) -> None:
        self.url = where[0]
        self.ready.set()

    async def __aenter__(self) -> "Running":
        await asyncio.wait_for(self.ready.wait(), 10)
        return self

    async def __aexit__(self, *_: object) -> None:
        self.stop.stopping.set()
        await asyncio.wait_for(self.task, 30)


# The plan


def test_tcp_alone_by_default(tmp_path: Path) -> None:
    plan = listen_plan(loaded_config(tmp_path), tmp_path)
    assert (plan.host, plan.port, plan.tcp, plan.socket, plan.tls) == (
        "127.0.0.1",
        8787,
        True,
        None,
        None,
    )


def test_a_socket_turns_tcp_off_unless_the_port_is_set(tmp_path: Path) -> None:
    alone = listen_plan(loaded_config(tmp_path, socket="run/room.sock"), tmp_path)
    both = listen_plan(loaded_config(tmp_path, socket="~/room.sock", port=8787), tmp_path / "home")
    assert (alone.tcp, alone.socket) == (False, tmp_path / "run" / "room.sock")
    assert (both.tcp, both.socket) == (True, tmp_path / "home" / "room.sock")


def test_tls_is_loaded_only_for_tcp(tmp_path: Path) -> None:
    # The TLS files are set on the loaded config, never written into a config file.
    cert, private = self_signed(tmp_path)
    files = TlsFiles(cert=str(cert), key=str(private))

    def with_tls(loaded: LoadedConfig) -> LoadedConfig:
        server = loaded.config.server.model_copy(update={"tls": files})
        return replace(loaded, config=loaded.config.model_copy(update={"server": server}))

    assert listen_plan(with_tls(loaded_config(tmp_path)), tmp_path).tls is not None
    socket_only = with_tls(loaded_config(tmp_path, socket="room.sock"))
    assert listen_plan(socket_only, tmp_path).tls is None


# Stopping


@pytest.mark.asyncio
async def test_stop_closes_websockets_with_1001_and_waits_for_a_slow_request(
    tmp_path: Path, logs: Logs
) -> None:
    async with (
        Running(tmp_path, shutdown_timeout=5) as running,
        ClientSession(headers=AUTH) as session,
    ):
        ws = await session.ws_connect(f"{running.url}/test/ws")
        slow = asyncio.create_task(session.get(f"{running.url}/test/slow?seconds=0.3"))
        await asyncio.wait_for(running.app[SLOW_STARTED].wait(), 10)
        running.stop.request_stop("a test")
        closing = await ws.receive()
        response = await slow
        assert (closing.type, closing.data) == (WSMsgType.CLOSE, 1001)
        assert (response.status, await response.text()) == (200, "done")
        await asyncio.wait_for(running.task, 10)
    assert running.app[CONTEXT].ledger.closed
    events = [line["event"] for line in logs.lines() if str(line["event"]).startswith("server.")]
    assert events == ["server.listening", "server.stopping", "server.stopped"]
    assert logs.one("server.stopping")["fields"] == {"reason": "a test"}
    assert running.stop.finished.is_set()
    assert running.forced == []


@pytest.mark.asyncio
async def test_stop_cuts_off_a_request_still_running_after_the_timeout(tmp_path: Path) -> None:
    async with (
        Running(tmp_path, shutdown_timeout=0.2) as running,
        ClientSession(headers=AUTH) as session,
    ):
        # A POST, which the client doesn't retry once cut off.
        slow = asyncio.create_task(session.post(f"{running.url}/test/slow?seconds=30"))
        await asyncio.wait_for(running.app[SLOW_STARTED].wait(), 10)
        running.stop.request_stop("a test")
        with pytest.raises(ServerDisconnectedError):
            await asyncio.wait_for(slow, 10)
        await asyncio.wait_for(running.task, 10)
    assert running.app[CONTEXT].ledger.closed


@pytest.mark.asyncio
async def test_a_second_signal_forces_exit_1(tmp_path: Path, logs: Logs) -> None:
    async with (
        Running(tmp_path, shutdown_timeout=5) as running,
        ClientSession(headers=AUTH) as session,
    ):
        slow = asyncio.create_task(session.get(f"{running.url}/test/slow?seconds=0.3"))
        await asyncio.wait_for(running.app[SLOW_STARTED].wait(), 10)
        running.stop.request_stop("a test")
        running.stop.request_stop("a test")
        await slow
    assert running.forced == [ExitCode.FAILED]
    assert "Stopping now: a second stop request" in str(logs.one("server.stopping_now")["message"])


# run_server, end to end


@pytest.mark.asyncio
async def test_closing_the_console_closes_the_ledger_within_its_deadline(
    tmp_path: Path, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The console handler, called as Windows calls it for CTRL_CLOSE_EVENT, with a request in
    flight and a shutdown_timeout far longer than Windows waits: it returns before Windows would
    end the process, with the request cut off and the ledger closed. Windows' 5 seconds are
    shortened here to keep the test fast; the margin is the real one."""
    monkeypatch.setattr(stopping, "WINDOWS_GRACE", MARGIN + 0.3)
    async with (
        Running(tmp_path, shutdown_timeout=60) as running,
        ClientSession(headers=AUTH) as session,
    ):
        slow = asyncio.create_task(session.post(f"{running.url}/test/slow?seconds=30"))
        await asyncio.wait_for(running.app[SLOW_STARTED].wait(), 10)
        started = time.monotonic()
        assert await asyncio.to_thread(running.stop.console, 2) is True  # CTRL_CLOSE_EVENT
        elapsed = time.monotonic() - started
        assert running.app[CONTEXT].ledger.closed
        assert 0.25 <= elapsed < 0.3 + MARGIN / 2
        assert not slow.done()  # Cut off: asyncio.run's end, then Windows, ends it.
        slow.cancel()
    assert running.forced == []
    hurried = logs.one("server.stopping_now")
    assert str(hurried["message"]).startswith("Stopping now: out of time after ")
    assert logs.one("server.stopping")["fields"] == {"reason": "the console window closed"}


@pytest.mark.asyncio
async def test_closing_the_console_after_ctrl_c_hurries_the_stop_without_forcing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stopping, "WINDOWS_GRACE", MARGIN + 0.3)
    async with (
        Running(tmp_path, shutdown_timeout=60) as running,
        ClientSession(headers=AUTH) as session,
    ):
        slow = asyncio.create_task(session.post(f"{running.url}/test/slow?seconds=30"))
        await asyncio.wait_for(running.app[SLOW_STARTED].wait(), 10)
        running.stop.request_stop("Ctrl+C")
        assert await asyncio.to_thread(running.stop.console, 2) is True
        assert running.app[CONTEXT].ledger.closed
        assert not slow.done()
        slow.cancel()
    assert running.forced == []


@pytest.mark.parametrize("log_format", ["json", "text"])
def test_run_server_serves_until_ctrl_c_then_closes_everything(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch,
    log_format: str,
) -> None:  # fmt: skip
    """The whole path: config, ledger, listeners, a request, Ctrl+C, and the logs on stderr."""
    monkeypatch.setattr("horkos.server.lifecycle.create_app", _with_test_routes)
    answers: list[int] = []
    holders: list[Holder | None] = []

    def ready(where: tuple[str, ...]) -> None:
        holders.append(read_holder(tmp_path / "state"))

        def client() -> None:
            with urllib.request.urlopen(f"{where[0]}/healthz", timeout=10) as response:  # noqa: S310
                answers.append(response.status)
            signal.raise_signal(signal.SIGINT)

        threading.Thread(target=client, daemon=True).start()

    loaded = loaded_config(tmp_path, port=0)
    run_server(loaded, ServeOptions(log_format=log_format, on_ready=ready))  # type: ignore[arg-type]
    assert answers == [200]
    (holder,) = holders
    assert holder is not None
    assert (holder.purpose, holder.pid) == ("server", os.getpid())
    assert holder.listening[0].startswith("http://127.0.0.1:")
    assert not (tmp_path / "state" / "server.json").exists()
    StateLock.acquire(tmp_path / "state", "server").release()
    logged = capsys.readouterr().err
    assert "Listening" in logged
    assert "Stopped" in logged
    assert "/healthz" in logged


def _with_test_routes(*args: Any) -> object:
    from horkos.server.app import create_app

    app = create_app(*args)
    add_test_routes(app)
    return app


@POSIX_ONLY
@pytest.mark.asyncio
async def test_stop_removes_the_socket(tmp_path: Path) -> None:
    path = Path(tempfile.mkdtemp(prefix="hk", dir="/tmp")) / "room.sock"
    plan = ListenPlan("127.0.0.1", 0, tcp=False, socket=path)
    async with Running(tmp_path, plan) as running:
        assert running.url == str(path)
        connector = UnixConnector(path=str(path))
        async with (
            ClientSession(connector=connector, headers=AUTH) as session,
            session.get(HEALTH) as response,
        ):
            assert response.status == 200
    assert not path.exists()
    path.parent.rmdir()


def test_run_server_closes_the_ledger_when_serving_fails_to_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[ServerContext] = []

    def open_and_keep(*args: Any) -> ServerContext:
        opened.append(open_context(*args))
        return opened[-1]

    async def broken(*args: object) -> None:
        raise RuntimeError("Acme")

    closed_before_release: list[bool] = []
    release = StateLock.release

    def release_and_check(lock: StateLock) -> None:
        closed_before_release.append(opened[0].ledger.closed)
        release(lock)

    monkeypatch.setattr("horkos.server.lifecycle.open_context", open_and_keep)
    monkeypatch.setattr("horkos.server.lifecycle.serve", broken)
    monkeypatch.setattr(StateLock, "release", release_and_check)
    with pytest.raises(RuntimeError):
        run_server(loaded_config(tmp_path), ServeOptions(log_format="json"))
    assert opened[0].ledger.closed
    assert closed_before_release == [True]  # The lock goes last, after the ledger.


def test_a_failed_start_releases_the_state_folder(tmp_path: Path) -> None:
    """A port in use stops the start after the lock was taken: the lock is released anyway."""
    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen()
    try:
        loaded = loaded_config(tmp_path, port=taken.getsockname()[1])
        with pytest.raises(ServeError, match="is in use"):
            run_server(loaded, ServeOptions(log_format="json"))
    finally:
        taken.close()
    assert running_server(tmp_path / "state") is None
    assert not (tmp_path / "state" / "server.json").exists()
    StateLock.acquire(tmp_path / "state", "server").release()


def test_a_held_state_folder_stops_the_start_before_the_ledger_is_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[object] = []

    def record(*args: object) -> None:
        opened.append(args)

    monkeypatch.setattr("horkos.server.lifecycle.open_context", record)
    (tmp_path / "state").mkdir()
    with (
        StateLock.acquire(tmp_path / "state", "ledger migrate"),
        pytest.raises(ServeError) as caught,
    ):
        run_server(loaded_config(tmp_path, port=0), ServeOptions(log_format="json"))
    assert (caught.value.exit_code, caught.value.code) == (ExitCode.REFUSED, "state.locked")
    assert opened == []
    assert not (tmp_path / "state" / "ledger.db").exists()
