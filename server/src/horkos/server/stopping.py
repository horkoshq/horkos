"""StopRequest: every way of asking the room server to stop ends in the same orderly shutdown.

Each way in calls request_stop(reason). The first starts the shutdown and logs the reason: stop
accepting connections, close each WebSocket with 1001, wait up to server.shutdown_timeout for
requests in progress, cut off the rest, close the ledger, remove the socket, release the state
folder's lock last (lifecycle.serve and run_server). A second request exits at once, with 1.

- Linux and macOS: SIGINT (Ctrl+C), SIGTERM (horkos stop, service managers) and SIGHUP ("Hangup
  detected on controlling terminal": the terminal closed), through the loop's signal handlers. A
  server started with nohup keeps SIGHUP ignored, as nohup asks. Sources, checked 12 Dec 2026:
  https://man7.org/linux/man-pages/man7/signal.7.html and
  https://docs.python.org/3/library/asyncio-eventloop.html#unix-signals
- Windows: the loop has no signal handlers ("loop.add_signal_handler() and
  loop.remove_signal_handler() are not supported"), so Ctrl+C and Ctrl+Break come through
  signal.signal, as SIGINT and SIGBREAK. Closing the console window, logging off and shutting
  down come through a console control handler, registered with SetConsoleCtrlHandler through
  ctypes. `horkos stop` sets a named event (horkos.server.stop_event).

The console handler. Windows calls it "in a new thread", and the latest-registered first, so it
returns FALSE for Ctrl+C and Ctrl+Break, which then reach Python's own handler. For
CTRL_CLOSE_EVENT, Windows ends the process when the handler returns, or after
SPI_GETHUNGAPPTIMEOUT, 5000 ms by default; for CTRL_LOGOFF_EVENT and CTRL_SHUTDOWN_EVENT,
SPI_GETWAITTOKILLTIMEOUT, 5000 ms (those two reach "only services", P1.16-3, and not a process
that has loaded user32.dll). So the handler starts the stop with a deadline, the smaller of
server.shutdown_timeout and 5 s less a 1.5 s margin, and blocks until the shutdown has finished or
the deadline plus half the margin has passed. At the deadline, requests in flight are cut off and
the ledger is closed anyway. Sources, checked 12 Dec 2026:
https://learn.microsoft.com/en-us/windows/console/handlerroutine,
https://learn.microsoft.com/en-us/windows/console/setconsolectrlhandler,
https://docs.python.org/3/library/signal.html and
https://docs.python.org/3/library/asyncio-platforms.html
"""

import asyncio
import contextlib
import os
import signal
import sys
import threading
import time
from collections.abc import Callable, Coroutine, Generator
from typing import Any, NoReturn

from horkos.logs import event, flush_logs
from horkos.output import ExitCode

CTRL_C_EVENT, CTRL_BREAK_EVENT = 0, 1
ENDING = {2: "the console window closed", 5: "the user logged off", 6: "Windows is shutting down"}
"""CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT and CTRL_SHUTDOWN_EVENT: Windows then ends the process."""
WINDOWS_GRACE = 5.0
"""The seconds Windows gives a console handler for those events by default."""
MARGIN = 1.5


def force_exit(code: int) -> NoReturn:
    """Exit at once, without waiting for anything but the logs."""
    flush_logs()
    os._exit(code)


class StopRequest:
    """Every way in calls request_stop(); `stopping` is set by the first, `finished` once the
    shutdown has closed the ledger."""

    def __init__(self, timeout: float, force: Callable[[int], object] = force_exit) -> None:
        self.stopping, self.hurry = asyncio.Event(), asyncio.Event()
        self.finished = threading.Event()
        self.shutdown_timeout, self.force = timeout, force  # server.shutdown_timeout
        self.deadline = float("inf")
        """When, by time.monotonic(), the shutdown must be done: Windows will end the process."""
        self.loop: asyncio.AbstractEventLoop | None = None
        self.started = time.monotonic()
        """When the server started, by time.monotonic(), for server.stopped's duration."""

    def request_stop(self, reason: str, deadline: float | None = None, forces: bool = True) -> None:
        """Start the orderly stop, for `reason`, on the loop. A second request forces an exit
        when it `forces`. A `deadline` hurries the shutdown, even one already under way."""
        if deadline is not None:
            self.deadline = min(self.deadline, deadline)
            self.hurry.set()
        if self.stopping.is_set():
            if forces:
                event("server.stopping_now", f"Stopping now: a second stop request ({reason}). "
                      "Requests in progress are cut off.", reason=reason)  # fmt: skip
                self.force(ExitCode.FAILED)
            return
        event("server.stopping", f"Stopping ({reason}): waiting for the requests in progress.",
              reason=reason)  # fmt: skip
        self.stopping.set()

    def from_thread(self, reason: str, deadline: float | None = None, forces: bool = True) -> None:
        """request_stop() from another thread or a signal handler. Ignored once the loop is gone."""
        if (loop := self.loop) is not None:
            with contextlib.suppress(RuntimeError):  # The loop has closed: the server has stopped.
                loop.call_soon_threadsafe(self.request_stop, reason, deadline, forces)

    def console(self, event: int) -> bool:
        """The console handler (module docstring): False passes the event on; True ends it."""
        if (reason := ENDING.get(event)) is None:
            return False
        budget = min(self.shutdown_timeout, WINDOWS_GRACE - MARGIN)
        self.from_thread(reason, time.monotonic() + budget, forces=False)
        self.finished.wait(budget + MARGIN / 2)
        return True

    async def within_deadline(self, work: Coroutine[Any, Any, None]) -> bool:
        """Run `work`, the shutdown, until it ends or the deadline cuts it off. Whether it ended."""
        task, timer = asyncio.ensure_future(work), asyncio.ensure_future(self._out_of_time())
        try:
            await asyncio.wait((task, timer), return_when=asyncio.FIRST_COMPLETED)
        finally:
            timer.cancel()
        if not task.done():
            task.cancel()
            return False
        task.result()
        return True

    async def _out_of_time(self) -> None:
        await self.hurry.wait()
        await asyncio.sleep(max(0.0, self.deadline - time.monotonic()))


POSIX_REASONS = {
    "SIGINT": "Ctrl+C (SIGINT)",
    "SIGTERM": "SIGTERM: horkos stop or a service manager",
    "SIGHUP": "the terminal closed (SIGHUP)",
}


@contextlib.contextmanager
def stops_installed(stop: StopRequest, record: Callable[[str], None]) -> Generator[None]:
    """Every way in for this system, for as long as the block runs, on the running loop. On
    Windows, `record` puts the stop event's name in server.json."""
    stop.loop = loop = asyncio.get_running_loop()
    if sys.platform == "win32":  # pragma: no cover - Windows only, covered by CI there
        from horkos.server.windows_stops import windows_stops

        with windows_stops(stop, record):
            yield
        return
    numbers = [signal.Signals[name] for name in POSIX_REASONS]
    if signal.getsignal(signal.SIGHUP) == signal.SIG_IGN:
        numbers.remove(signal.SIGHUP)  # nohup's choice.
    for number in numbers:
        loop.add_signal_handler(number, stop.request_stop, POSIX_REASONS[number.name])
    try:
        yield
    finally:
        for number in numbers:
            loop.remove_signal_handler(number)
