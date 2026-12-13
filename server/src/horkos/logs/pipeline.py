"""The pipeline: records leave the logging thread through a bounded queue to one writer thread.

Writing never blocks the event loop. A record is built where it's logged, because that's where its
context is, then handed to a queue; the writer thread takes it from there to the file and the
console. The standard library does it this way: QueueHandler "is especially useful where the
threads that log can't afford to wait", and QueueHandler.prepare formats the record and clears its
exc_info and args before it's queued, so this subclass builds the structured record in prepare.
When the queue is full a record is dropped, never waited for, and counted; the writer reports the
count as logs.dropped before the next record it writes. A failure to write is swallowed (outside
the tests): logging never crashes the server. Sources, checked 13 Dec 2026:
https://docs.python.org/3/library/logging.handlers.html#queuehandler and
https://docs.python.org/3/howto/logging-cookbook.html#dealing-with-handlers-that-block
"""

import copy
import logging
import logging.handlers
import queue
import threading
import time
from collections.abc import Mapping

from horkos.logs.emit import record_extra
from horkos.logs.events import Level, strict
from horkos.logs.record import build

QUEUE_SIZE = 10_000
"""Records waiting for the writer before new ones are dropped: seconds of a busy server."""
NUMBERS = logging.getLevelNamesMapping()


def number(level: Level) -> int:
    return NUMBERS[level.upper()]


class Levels(logging.Filter):
    """Passes a record at or above its area's level: the longest area in `areas` that the record's
    logger is in, or `level`."""

    def __init__(self, level: Level, areas: Mapping[str, Level] | None = None) -> None:
        super().__init__()
        self.level = number(level)
        self.areas = sorted(((name, number(each)) for name, each in (areas or {}).items()),
                            key=lambda item: -len(item[0]))  # fmt: skip

    def threshold(self, name: str) -> int:
        for area, level in self.areas:
            if name == area or name.startswith(area + "."):
                return level
        return self.level

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno >= self.threshold(record.name)


class Enqueue(logging.handlers.QueueHandler):
    """Builds the record in the thread that logged it, then queues it without waiting."""

    def __init__(self, records: "queue.Queue[logging.LogRecord]") -> None:
        super().__init__(records)
        self._lock = threading.Lock()
        self.dropped = 0

    def prepare(self, record: logging.LogRecord) -> logging.LogRecord:
        prepared = copy.copy(record)
        prepared.horkos = build(record)
        prepared.msg, prepared.args, prepared.exc_info, prepared.exc_text = "", None, None, None
        prepared.stack_info = None
        return prepared

    def enqueue(self, record: logging.LogRecord) -> None:
        try:
            self.queue.put_nowait(record)
        except queue.Full:
            with self._lock:
                self.dropped += 1

    def take_dropped(self) -> int:
        with self._lock:
            count, self.dropped = self.dropped, 0
        return count

    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802 - logging's name
        if strict():  # The tests: a bad field or a formatter bug must fail them.
            raise  # logging calls handleError inside the except block of emit.


class Writer(logging.handlers.QueueListener):
    """The writer thread: reports dropped records first, then hands each to the handlers."""

    def __init__(self, enqueue: Enqueue, *handlers: logging.Handler) -> None:
        super().__init__(enqueue.queue, *handlers, respect_handler_level=True)  # pyright: ignore[reportArgumentType]
        self.enqueue = enqueue
        self.failures: list[Exception] = []

    def handle(self, record: logging.LogRecord) -> None:
        """Write `record`. An exception here would end the writer thread, and every record after
        it would wait forever: it's kept in `failures` for the tests, and the writer goes on."""
        try:
            self._handle(record)
        except Exception as error:
            self.failures.append(error)

    def _handle(self, record: logging.LogRecord) -> None:
        dropped = self.enqueue.take_dropped()
        if dropped:
            message = f"Dropped {dropped} log records because the log queue was full."
            extra = record_extra("logs.dropped", {"count": dropped})
            note = logging.getLogger("horkos.logs").makeRecord(
                "horkos.logs", logging.WARNING, __file__, 0, message, (), None, extra=extra
            )
            note.horkos = build(note)
            super().handle(note)
        super().handle(record)

    def stop(self, timeout: float = 5.0) -> None:
        """Ask the writer to stop after the records queued so far, and wait up to `timeout`
        seconds: a console that never drains can't hold the process. The base class's stop
        uses put_nowait, which fails on a full queue, and waits without a limit."""
        thread = self._thread  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
        if thread is None:
            return
        try:
            self.queue.put(self._sentinel, timeout=timeout)  # pyright: ignore[reportUnknownMemberType, reportAttributeAccessIssue]
        except queue.Full:
            return  # The writer is stuck: it's a daemon thread, so it can't hold the exit.
        thread.join(timeout)  # pyright: ignore[reportUnknownMemberType]
        self._thread = None


def drain(records: "queue.Queue[logging.LogRecord]", timeout: float) -> bool:
    """Wait until the writer has handled every queued record, up to `timeout` seconds. Returns
    whether it did. The writer marks each one done (task_done) after its handlers ran."""
    deadline = time.monotonic() + timeout
    with records.all_tasks_done:
        while records.unfinished_tasks:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            records.all_tasks_done.wait(remaining)
    return True
