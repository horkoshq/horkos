"""start_logging and stop_logging: one pipeline per process, the console, and library records."""

import io
import json
import logging
import warnings
from pathlib import Path

import pytest

from horkos.logs import LogSettings, event, flush_logs, running, start_logging, stop_logging
from horkos.logs.console import console_handler
from horkos.logs.setup import quiet_until_started
from tests.log_kit import Logs


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def lines(stream: io.StringIO) -> list[dict[str, object]]:
    assert flush_logs()
    return [json.loads(each) for each in stream.getvalue().splitlines()]


def test_the_console_is_text_on_a_terminal_and_json_elsewhere() -> None:
    settings = LogSettings()
    terminal, pipe = Terminal(), io.StringIO()
    record = logging.LogRecord("horkos.server", logging.INFO, __file__, 1, "Listening.", (), None)
    record.horkos_event = "server.listening"
    assert not console_handler(terminal, settings, None).format(record).startswith("{")
    assert console_handler(pipe, settings, None).format(record).startswith("{")
    assert console_handler(pipe, settings, "text").format(record).endswith("event=server.listening")
    assert console_handler(terminal, settings, "json").format(record).startswith("{")


def test_start_writes_files_and_console_and_stop_closes_them(tmp_path: Path) -> None:
    stream = io.StringIO()
    settings = LogSettings("debug", "warning", {"horkos.engines": "error"})
    found = start_logging(settings, tmp_path / "logs", console=stream, log_format="json")
    assert running() is found
    event("server.listening", "Listening.")
    event("server.stopping_now", "Stopping now.")
    logging.getLogger("horkos.engines").warning("Below the engines' level in the files.")
    console = [line["event"] for line in lines(stream)]
    assert console == ["server.stopping_now", "library.logged"]  # Areas set the files' levels.
    path = found.path
    stop_logging()
    stop_logging()  # Twice is fine.
    assert running() is None
    assert path is not None
    written = [json.loads(each)["event"] for each in path.read_text(encoding="utf-8").splitlines()]
    assert written == ["server.listening", "server.stopping_now"]
    assert logging.getLogger("horkos.engines").level == logging.NOTSET
    assert flush_logs()  # Nothing running: nothing to wait for.


def test_no_files_when_turned_off_or_without_a_folder(tmp_path: Path) -> None:
    assert start_logging(LogSettings(file=False), tmp_path).files is None
    assert start_logging(LogSettings(), None).files is None  # Starting again stops the first.
    stop_logging()
    assert list(tmp_path.iterdir()) == []


def test_a_failure_the_command_prints_is_left_off_the_console(logs: Logs) -> None:
    try:
        raise ValueError("bad")
    except ValueError as error:
        from horkos.logs import log_error

        log_error(error, event="command.failed", action="stopped the command")
    assert logs.events("command.failed") == []
    assert logs.from_files("command.failed")["level"] == "error"


def test_library_records_and_warnings_go_through_the_pipeline(logs: Logs) -> None:
    logging.getLogger("aiohttp.server").error("Error handling request")
    logging.getLogger("aiohttp.access").info("GET / 200")  # Replaced by request.completed.
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.warn("old API", DeprecationWarning, stacklevel=1)
    assert logs.one("library.logged")["process"]["logger"] == "aiohttp.server"  # pyright: ignore[reportIndexIssue, reportCallIssue, reportArgumentType]
    assert "old API" in str(logs.one("python.warning")["message"])


def test_before_the_pipeline_starts_nothing_reaches_the_last_resort(
    capsys: pytest.CaptureFixture[str],
) -> None:
    stop_logging()
    quiet_until_started()
    quiet_until_started()
    logging.getLogger("horkos.server").warning("Nobody should see this.")
    assert capsys.readouterr().err == ""
    handlers = logging.getLogger("horkos").handlers
    assert [type(each) for each in handlers].count(logging.NullHandler) == 1
