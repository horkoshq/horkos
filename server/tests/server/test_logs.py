"""logs.py: JSON lines or text, chosen fields only, and the access log."""

import io
import json
import logging

import pytest

from horkos.server.logs import REQUEST_ID, configure_logging, fields, flush_logs
from tests.server.conftest import Logs

LOG = logging.getLogger("horkos.server")


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_a_json_line_has_time_level_logger_message_request_id_then_fields(logs: Logs) -> None:
    token = REQUEST_ID.set("abc123")
    try:
        LOG.info("Listening", extra=fields(on=["http://127.0.0.1:8787"], port=8787))
    finally:
        REQUEST_ID.reset(token)
    LOG.warning("No request")
    first, second = logs.text.splitlines()
    line = json.loads(first)
    assert list(line) == ["time", "level", "logger", "message", "request_id", "on", "port"]
    assert line["time"].endswith("+00:00")
    assert (line["level"], line["logger"], line["request_id"]) == (
        "info",
        "horkos.server",
        "abc123",
    )
    assert "request_id" not in json.loads(second)


def test_a_traceback_comes_last(logs: Logs) -> None:
    try:
        raise ValueError("bad")
    except ValueError:
        LOG.exception("Failed", extra=fields(step=2))
    line = logs.lines()[0]
    assert list(line)[-1] == "traceback"
    assert "ValueError: bad" in str(line["traceback"])


@pytest.mark.usefixtures("logs")
def test_text_on_a_terminal_quotes_values_that_could_fake_a_line() -> None:
    stream = Terminal()
    configure_logging("info", None, stream)
    LOG.info("Request", extra=fields(path="/a b\nfake line", status=200, empty=""))
    LOG.debug("Hidden at info")
    try:
        raise ValueError("bad")
    except ValueError:
        LOG.exception("Failed")
    lines = stream.getvalue().splitlines()
    assert lines[0].endswith('info    Request  path="/a b\\nfake line" status=200 empty=""')
    assert lines[1].endswith("error   Failed")
    assert lines[2] == "Traceback (most recent call last):"


@pytest.mark.usefixtures("logs")
def test_json_when_not_a_terminal_or_when_asked() -> None:
    piped, asked = io.StringIO(), Terminal()
    configure_logging("info", None, piped)
    LOG.info("Piped")
    configure_logging("info", "json", asked)
    LOG.info("Asked")
    assert json.loads(piped.getvalue())["message"] == "Piped"
    assert json.loads(asked.getvalue())["message"] == "Asked"


@pytest.mark.usefixtures("logs")
def test_the_level_applies_to_aiohttp_too_and_its_access_log_is_off() -> None:
    stream = io.StringIO()
    configure_logging("warning", "json", stream)
    logging.getLogger("aiohttp.server").info("Hidden")
    logging.getLogger("aiohttp.server").warning("Shown")
    logging.getLogger("aiohttp.access").warning("GET /?token=secret")
    flush_logs()
    assert [json.loads(each)["message"] for each in stream.getvalue().splitlines()] == ["Shown"]


@pytest.mark.usefixtures("logs")
def test_stderr_is_the_default_stream(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("info", "json")
    LOG.info("To stderr")
    assert json.loads(capsys.readouterr().err)["message"] == "To stderr"
