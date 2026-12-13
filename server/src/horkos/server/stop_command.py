"""horkos stop: ask this project's room server to stop, the way its system expects, and wait.

ask_to_stop() finds the server through running_server(): the OS lock decides whether one runs,
and server.json gives its process id and, on Windows, its stop event. Then it asks:

- Linux and macOS: SIGTERM, only once horkos.server.server_process has proven the process is the
  server holding this folder's lock: a pid from server.json alone is never signalled;
- Windows: it sets the server's named stop event (horkos.server.stop_event), since os.kill could
  only end the process there, with TerminateProcess.

The server then stops in order, as any stop request does, and the lock is released last. With a
wait, ask_to_stop() waits for that. It never kills a process: when the server is still stopping
after the wait, the command says so, and how to end it with the system's own tools. The service
units (P1.16-3) and the desktop app's stop button (P4.12-1) call ask_to_stop() too.
"""

import os
import socket
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

import typer

from horkos.output import GET_STARTED, Console, ExitCode, command
from horkos.server.server_process import CantAsk, send_stop
from horkos.server.stop_event import event_name, set_stop_event
from horkos.state import SERVER, Holder, running_server
from horkos.state.locate import ConfigOption, LedgerOption, fail, locate

type Outcome = Literal["not running", "asked", "stopped", "still stopping"]


@dataclass(frozen=True, slots=True)
class StopResult:
    outcome: Outcome
    holder: Holder | None = None
    """The server that was asked, as its server.json said."""


def ask(holder: Holder, folder: Path) -> None:
    """Ask the server `holder` describes, on `folder`, to stop, natively. Raises CantAsk."""
    if holder.purpose != SERVER:
        what = f"The command horkos {holder.purpose} is using this state folder, not a server."
        raise CantAsk(what, "wait for it to finish.")
    if holder.host != socket.gethostname():
        raise CantAsk(f"The server runs on {holder.host}, not on this machine.",
                      f"run horkos stop on {holder.host}.")  # fmt: skip
    if holder.pid <= 1 or holder.pid == os.getpid():  # 0 and -1 would signal many processes.
        raise CantAsk(f"server.json names process {holder.pid}, which can't be the server.",
                      "stop the server with Ctrl+C in its terminal.")  # fmt: skip
    if sys.platform == "win32":  # pragma: no cover - Windows only, covered by CI there
        name = event_name(holder.pid)  # Never a name read from the file: only the server's own.
        if holder.stop_event != name or not set_stop_event(name):
            raise CantAsk(f"Can't reach the stop event of the server, process {holder.pid}.",
                          "stop it with Ctrl+C in its window.")  # fmt: skip
        return
    send_stop(holder.pid, folder, holder.started)


def ask_to_stop(folder: Path, wait: float, poll: float = 0.1) -> StopResult:
    """Ask the server on `folder` to stop, then wait up to `wait` seconds for its lock to be free.
    Never kills it. Raises CantAsk when it can't be asked from here."""
    if (holder := running_server(folder)) is None:
        return StopResult("not running")
    ask(holder, folder)
    deadline = time.monotonic() + wait
    while running_server(folder) is not None:
        if time.monotonic() >= deadline:
            return StopResult("still stopping" if wait > 0 else "asked", holder)
        time.sleep(poll)
    return StopResult("stopped", holder)


WaitOption = Annotated[
    float,
    typer.Option("--wait", min=0, help="How many seconds to wait for it to stop. 0 doesn't wait."),
]


def stop_command(
    out: Console, config: ConfigOption = None, ledger: LedgerOption = None, wait: WaitOption = 30
) -> None:
    where = locate(out, config, ledger)
    try:
        result = ask_to_stop(where.folder, wait)
    except CantAsk as error:
        fail(out, error.what, error.fix, ExitCode.REFUSED, error_code=error.code)
    pid = result.holder.pid if result.holder is not None else None
    words = {"not running": "No server is running for this project.", "stopped": "Stopped.",
             "asked": f"Asked the server, process {pid}, to stop.",
             "still stopping": f"Still stopping after {wait:g} seconds."}  # fmt: skip
    ok = result.outcome != "still stopping"
    fix = (f"wait for it, or end process {pid} with your system's own tools: kill {pid} on Linux "
           f"and macOS, Task Manager or taskkill /F /PID {pid} on Windows.")  # fmt: skip
    if out.json_mode:
        extra = {} if ok else {"fix": [fix]}
        out.json(
            {"command": "horkos stop", "ok": ok, "outcome": result.outcome, "pid": pid} | extra
        )
    elif ok:
        out.summary(words[result.outcome])
    else:
        out.error(words[result.outcome], fix)
    if not ok:
        raise typer.Exit(ExitCode.FAILED)


def register(app: typer.Typer) -> None:
    """Add horkos stop to the root app, beside horkos serve under Get started."""
    command(
        app,
        "stop",
        help="Ask this project's room server to stop in order, and wait for it. It never kills "
        "the server: if it's still stopping after --wait seconds, it says how to end it.",
        group=GET_STARTED,
        description="Stop the room server",
    )(stop_command)
