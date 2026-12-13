"""Structured logs: every record says what happened, where, why, what it affected, what Horkos
did, and what to do next. See docs/guides/logs.md for users and CONTRIBUTING.md for code.

- `event(name, message, **fields)` writes a registered event (horkos.logs.events);
- `log_context(...)` says what's in progress: request, room, agent, unit, turn, session;
- `log_error(error, event=..., affected=..., action=...)` logs a failure once, at the boundary
  that handles it, and returns the id the user is shown;
- `start_logging` and `stop_logging` run the pipeline that writes the files in the state folder.
"""

from horkos.logs.context import KEYS, current_context, log_context, run_in_thread_with_context
from horkos.logs.emit import event, one_line
from horkos.logs.errors import log_error, new_error_id
from horkos.logs.events import EVENTS, LEVEL_MEANINGS, LEVELS, Event, Level, register
from horkos.logs.hooks import install_hooks, loop_handler
from horkos.logs.settings import VARIABLE, BadLogLevel, LogSettings, resolve
from horkos.logs.setup import flush_logs, running, start_logging, stop_logging
from horkos.logs.startup import FOLDER, CommandFailed, log_failure, logged_command, startup_fields

__all__ = [
    "EVENTS",
    "FOLDER",
    "KEYS",
    "LEVELS",
    "LEVEL_MEANINGS",
    "VARIABLE",
    "BadLogLevel",
    "CommandFailed",
    "Event",
    "Level",
    "LogSettings",
    "current_context",
    "event",
    "flush_logs",
    "install_hooks",
    "log_context",
    "log_error",
    "log_failure",
    "logged_command",
    "loop_handler",
    "new_error_id",
    "one_line",
    "register",
    "resolve",
    "run_in_thread_with_context",
    "running",
    "start_logging",
    "startup_fields",
    "stop_logging",
]
