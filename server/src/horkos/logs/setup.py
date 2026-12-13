"""start_logging and stop_logging: one pipeline per process, from start-up to the last record.

The server starts it once it knows its state folder, writes server.starting first, and stops it
after the ledger is closed, so the last records reach the file. A command that changes state
starts it the same way with command.started (horkos.logs.startup). Library records, from
aiohttp and from Python's warnings, go through the same pipeline. Before the pipeline starts, and
after it stops, the horkos logger holds a NullHandler, so Python's last-resort handler never
prints a stray record: "If no handlers are found ... the lastResort handler" prints to stderr.
Source, checked 13 Dec 2026: https://docs.python.org/3/library/logging.html#logging.lastResort
"""

import logging
import queue
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from horkos.logs.console import console_handler
from horkos.logs.files import SegmentFiles
from horkos.logs.pipeline import QUEUE_SIZE, Enqueue, Levels, Writer, drain, number
from horkos.logs.redact import SecretFilter
from horkos.logs.settings import LogSettings

LOGGERS = ("horkos", "aiohttp", "py.warnings")
"""Where records come from: Horkos itself, its web server, and Python's warnings."""
QUIET = ("aiohttp.access",)
"""Loggers silenced: request.completed replaces aiohttp's own access log."""
DRAIN_SECONDS = 5.0


@dataclass(slots=True)
class Running:
    """The pipeline of this process: its queue handler, its writer, and its file handler."""

    enqueue: Enqueue
    writer: Writer
    files: SegmentFiles | None
    areas: tuple[str, ...] = ()

    @property
    def path(self) -> Path | None:
        """The segment being written, if any."""
        return self.files.path if self.files is not None else None


_running: Running | None = None


def running() -> Running | None:
    """The pipeline, while it runs."""
    return _running


def start_logging(
    settings: LogSettings,
    folder: Path | None,
    *,
    console: TextIO | None = None,
    log_format: str | None = None,
    prune: bool = True,
) -> Running:
    """Start the pipeline: files in `folder` when settings.file and a folder is given, and the
    console on `console` when given. Stops a pipeline already running first."""
    global _running  # One pipeline per process, as logging has one tree of loggers.
    stop_logging()
    handlers: list[logging.Handler] = []
    files = None
    if settings.file and folder is not None:
        files = SegmentFiles(folder, settings.caps, prune=prune)
        files.addFilter(Levels(settings.level, settings.levels))
        handlers.append(files)
    if console is not None:
        handlers.append(console_handler(console, settings, log_format))
    for handler in handlers:
        handler.addFilter(SecretFilter())
    enqueue = Enqueue(queue.Queue(QUEUE_SIZE))
    lowest = min(number(settings.level), number(settings.console_level))
    for name in LOGGERS:
        logger = logging.getLogger(name)
        logger.handlers = [enqueue]
        logger.propagate = False
        logger.setLevel(lowest)
    for area, level in settings.levels.items():
        logging.getLogger(area).setLevel(min(number(level), number(settings.console_level)))
    for name in QUIET:
        logging.getLogger(name).disabled = True
    logging.captureWarnings(True)
    writer = Writer(enqueue, *handlers)
    writer.start()
    _running = Running(enqueue, writer, files, tuple(settings.levels))
    return _running


def flush_logs(timeout: float = DRAIN_SECONDS) -> bool:
    """Wait for the writer to write every record queued so far. Returns whether it did."""
    found = _running
    return found is None or drain(found.enqueue.queue, timeout)  # pyright: ignore[reportArgumentType]


def stop_logging() -> None:
    """Write what's queued, stop the writer, close the file, and put the NullHandler back.
    Safe to call twice, and when nothing runs."""
    global _running  # One pipeline per process, as logging has one tree of loggers.
    found, _running = _running, None
    if found is None:
        return
    for name in LOGGERS:
        logger = logging.getLogger(name)
        logger.handlers = [logging.NullHandler()] if name == "horkos" else []
        logger.propagate = name != "horkos"
        logger.setLevel(logging.NOTSET if name != "horkos" else logging.WARNING)
    for name in found.areas:
        logging.getLogger(name).setLevel(logging.NOTSET)
    for name in QUIET:
        logging.getLogger(name).disabled = False
    logging.captureWarnings(False)
    found.writer.stop()
    for handler in found.writer.handlers:
        handler.close()


def quiet_until_started() -> None:
    """Hold Horkos's records until a pipeline starts: none reaches the last-resort handler."""
    logger = logging.getLogger("horkos")
    if not logger.handlers:
        logger.addHandler(logging.NullHandler())


quiet_until_started()
