"""The ways in to StopRequest on Windows: Ctrl+C and Ctrl+Break through signal.signal, the console
control handler for closing the window, logging off and shutting down, and the named stop event
that `horkos stop` sets. horkos.server.stopping explains each, with its sources.

signal.signal() takes SIGINT and SIGBREAK on Windows ("signal() can only be called with SIGABRT,
SIGFPE, SIGILL, SIGINT, SIGSEGV, SIGTERM, or SIGBREAK"), and Python runs the handler "in the main
Python thread", which is the loop's: so the handler only schedules request_stop() on the loop.
The console handler is a ctypes callback, kept referenced while it's registered, and removed when
the block ends. Source, checked 12 Dec 2026: https://docs.python.org/3/library/signal.html

All of it runs on Windows only, and CI covers it there.
"""

import contextlib
import signal
import sys
from collections.abc import Callable, Generator
from types import FrameType

from horkos.server.stop_event import StopEvent
from horkos.server.stopping import StopRequest


@contextlib.contextmanager
def windows_stops(  # pragma: no cover - Windows only, covered by CI there
    stop: StopRequest, record: Callable[[str], None]
) -> Generator[None]:
    """Install every way in on Windows while the block runs; `record` gets the stop event's name."""
    if sys.platform != "win32":
        raise OSError("these ways in exist on Windows only")
    import ctypes
    from ctypes import wintypes

    def ctrl_c(number: int, frame: FrameType | None) -> None:
        stop.from_thread("Ctrl+C")

    def ctrl_break(number: int, frame: FrameType | None) -> None:
        stop.from_thread("Ctrl+Break")

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    routine = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
    kernel32.SetConsoleCtrlHandler.argtypes = [routine, wintypes.BOOL]
    kernel32.SetConsoleCtrlHandler.restype = wintypes.BOOL
    handler = routine(stop.console)  # Kept here, referenced, until it's removed below.
    previous = signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGBREAK)
    signal.signal(signal.SIGINT, ctrl_c)
    signal.signal(signal.SIGBREAK, ctrl_break)
    kernel32.SetConsoleCtrlHandler(handler, True)
    event = StopEvent(lambda: stop.from_thread("horkos stop"))
    try:
        record(event.name)
        yield
    finally:
        event.close()
        kernel32.SetConsoleCtrlHandler(handler, False)
        signal.signal(signal.SIGINT, previous[0])
        signal.signal(signal.SIGBREAK, previous[1])
