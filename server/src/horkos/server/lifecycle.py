"""run_server(): lock the state folder, open the ledger, listen, wait for a stop request, stop.

Every way of asking it to stop, on every system, calls StopRequest.request_stop()
(horkos.server.stopping), and every one ends in this one orderly stop: stop accepting connections,
close each WebSocket with 1001 (going away), wait up to server.shutdown_timeout seconds for
requests in progress and cut off the rest, close the ledger, remove the Unix socket, release the
state folder's lock last, and exit 0. aiohttp's runner cleanup does the first four; serve() closes
the ledger itself if the cleanup didn't, as when a closing console's deadline cut it short. A
second request exits at once, with 1: the OS drops the lock. Source, checked 12 Dec 2026:
https://docs.aiohttp.org/en/stable/web_advanced.html#graceful-shutdown
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from aiohttp import web

from horkos.config import LoadedConfig, resolve_local_path
from horkos.server.app import create_app
from horkos.server.context import CONTEXT, open_context
from horkos.server.listeners import ListenPlan, remove_socket, start_listeners
from horkos.server.listeners import tls_context as make_tls
from horkos.server.logs import ACCESS, AccessLogger, LogFormat, configure_logging, flush_logs
from horkos.server.state_folder import claim_state, locate, record, recording
from horkos.server.stopping import StopRequest, stops_installed

LOG = logging.getLogger("horkos.server")


@dataclass(frozen=True)
class ServeOptions:
    """How to run: the ledger file, the logs, and what to call once listening."""

    ledger: Path | None = None
    """The ledger file. Without it, ledger.db in the state folder (horkos.state)."""
    log_level: str = "info"
    log_format: LogFormat | None = None
    """json or text. Without it, text on a terminal and JSON otherwise."""
    on_ready: Callable[[tuple[str, ...]], None] = field(default=lambda where: None)
    """Called with where the server listens, once it does."""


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
    app: web.Application, plan: ListenPlan, options: ServeOptions, stop: StopRequest
) -> None:
    """Serve `app` on `plan` until `stop` is requested, then stop in order. The ledger is closed
    however it ends, before `stop.finished` is set."""
    server = app[CONTEXT].config.config.server
    stop.loop = asyncio.get_running_loop()  # For the ways in on other threads.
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
        await stop.stopping.wait()
    finally:
        try:
            if not await stop.within_deadline(runner.cleanup()):
                LOG.warning("Stopping now: out of time, requests in progress were cut off")
        finally:
            if not (ledger := app[CONTEXT].ledger).closed:
                ledger.close()
            if plan.socket is not None:
                remove_socket(plan.socket)
            LOG.info("Stopped")
            flush_logs()
            stop.finished.set()


def run_server(loaded: LoadedConfig, options: ServeOptions) -> None:
    """Run the room server until a stop request. Raises ServeError when it can't start."""
    configure_logging(options.log_level, options.log_format)
    home = Path.home()
    plan = listen_plan(loaded, home)
    where = locate(loaded, options.ledger, home)
    with claim_state(where.folder) as lock:  # Released last, after the ledger is closed.
        context = open_context(loaded, where.ledger)
        ready = replace(options, on_ready=recording(lock, options.on_ready))

        stop = StopRequest(loaded.config.server.shutdown_timeout)

        async def main() -> None:
            with stops_installed(stop, lambda name: record(lock, stop_event=name)):
                await serve(create_app(context), plan, ready, stop)

        try:
            asyncio.run(main())
        finally:
            if not context.ledger.closed:
                context.ledger.close()
