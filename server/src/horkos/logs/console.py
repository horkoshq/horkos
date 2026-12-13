"""The console: records on stderr, as text for a person at a terminal, as JSON lines otherwise.

`horkos serve --log-format` chooses; the default follows whether stderr is a terminal. Tracebacks
show only when the console logs at debug level: the file always keeps them.
"""

import logging
from typing import TextIO

from horkos.logs.pipeline import Levels
from horkos.logs.record import JsonFormatter
from horkos.logs.settings import LogSettings
from horkos.logs.text import TextFormatter

PRINTED_BY_THE_COMMAND = frozenset({"server.start_failed", "command.failed"})
"""Events the console leaves out: the command prints the failure itself, with its id, so it shows
once on screen. The file keeps them."""


class Skip(logging.Filter):
    """Leaves out the records of `events`."""

    def __init__(self, events: frozenset[str]) -> None:
        super().__init__()
        self.events = events

    def filter(self, record: logging.LogRecord) -> bool:
        return getattr(record, "horkos_event", None) not in self.events


def console_handler(
    stream: TextIO, settings: LogSettings, log_format: str | None
) -> logging.Handler:
    """Records for a person on a terminal, JSON lines otherwise, or as `log_format` says."""
    handler = logging.StreamHandler(stream)
    text = log_format == "text" or (log_format is None and stream.isatty())
    debug = settings.console_level == "debug"
    handler.setFormatter(TextFormatter(tracebacks=debug) if text else JsonFormatter())
    handler.addFilter(Levels(settings.console_level))
    handler.addFilter(Skip(PRINTED_BY_THE_COMMAND))
    return handler
