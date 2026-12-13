"""run_server(): lock the state folder, open the ledger, listen, wait for a stop signal, stop.

SIGINT and SIGTERM on Linux and macOS, through the loop's signal handlers, and Ctrl+C on Windows,
start one orderly stop: stop accepting connections, close each WebSocket with 1001 (going away),
wait up to server.shutdown_timeout seconds for requests in progress and cut off the rest, close
the ledger, remove the Unix socket, release the state folder's lock last, and exit 0. aiohttp's
runner cleanup does the first four. A second signal exits at once, with 1: the OS drops the lock.
Source, checked 12 Dec 2026: https://docs.aiohttp.org/en/stable/web_advanced.html#graceful-shutdown
"""

import asyncio
import logging
import os
import signal
import sys
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import NoReturn

from aiohttp import web

from horkos.config import LoadedConfig, resolve_local_path
from horkos.output import ExitCode
from horkos.server.app import create_app
from horkos.server.context import CONTEXT, open_context
from horkos.server.listeners import ListenPlan, remove_socket, start_listeners
from horkos.server.listeners import tls_context as make_tls
from horkos.server.logs import ACCESS, AccessLogger, LogFormat, configure_logging, flush_logs
from horkos.server.state_folder import claim_state, locate, recording

LOG = logging.getLogger("horkos.server")


@dataclass(frozen=True)
class ServeOptions:
    """How to run: the ledger file, the logs, and what to call once listening."""

    ledger: Path | None = None
    """The ledger file. Without it, ledger.db in paths.state."""
    log_level: str = "info"
    log_format: LogFormat | None = None
    """json or text. Without it, text on a terminal and JSON otherwise."""
    on_ready: Callable[[tuple[str, ...]], None] = field(default=lambda where: None)
    """Called with where the server listens, once it does."""


def force_exit(code: int) -> NoReturn:
    """Exit at once, without waiting for anything but the logs."""
    flush_logs()
    os._exit(code)


class StopSignals:
    """The first stop signal sets `stopping`; a second calls `force(1)`."""

    def __init__(self, force: Callable[[int], object] = force_exit) -> None:
        self.stopping = asyncio.Event()
        self.force = force
        self._loop = asyncio.get_running_loop()

    def received(self) -> None:
        if self.stopping.is_set():
            LOG.warning("Stopping now: a second stop signal")
            self.force(ExitCode.FAILED)
            return
        LOG.info("Stopping: waiting for requests in progress")
        self.stopping.set()

    def _interrupted(self, number: int, frame: object) -> None:  # pragma: no cover - Windows
        self._loop.call_soon_threadsafe(self.received)

    def install(self) -> None:
        if sys.platform == "win32":  # pragma: no cover - the loop has no signal handlers there.
            signal.signal(signal.SIGINT, self._interrupted)
        else:
            for each in (signal.SIGINT, signal.SIGTERM):
                self._loop.add_signal_handler(each, self.received)

    def remove(self) -> None:
        if sys.platform == "win32":  # pragma: no cover - Windows only
            signal.signal(signal.SIGINT, signal.default_int_handler)
        else:
            for each in (signal.SIGINT, signal.SIGTERM):
                self._loop.remove_signal_handler(each)


def listen_plan(loaded: LoadedConfig, home: Path) -> ListenPlan:
    """The listeners the config asks for. With a socket, TCP too only when port is set."""
    server = loaded.config.server

    def path(value: str) -> Path:
        return resolve_local_path(value, home=home, folder=loaded.folder)

    socket = path(server.socket) if server.socket is not None else None
    tcp = socket is None or loaded.source_of("server.port").kind != "default"
    cert, key = server.tls.cert, server.tls.key
    tls = make_tls(path(cert), path(key)) if cert and key and tcp else None
    return ListenPlan(server.host, server.port, tcp, socket, tls)


async def serve(
    app: web.Application, plan: ListenPlan, options: ServeOptions, signals: StopSignals
) -> None:
    """Serve `app` on `plan` until `signals` says stop, then stop in order."""
    server = app[CONTEXT].config.config.server
    runner = web.AppRunner(
        app,
        access_log_class=AccessLogger,
        access_log=ACCESS,
        shutdown_timeout=server.shutdown_timeout,
    )
    await runner.setup()
    try:
        where = await start_listeners(runner, plan)
        LOG.info("Listening", extra={"fields": {"on": list(where)}})
        options.on_ready(where)
        await signals.stopping.wait()
    finally:
        await runner.cleanup()
        if plan.socket is not None:
            remove_socket(plan.socket)
        LOG.info("Stopped")
        flush_logs()


def run_server(loaded: LoadedConfig, options: ServeOptions) -> None:
    """Run the room server until a stop signal. Raises ServeError when it can't start."""
    configure_logging(options.log_level, options.log_format)
    home = Path.home()
    plan = listen_plan(loaded, home)
    where = locate(loaded, options.ledger, home)
    with claim_state(where.folder) as lock:  # Released last, after the ledger is closed.
        context = open_context(loaded, where.ledger)
        ready = replace(options, on_ready=recording(lock, options.on_ready))

        async def main() -> None:
            signals = StopSignals()
            signals.install()
            try:
                await serve(create_app(context), plan, ready, signals)
            finally:
                signals.remove()

        try:
            asyncio.run(main())
        finally:
            if not context.ledger.closed:
                context.ledger.close()
