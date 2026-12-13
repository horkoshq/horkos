"""The pipeline: levels by area, a bounded queue that drops and counts, a writer that never dies."""

import logging
import queue
import threading

import pytest

from horkos.logs.emit import record_extra
from horkos.logs.pipeline import Enqueue, Levels, Writer, drain


def make(name: str = "horkos.server", level: int = logging.INFO) -> logging.LogRecord:
    found = logging.LogRecord(name, level, __file__, 1, "Listening.", (), None)
    found.__dict__.update(record_extra("server.listening", {}))
    return found


class Keep(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[dict[str, object]] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(record.__dict__["horkos"])


def test_levels_take_the_longest_area_that_matches() -> None:
    levels = Levels("warning", {"horkos.engines": "debug", "horkos.engines.fake": "error"})
    assert levels.threshold("horkos.server") == logging.WARNING
    assert levels.threshold("horkos.engines") == logging.DEBUG
    assert levels.threshold("horkos.engines.claude") == logging.DEBUG
    assert levels.threshold("horkos.engines.fake.run") == logging.ERROR
    assert levels.threshold("horkos.enginesx") == logging.WARNING
    assert levels.filter(make("horkos.engines", logging.DEBUG))
    assert not levels.filter(make("horkos.server", logging.INFO))


def test_the_record_is_built_before_it_leaves_the_thread() -> None:
    waiting: queue.Queue[logging.LogRecord] = queue.Queue(10)
    Enqueue(waiting).handle(make())
    prepared = waiting.get_nowait()
    assert prepared.__dict__["horkos"]["event"] == "server.listening"
    assert (prepared.msg, prepared.args, prepared.exc_info) == ("", None, None)


def test_a_full_queue_drops_and_counts_and_the_writer_reports_it() -> None:
    enqueue = Enqueue(queue.Queue(2))
    for _ in range(5):
        enqueue.handle(make())  # Never waits: the caller may be the event loop.
    assert enqueue.dropped == 3
    keep = Keep()
    writer = Writer(enqueue, keep)
    writer.start()
    assert drain(enqueue.queue, 5)  # pyright: ignore[reportArgumentType]
    enqueue.handle(make())
    writer.stop()
    events = [line["event"] for line in keep.lines]
    assert events == ["logs.dropped", "server.listening", "server.listening", "server.listening"]
    assert keep.lines[0]["fields"] == {"count": 3}
    assert keep.lines[0]["message"] == "Dropped 3 log records because the log queue was full."
    assert enqueue.dropped == 0


def test_a_failing_handler_never_ends_the_writer() -> None:
    class Broken(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            raise RuntimeError("disk gone")

        def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802 - logging's name
            raise  # As strict mode does: into the writer's failures.

    enqueue = Enqueue(queue.Queue(10))
    keep = Keep()
    writer = Writer(enqueue, Broken(), keep)
    writer.start()
    enqueue.handle(make())
    enqueue.handle(make())
    assert drain(enqueue.queue, 5)  # pyright: ignore[reportArgumentType]
    writer.stop()
    assert [str(each) for each in writer.failures] == ["disk gone", "disk gone"]


def test_stop_never_waits_forever() -> None:
    enqueue = Enqueue(queue.Queue(1))
    inside, release = threading.Event(), threading.Event()

    class Slow(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            inside.set()
            release.wait(5)

    writer = Writer(enqueue, Slow())
    writer.stop()  # Not started: nothing to do.
    writer.start()
    enqueue.handle(make())
    assert inside.wait(5)  # The writer holds the first record...
    enqueue.handle(make())  # ...and the second fills the queue.
    assert not drain(enqueue.queue, 0.05)  # pyright: ignore[reportArgumentType]
    writer.stop(timeout=0.05)  # Full and stuck: it gives up rather than wait.
    release.set()


def test_a_bad_record_raises_in_the_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    enqueue = Enqueue(queue.Queue(10))
    bad = make()
    bad.horkos_fields = {"x": object()}
    with pytest.raises(TypeError):
        enqueue.handle(bad)
    monkeypatch.delenv("HORKOS_LOG_STRICT")
    enqueue.handleError(bad)  # Outside the tests, logging goes on.
