"""The text format: one line a person can read, and nothing a record holds can fake a line."""

import logging
from datetime import datetime

from horkos.logs.text import TextFormatter, json_safe, render_text, shown
from tests.log_kit import record

ERROR = {
    "code": "state.locked",
    "id": "7f3a2c1b",
    "fix": "stop that server.",
    "docs": "https://horkoshq.github.io/horkos/reference/errors/#state-locked",
    "traceback": "Traceback (most recent call last):\nStateLocked: held",
}


def test_a_record_is_one_line_with_its_pairs() -> None:
    line = record(context={"request_id": "7f3a"}, fields={"on": ["http://127.0.0.1:8787"]})
    text = render_text(line, utc=True)
    assert text == (
        "09:30:00.000 info    Listening on http://127.0.0.1:8787.  event=server.listening "
        'request_id=7f3a on=["http://127.0.0.1:8787"]'
    )


def test_local_time_and_the_full_date() -> None:
    line = record()
    local = datetime.fromisoformat(str(line["time"])).astimezone()
    assert render_text(line, full_date=True).startswith(local.strftime("%Y-%m-%d %H:%M:%S.000"))


def test_an_error_adds_its_fix_and_code_and_the_traceback_on_request() -> None:
    line = record("request.failed", "Boom.", level="error", error=ERROR)
    rows = render_text(line, utc=True).splitlines()
    assert rows[1:] == [
        "  fix: stop that server.",
        "  code: state.locked · id: 7f3a2c1b · "
        "https://horkoshq.github.io/horkos/reference/errors/#state-locked",
    ]
    full = render_text(line, utc=True, tracebacks=True).splitlines()
    assert full[3:] == ["  Traceback (most recent call last):", "  StateLocked: held"]


def test_paint_colours_the_level() -> None:
    text = render_text(record(), utc=True, paint=lambda level, text: f"<{level}>{text}")
    assert "<info>info    " in text


def test_no_value_can_fake_a_line_or_move_the_cursor() -> None:
    line = record(
        message="a\nfake 09:30 info\x1b[2J" + chr(0x2028), fields={"path": "a b", "q": 'x"y'}
    )
    text = render_text(line, utc=True)
    assert "\n" not in text
    assert "\x1b" not in text
    assert "a\\nfake 09:30 info\\x1b[2J\\u2028" in text
    assert 'path="a b" q="x\\"y"' in text


def test_shown_quotes_only_what_needs_it() -> None:
    assert shown("plain") == "plain"
    assert shown("") == '""'
    assert shown("tab\there") == '"tab\\there"'
    assert shown(3) == "3"
    assert shown({"a": "b\nc"}) == '{"a":"b\\nc"}'


def test_json_safe_escapes_every_control_character() -> None:
    assert json_safe("ok\r\t\x00\x7f" + chr(0x200B)) == "ok\\r\\t\\x00\\x7f\\u200b"


def test_the_formatter_shows_tracebacks_only_when_asked() -> None:
    logged = logging.getLogger("horkos.server").makeRecord(
        "horkos.server", logging.ERROR, __file__, 1, "Boom.", (), None
    )
    logged.horkos = record("request.failed", "Boom.", level="error", error=ERROR)
    assert "Traceback" not in TextFormatter(utc=True).format(logged)
    assert "Traceback" in TextFormatter(utc=True, tracebacks=True).format(logged)
