r"""The named stop event: how `horkos stop` asks a server on Windows to stop in order.

Windows has no SIGTERM to send. os.kill() there sends only CTRL_C_EVENT and CTRL_BREAK_EVENT, and
only to "console processes which share a common console window"; "Any other value for sig will
cause the process to be unconditionally killed by the TerminateProcess API", which never closes
the ledger. So the server creates an event named `Local\horkos-stop-<pid>`, records the name in
server.json, and a thread waits on it. `horkos stop` opens it with EVENT_MODIFY_STATE (0x0002),
"required for the SetEvent ... functions", and sets it; the thread then calls request_stop().

`Local\` is the logon session's own namespace, the default "For processes started under a client
session": a server and `horkos stop` in the same session meet there, and another user's session
can't set it. A service in session 0 (P1.16-3) would use `Global\`, which "enables processes on
multiple client sessions to communicate with a service application". The event is manual-reset,
so it stays set; its handle can't be inherited, as lpEventAttributes is NULL; and a second
waitable event, unnamed, tells the thread to end when the server stops. Sources, checked 12 Dec
2026: https://docs.python.org/3/library/os.html#os.kill,
https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createeventw,
https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-openeventw,
https://learn.microsoft.com/en-us/windows/win32/sync/synchronization-object-security-and-access-rights,
https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitformultipleobjects
and https://learn.microsoft.com/en-us/windows/win32/termserv/kernel-object-namespaces

The ctypes code runs on Windows only, and CI covers it there.
"""

import os
import sys
import threading
from collections.abc import Callable
from typing import Any

PREFIX = "Local\\horkos-stop-"
EVENT_MODIFY_STATE = 0x0002
INFINITE = 0xFFFFFFFF
WAIT_OBJECT_0 = 0


def event_name(pid: int | None = None) -> str:
    """The stop event's name for process `pid`, this one by default."""
    return f"{PREFIX}{os.getpid() if pid is None else pid}"


def _kernel32() -> Any:  # pragma: no cover - Windows only, covered by CI there
    """kernel32, with the types of every function used here, so no handle is truncated."""
    if sys.platform != "win32":
        raise OSError("named events exist on Windows only")
    import ctypes
    from ctypes import wintypes

    kernel32: Any = ctypes.WinDLL("kernel32", use_last_error=True)
    handle, text = wintypes.HANDLE, wintypes.LPCWSTR
    kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, text]
    kernel32.CreateEventW.restype = handle
    kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, text]
    kernel32.OpenEventW.restype = handle
    kernel32.SetEvent.argtypes = [handle]
    kernel32.SetEvent.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [handle]
    kernel32.CloseHandle.restype = wintypes.BOOL
    waits = [wintypes.DWORD, ctypes.POINTER(handle), wintypes.BOOL, wintypes.DWORD]
    kernel32.WaitForMultipleObjects.argtypes = waits
    kernel32.WaitForMultipleObjects.restype = wintypes.DWORD
    return kernel32


class StopEvent:  # pragma: no cover - Windows only, covered by CI there
    """The server's named stop event, and the thread that calls `on_set` once it's set."""

    def __init__(self, on_set: Callable[[], None]) -> None:
        import ctypes

        self.name = event_name()
        self._kernel32 = kernel32 = _kernel32()
        stop = kernel32.CreateEventW(None, True, False, self.name)
        if not stop:
            raise OSError(f"Can't create the stop event {self.name}.")
        done = kernel32.CreateEventW(None, True, False, None)
        self._handles = (ctypes.c_void_p * 2)(stop, done)
        self._on_set = on_set
        self._thread = threading.Thread(target=self._wait, name="horkos-stop-event", daemon=True)
        self._thread.start()

    def _wait(self) -> None:
        found = self._kernel32.WaitForMultipleObjects(2, self._handles, False, INFINITE)
        if found == WAIT_OBJECT_0:
            self._on_set()

    def close(self) -> None:
        """End the thread, then close both handles. The name goes with the last handle."""
        self._kernel32.SetEvent(self._handles[1])
        self._thread.join()
        for each in self._handles:
            self._kernel32.CloseHandle(each)


def set_stop_event(name: str) -> bool:  # pragma: no cover - Windows only, covered by CI there
    """Set the stop event `name`: True when it was set, False when no such event exists, as when
    its server has already stopped."""
    kernel32 = _kernel32()
    handle = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, name)
    if not handle:
        return False
    try:
        return bool(kernel32.SetEvent(handle))
    finally:
        kernel32.CloseHandle(handle)
