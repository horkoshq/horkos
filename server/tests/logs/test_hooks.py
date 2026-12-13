"""The last net: an exception nobody caught is one critical record, written before the exit."""

import asyncio
import sys
import threading
from collections.abc import Iterator
from types import SimpleNamespace

import pytest

from horkos.logs import install_hooks, loop_handler
from horkos.logs.reader import error_of
from tests.log_kit import Logs


@pytest.fixture
def stops() -> Iterator[list[str]]:
    asked: list[str] = []
    remove = install_hooks(asked.append)
    yield asked
    remove()


def raised(error: BaseException) -> BaseException:
    try:
        raise error
    except BaseException as caught:  # Any exception, as the hooks get.
        return caught


def test_the_hooks_are_put_back(logs: Logs) -> None:
    before = (sys.excepthook, threading.excepthook, sys.unraisablehook)
    remove = install_hooks()
    assert sys.excepthook is not before[0]
    thread = threading.Thread(target=lambda: 1 / 0, name="worker")
    thread.start()
    thread.join()
    remove()
    assert logs.one("thread.crashed")["error"]["action"] == "none"  # pyright: ignore[reportIndexIssue, reportCallIssue, reportArgumentType]
    assert (sys.excepthook, threading.excepthook, sys.unraisablehook) == before


def test_an_uncaught_exception_is_critical_and_asks_for_the_stop(
    logs: Logs, stops: list[str]
) -> None:
    error = raised(RuntimeError("the loop broke"))
    sys.excepthook(RuntimeError, error, error.__traceback__)
    line = logs.one("process.crashed")
    assert line["level"] == "critical"
    details = error_of(line)
    assert (details["affected"], details["action"]) == ("the whole process", "stopping")
    assert "RuntimeError: the loop broke" in str(details["traceback"])
    assert stops == ["process.crashed"]


def test_a_thread_that_dies_is_logged_but_not_its_exit(logs: Logs, stops: list[str]) -> None:
    def broken() -> None:
        raise ValueError("bad frame")

    def leaves() -> None:
        raise SystemExit(0)

    for target, name in ((broken, "reader"), (leaves, "quitter")):
        thread = threading.Thread(target=target, name=name)
        thread.start()
        thread.join()
    line = logs.one("thread.crashed")
    assert line["error"]["affected"] == "the thread reader"  # pyright: ignore[reportIndexIssue, reportCallIssue, reportArgumentType]
    assert stops == ["thread.crashed"]
    threading.excepthook(SimpleNamespace(exc_value=None, thread=None))  # pyright: ignore[reportArgumentType]
    assert len(logs.events("thread.crashed")) == 1


def test_an_unraisable_exception_is_an_error_and_python_goes_on(
    logs: Logs, stops: list[str]
) -> None:
    error = raised(OSError("close failed"))
    sys.unraisablehook(SimpleNamespace(exc_value=error, err_msg=None, object="<file>"))  # pyright: ignore[reportArgumentType]
    sys.unraisablehook(SimpleNamespace(exc_value=None, err_msg=None, object=None))  # pyright: ignore[reportArgumentType]
    line = logs.one("python.unraisable")
    assert line["level"] == "error"
    assert line["error"]["affected"] == "Exception ignored: '<file>'"  # pyright: ignore[reportIndexIssue, reportCallIssue, reportArgumentType]
    assert stops == []


@pytest.mark.asyncio
async def test_the_loop_handler_logs_a_failed_task_and_a_problem(logs: Logs) -> None:
    asked: list[str] = []
    handle = loop_handler(asked.append)
    loop = asyncio.get_running_loop()

    async def work() -> None:
        raise ConnectionResetError("peer went away")

    task = asyncio.create_task(work(), name="engine-turn")
    await asyncio.sleep(0)
    handle(loop, {"message": "Task exception was never retrieved", "exception": task.exception(),
                  "task": task})  # fmt: skip
    handle(loop, {"message": "Executing <Handle> took 0.2 seconds", "future": "handle"})
    handle(loop, {"message": "", "exception": raised(KeyError("k"))})
    handle(loop, {})
    crashed = logs.events("task.crashed")
    assert [line["error"]["affected"] for line in crashed] == [  # pyright: ignore[reportIndexIssue, reportCallIssue, reportArgumentType]
        "the task engine-turn", "the task a callback"
    ]  # fmt: skip
    assert asked == ["task.crashed", "task.crashed"]
    problems = logs.events("loop.problem")
    assert [line["message"] for line in problems] == [
        "Executing <Handle> took 0.2 seconds", "The event loop reported a problem."
    ]  # fmt: skip
    assert problems[0]["fields"] == {"source": "'handle'"}
    assert loop_handler() is not handle
