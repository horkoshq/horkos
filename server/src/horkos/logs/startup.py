"""The start-up record: what a bug report needs to know about the process, in its first record.

Every segment begins with it (horkos.logs.files), so one file alone says which Horkos, on which
Python and system, with which config, state folder, engine, listeners and log levels, wrote it.
"""

import os
import platform
import sys
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from pathlib import Path

from horkos import __version__
from horkos.config import LoggingSection
from horkos.logs.context import current_context, log_context
from horkos.logs.emit import event
from horkos.logs.errors import log_error, message_of
from horkos.logs.settings import LogSettings, resolve
from horkos.logs.setup import running, start_logging, stop_logging
from horkos.output import failures_logged_by

FOLDER = "logs"
"""The logs folder's name in the state folder."""


def startup_fields(
    settings: LogSettings,
    *,
    config: Path | None,
    state: Path | None,
    chosen_by: str | None,
    engine: str | None = None,
    listeners: list[str] | None = None,
) -> dict[str, object]:
    """The start-up record's fields: version, Python, system, config, state folder and the rule
    that chose it, engine, listeners, log levels and process id."""
    return {
        "version": __version__,
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "os": platform.system(),
        "os_release": platform.release(),
        "arch": platform.machine(),
        "config": config,
        "state": state,
        "state_chosen_by": chosen_by,
        "engine": engine,
        "listeners": listeners,
        "log_levels": settings.described(),
        "pid": os.getpid(),
        "argv0": Path(sys.argv[0]).name if sys.argv else None,
    }


@contextmanager
def logged_command(
    command: str,
    state: Path,
    *,
    section: LoggingSection | None = None,
    config: Path | None = None,
    chosen_by: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> Generator[None]:
    """Log a command that changes state to its own segment in `state`'s logs folder: starts the
    pipeline, writes command.started with the start-up facts, and stops it at the end. Inside it,
    log_failure logs the command's failure and returns the id to show. Raises BadLogLevel
    for a bad HORKOS_LOG_LEVEL."""
    settings = resolve(section, environ=os.environ if environ is None else environ)
    start_logging(settings, state / FOLDER, prune=False)  # Only the server deletes old files.
    try:
        with log_context(command=command), failures_logged_by(log_failure):
            facts = startup_fields(settings, config=config, state=state, chosen_by=chosen_by)
            event("command.started", f"Started horkos {command}.", **facts)
            yield
    finally:
        stop_logging()


class CommandFailed(Exception):  # noqa: N818 (named for what happened)
    """A command's failure as it printed it: what happened, the fix and the catalogue code. Its
    cause, when there is one, is the exception the command was handling."""

    def __init__(self, what: str, fix: str, code: str) -> None:
        super().__init__(what)
        self.what, self.fix, self.code = what, fix, code


def log_failure(what: str, fix: str, code: str, cause: BaseException | None) -> str:
    """Log the failure a logged command ends with, once, as command.failed; return its id. The
    exception being handled is logged as it is when it says the same, and as the cause if not."""
    if running() is None:
        return ""
    error: BaseException
    if cause is not None and getattr(cause, "code", None) == code and message_of(cause) == what:
        error = cause
    else:
        error = CommandFailed(what, fix, code)
        error.__cause__ = cause
    context = current_context()
    affected = f"horkos {context['command']}" if "command" in context else None
    return log_error(error, event="command.failed", affected=affected,
                     action="stopped the command; what it would change is unchanged")  # fmt: skip
