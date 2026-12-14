"""run_server(): lock the state folder, open the ledger, write the access token, listen, wait for
a stop request, stop.

Every way of asking it to stop, on every system, calls StopRequest.request_stop()
(horkos.server.stopping), and every one ends in this one orderly stop: stop accepting connections,
close each WebSocket with 1001 (going away), wait up to server.shutdown_timeout seconds for requests
in progress and cut off the rest, end every browser session, close the ledger, remove the Unix
socket and the token file, release the state folder's lock last, and exit 0. aiohttp's runner
cleanup does the first five; serve() closes the ledger itself if the cleanup didn't, as when a
closing console's deadline cut it short. A second request exits at once, with 1: the OS drops the
lock. Source, checked 12 Dec 2026:
https://docs.aiohttp.org/en/stable/web_advanced.html#graceful-shutdown
"""

import asyncio
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Any, Literal

from aiohttp import web

from horkos.access import remove_token
from horkos.config import LoadedConfig, resolve_local_path
from horkos.logs import (
    FOLDER,
    LogSettings,
    event,
    flush_logs,
    install_hooks,
    log_error,
    loop_handler,
    resolve,
    running,
    start_logging,
    startup_fields,
    stop_logging,
)
from horkos.repos import RepoRegistry
from horkos.server.access_token import make_token
from horkos.server.app import create_app
from horkos.server.context import CONTEXT, ServeError, open_context
from horkos.server.listeners import ListenPlan, remove_socket, start_listeners
from horkos.server.listeners import tls_context as make_tls
from horkos.server.logs import ACCESS, AccessLogger
from horkos.server.repo_routes import report_repos
from horkos.server.state_folder import claim_state, locate, record, recording
from horkos.server.stopping import StopRequest, stops_installed

type LogFormat = Literal["json", "text"]


@dataclass(frozen=True)
class ServeOptions:
    """How to run: the ledger file, the logs, and what to call once listening."""

    ledger: Path | None = None
    """The ledger file. Without it, ledger.db in the state folder (horkos.state)."""
    log_level: str | None = None
    """--log-level: the files' and the console's level both. Without it, HORKOS_LOG_LEVEL, then
    the config's logging section."""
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
    where: tuple[str, ...] = ()  # Stays empty when the server never listened: it didn't start.
    try:
        where = await start_listeners(runner, plan)
        event("server.listening", f"Listening on {' and '.join(where)}.", on=list(where))
        options.on_ready(where)
        await stop.stopping.wait()
    finally:
        try:
            if not await stop.within_deadline(runner.cleanup()):
                event("server.stopping_now", "Stopping now: out of time after "
                      f"{server.shutdown_timeout} s; requests in progress were cut off.",
                      reason="out of time")  # fmt: skip
        finally:
            if not (ledger := app[CONTEXT].ledger).closed:
                ledger.close()
            if plan.socket is not None:
                remove_socket(plan.socket)
            took = round(time.monotonic() - stop.started, 3)
            if where:  # A failed start is logged as server.start_failed, with its cause.
                event("server.stopped", f"Stopped in order after {took} s.", duration_s=took)
            flush_logs()
            stop.finished.set()


def run_server(loaded: LoadedConfig, options: ServeOptions) -> None:
    """Run the room server until a stop request. Raises ServeError when it can't start, logged
    once here as server.start_failed, with its id set for the command to show. Raises BadLogLevel
    for a bad --log-level or HORKOS_LOG_LEVEL."""
    settings = resolve(loaded.config.logging, flag=options.log_level, environ=os.environ)
    start = partial(start_logging, settings, console=sys.stderr, log_format=options.log_format)
    start(None)  # The screen only, until the state folder is known.
    try:
        home = Path.home()
        where = locate(loaded, options.ledger, home)
        start(where.folder / FOLDER)
        plan = listen_plan(loaded, home)
        starting(loaded, settings, where.folder, where.chosen_by, plan)
        _run(loaded, options, where.folder, where.ledger, plan)
    except ServeError as error:
        pipeline = running()
        if pipeline is not None and pipeline.files is not None:  # An id only for a record kept.
            action = "stopped before it served any request"
            facts: dict[str, Any] = {"detail": list(error.detail)} if error.detail else {}
            facts |= error.data  # Fields of the event: never level, which log_error takes itself.
            error.error_id = log_error(error, event="server.start_failed", affected="the server",
                                       action=action, **facts)  # fmt: skip
        raise
    finally:
        stop_logging()


def starting(
    loaded: LoadedConfig, settings: LogSettings, folder: Path, chosen_by: str, plan: ListenPlan
) -> None:
    """The start-up record: the first in every log file the server writes."""
    listeners = [f"{plan.host}:{plan.port}"] if plan.tcp else []
    listeners += [str(plan.socket)] if plan.socket is not None else []
    facts = startup_fields(settings, config=loaded.file, state=folder, chosen_by=chosen_by,
                           engine=loaded.config.engine.kind, listeners=listeners)  # fmt: skip
    event("server.starting", f"Starting Horkos {facts['version']} for {loaded.file}.", **facts)


def _run(loaded: LoadedConfig, options: ServeOptions, folder: Path, ledger: Path,
         plan: ListenPlan) -> None:  # fmt: skip
    """Lock, open the ledger, write the token, listen; then, once the listeners are closed, remove
    the token and close the ledger. The lock is released last."""
    with claim_state(folder) as lock:
        context = open_context(loaded, ledger, folder)
        report_repos(RepoRegistry.from_config(loaded))
        remove_hooks: Callable[[], None] = lambda: None  # noqa: E731
        try:
            sessions = make_token(loaded, folder)
            ready = replace(options, on_ready=recording(lock, options.on_ready))
            stop = StopRequest(loaded.config.server.shutdown_timeout)
            crash = stop.from_thread  # A crash anywhere stops the server in order.

            async def main() -> None:
                asyncio.get_running_loop().set_exception_handler(loop_handler(crash))
                with stops_installed(stop, lambda name: record(lock, stop_event=name)):
                    await serve(create_app(context, sessions), plan, ready, stop)

            remove_hooks = install_hooks(crash)
            asyncio.run(main())
        finally:
            remove_hooks()
            remove_token(folder)  # A crash that skips this leaves a file no server accepts.
            if not context.ledger.closed:
                context.ledger.close()
