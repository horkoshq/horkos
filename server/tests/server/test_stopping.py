"""stopping.py: one StopRequest for every way in, the console handler's deadline, and the POSIX
signals. The console handler is a plain function, so it's called directly here on every system;
on Windows it's also the one registered with SetConsoleCtrlHandler. Real processes are in
test_stop_processes.py."""

import asyncio
import signal
import sys
import threading
import time

import pytest

from horkos.server import stopping
from horkos.server.stopping import (
    CTRL_BREAK_EVENT,
    CTRL_C_EVENT,
    MARGIN,
    StopRequest,
    force_exit,
    stops_installed,
)
from tests.log_kit import Logs

pytestmark = pytest.mark.usefixtures("logs")
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT = 2, 5, 6


@pytest.mark.asyncio
async def test_the_first_request_starts_the_stop_and_logs_why(logs: Logs) -> None:
    forced: list[int] = []
    stop = StopRequest(10, force=forced.append)
    stop.request_stop("horkos stop")
    assert stop.stopping.is_set()
    assert not stop.hurry.is_set()
    line = logs.one("server.stopping")
    assert (line["message"], line["fields"]) == (
        "Stopping (horkos stop): waiting for the requests in progress.",
        {"reason": "horkos stop"},
    )
    stop.request_stop("Ctrl+C (SIGINT)")
    assert forced == [1]
    hurried = logs.one("server.stopping_now")
    assert (hurried["level"], hurried["fields"]) == ("warning", {"reason": "Ctrl+C (SIGINT)"})


@pytest.mark.asyncio
async def test_a_request_with_a_deadline_hurries_without_forcing() -> None:
    forced: list[int] = []
    stop = StopRequest(10, force=forced.append)
    stop.request_stop("Ctrl+C (SIGINT)")
    stop.request_stop("the console window closed", deadline=123.0, forces=False)
    stop.request_stop("the console window closed", deadline=456.0, forces=False)
    assert (forced, stop.deadline, stop.hurry.is_set()) == ([], 123.0, True)


@pytest.mark.asyncio
async def test_from_thread_reaches_the_loop_and_is_ignored_without_one() -> None:
    stop = StopRequest(10)
    stop.from_thread("too early")  # No loop yet: nothing happens.
    stop.loop = asyncio.get_running_loop()
    threading.Thread(target=stop.from_thread, args=("horkos stop",)).start()
    await asyncio.wait_for(stop.stopping.wait(), 5)
    closed = asyncio.new_event_loop()
    closed.close()
    stop.loop = closed
    stop.from_thread("too late")  # A closed loop: nothing happens.


@pytest.mark.parametrize("event", [CTRL_C_EVENT, CTRL_BREAK_EVENT, 3, 7])
def test_the_console_handler_passes_ctrl_c_and_ctrl_break_on(event: int) -> None:
    stop = StopRequest(10)
    assert stop.console(event) is False
    assert not stop.hurry.is_set()


@pytest.mark.asyncio
@pytest.mark.parametrize("event", [CTRL_CLOSE_EVENT, CTRL_LOGOFF_EVENT, CTRL_SHUTDOWN_EVENT])
async def test_the_console_handler_blocks_until_the_shutdown_finishes(event: int) -> None:
    """The handler, on Windows' thread, starts the stop and returns True once it's finished."""
    stop = StopRequest(10)
    stop.loop = asyncio.get_running_loop()
    handler = asyncio.ensure_future(asyncio.to_thread(stop.console, event))
    await asyncio.wait_for(stop.stopping.wait(), 5)
    assert not handler.done()  # Still blocked: the shutdown hasn't finished.
    stop.finished.set()
    assert await asyncio.wait_for(handler, 5) is True
    assert stop.deadline <= time.monotonic() + stopping.WINDOWS_GRACE - MARGIN


@pytest.mark.asyncio
async def test_the_console_handler_gives_up_after_its_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A shutdown that never finishes: the handler returns anyway, at the deadline plus half the
    margin, before Windows would end the process."""
    monkeypatch.setattr(stopping, "WINDOWS_GRACE", MARGIN + 0.2)
    stop = StopRequest(10)
    stop.loop = asyncio.get_running_loop()
    started = time.monotonic()
    assert await asyncio.to_thread(stop.console, CTRL_CLOSE_EVENT) is True
    assert 0.2 + MARGIN / 2 - 0.05 <= time.monotonic() - started < MARGIN + 0.2


@pytest.mark.asyncio
async def test_within_deadline_runs_the_work_to_its_end_or_cuts_it_off() -> None:
    stop = StopRequest(10)
    assert await stop.within_deadline(asyncio.sleep(0)) is True
    stop.request_stop("the console window closed", deadline=time.monotonic() + 0.05)
    assert await stop.within_deadline(asyncio.sleep(30)) is False

    async def broken() -> None:
        raise RuntimeError("Acme")

    with pytest.raises(RuntimeError, match="Acme"):
        await StopRequest(10).within_deadline(broken())


def test_force_exit_flushes_the_logs_then_exits_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []
    monkeypatch.setattr("horkos.server.stopping.flush_logs", lambda: calls.append("flush"))
    monkeypatch.setattr("os._exit", calls.append)
    force_exit(1)
    assert calls == ["flush", 1]


@POSIX_ONLY
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("SIGINT", "Ctrl+C (SIGINT)"),
        ("SIGTERM", "SIGTERM: horkos stop or a service manager"),
        ("SIGHUP", "the terminal closed (SIGHUP)"),
    ],
)
async def test_each_posix_signal_starts_the_stop(name: str, reason: str, logs: Logs) -> None:
    stop = StopRequest(10, force=lambda code: None)
    with stops_installed(stop, lambda event: None):
        signal.raise_signal(signal.Signals[name])
        await asyncio.wait_for(stop.stopping.wait(), 5)
    assert logs.one("server.stopping")["fields"] == {"reason": reason}
    assert signal.getsignal(signal.Signals[name]) in (signal.SIG_DFL, signal.default_int_handler)


@POSIX_ONLY
@pytest.mark.asyncio
async def test_nohup_keeps_sighup_ignored() -> None:
    if sys.platform == "win32":  # pragma: no cover - for the type checker: SIGHUP is POSIX only.
        return
    previous = signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        stop = StopRequest(10)
        with stops_installed(stop, lambda event: None):
            assert signal.getsignal(signal.SIGHUP) == signal.SIG_IGN
            signal.raise_signal(signal.SIGHUP)
            await asyncio.sleep(0.05)
            assert not stop.stopping.is_set()
    finally:
        signal.signal(signal.SIGHUP, previous)
