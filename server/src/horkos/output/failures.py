"""Where a command's failure is logged: a hook the logs set while a command is logged.

A command that changes state logs to its project's log files (horkos.logs.logged_command), and
its failure is logged once, where it ends: in Console.fail, or stop with --json. The output kit
can't import horkos.logs, which is built on it, so the logs put their function here instead, for
the length of the command. Outside a logged command there's none, and no id is shown.
"""

import sys
from collections.abc import Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar

type FailureLog = Callable[[str, str, str, BaseException | None], str]
"""Logs a failure from what happened, the fix, the catalogue code and the exception being
handled, if any; returns the error id."""

_LOG: ContextVar[FailureLog | None] = ContextVar("horkos_failure_log", default=None)


@contextmanager
def failures_logged_by(log: FailureLog) -> Generator[None]:
    """Log each failure the command ends with through `log`, inside the block."""
    token = _LOG.set(log)
    try:
        yield
    finally:
        _LOG.reset(token)


def failure_id(what: str, fix: str | list[str] | tuple[str, ...], code: str) -> str:
    """Log the failure the command is ending with, once, and return its id; "" when the command
    isn't logged. Called where an exception is handled, it's logged as the cause."""
    log = _LOG.get()
    if log is None:
        return ""
    fixes = fix if isinstance(fix, str) else " Or: ".join(fix)
    return log(what, fixes, code, sys.exc_info()[1])
