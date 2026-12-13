"""The last net: exceptions nobody caught become one critical record, written before the exit.

- sys.excepthook: an exception reached the top of the main thread; Python calls it for any but
  SystemExit. Logged as process.crashed.
- threading.excepthook: an exception ended a thread; SystemExit is ignored. thread.crashed.
- sys.unraisablehook: an exception Python couldn't raise, as in __del__. python.unraisable.
- The event loop's exception handler: a task failed and nobody awaited it, or a callback raised:
  task.crashed; a problem with no exception, such as a slow callback, is loop.problem. The
  handler gets a context with "message" always, and "exception", "task" or "future" when known.
Each crash calls `on_crash`, if given, so the server stops in order instead of running on in an
unknown state, and waits for the record to be written. Sources, checked 13 Dec 2026:
https://docs.python.org/3/library/sys.html#sys.excepthook,
https://docs.python.org/3/library/threading.html#threading.excepthook and
https://docs.python.org/3/library/asyncio-eventloop.html#error-handling-api
"""

import asyncio
import sys
import threading
from collections.abc import Callable
from types import TracebackType
from typing import Any

from horkos.logs.emit import event
from horkos.logs.errors import log_error
from horkos.logs.setup import flush_logs

type OnCrash = Callable[[str], None]
STOPPING = "stopping"


def crashed(error: BaseException, event_name: str, affected: str, on_crash: OnCrash | None) -> None:
    """Log `error` as critical, ask for the stop, and wait for the record to be written."""
    action = STOPPING if on_crash is not None or event_name == "process.crashed" else "none"
    try:
        log_error(error, event=event_name, affected=affected, action=action, level="critical")
        if on_crash is not None:
            on_crash(event_name)
    finally:
        flush_logs()


def install_hooks(on_crash: OnCrash | None = None) -> Callable[[], None]:
    """Route uncaught exceptions to the log. Returns the function that puts the old hooks back."""
    old_sys, old_thread, old_unraisable = sys.excepthook, threading.excepthook, sys.unraisablehook

    def on_main(
        kind: type[BaseException], error: BaseException, trace: TracebackType | None
    ) -> None:
        crashed(error.with_traceback(trace), "process.crashed", "the whole process", on_crash)

    def on_thread(args: threading.ExceptHookArgs) -> None:
        if args.exc_value is None or isinstance(args.exc_value, SystemExit):
            return
        name = args.thread.name if args.thread is not None else "unknown"
        crashed(args.exc_value, "thread.crashed", f"the thread {name}", on_crash)

    def on_unraisable(unraisable: Any) -> None:
        error = unraisable.exc_value
        if error is None:
            return
        where = f"{unraisable.err_msg or 'Exception ignored'}: {unraisable.object!r}"[:200]
        log_error(error, event="python.unraisable", affected=where, action="none: Python went on")

    sys.excepthook, threading.excepthook, sys.unraisablehook = on_main, on_thread, on_unraisable

    def remove() -> None:
        sys.excepthook, threading.excepthook, sys.unraisablehook = (
            old_sys, old_thread, old_unraisable,
        )  # fmt: skip

    return remove


def loop_handler(
    on_crash: OnCrash | None = None,
) -> Callable[[asyncio.AbstractEventLoop, dict[str, Any]], None]:
    """The event loop's exception handler: loop.set_exception_handler(loop_handler(stop))."""

    def handle(loop: asyncio.AbstractEventLoop, context: dict[str, Any]) -> None:
        error = context.get("exception")
        task = context.get("task") or context.get("future")
        if isinstance(error, BaseException):
            name = task.get_name() if isinstance(task, asyncio.Task) else "a callback"
            crashed(error, "task.crashed", f"the task {name}", on_crash)
            return
        message = str(context.get("message") or "The event loop reported a problem.")
        event("loop.problem", message, source=repr(task)[:200] if task is not None else None)

    return handle
