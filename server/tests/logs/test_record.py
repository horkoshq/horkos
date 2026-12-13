"""The record: its fields in a fixed order, each with its type, built where it's logged."""

import enum
import json
import logging
import math
from datetime import UTC, date, datetime
from pathlib import Path, PurePosixPath

import pytest

from horkos.logs import log_context
from horkos.logs.emit import record_extra
from horkos.logs.reader import error_of
from horkos.logs.record import FIELDS, JsonFormatter, build, clean, structured


def make(
    name: str = "horkos.server", level: int = logging.INFO, **extra: object
) -> logging.LogRecord:
    found = logging.getLogger(name).makeRecord(name, level, __file__, 1, "Listening.", (), None)
    for key, value in extra.items():
        setattr(found, key, value)
    return found


def event_record(fields: dict[str, object]) -> logging.LogRecord:
    """A record of server.listening with `fields`, as event() makes it."""
    found = make()
    found.__dict__.update(record_extra("server.listening", fields))
    return found


class Colour(enum.Enum):
    RED = "red"


def test_the_fields_come_in_order_with_their_types() -> None:
    with log_context(request_id="7f3a", agent="lead"):
        line = build(event_record({"port": 8787}))
    assert tuple(line) == ("time", "level", "event", "message", "context", "fields", "process")
    assert tuple(line) == FIELDS[:-1]
    assert datetime.fromisoformat(str(line["time"])).tzinfo == UTC
    assert str(line["time"]).endswith("+00:00")
    assert len(str(line["time"]).split(".")[1].split("+")[0]) == 6  # Microseconds.
    assert (line["level"], line["event"], line["message"]) == (
        "info",
        "server.listening",
        "Listening.",
    )
    assert line["context"] == {"request_id": "7f3a", "agent": "lead"}
    assert line["fields"] == {"port": 8787}
    assert line["process"] == {"pid": make().process, "logger": "horkos.server"}


def test_an_error_comes_last_with_its_traceback() -> None:
    try:
        raise ValueError("bad port")
    except ValueError as error:
        logged = make(level=logging.ERROR, exc_info=(ValueError, error, error.__traceback__))
    line = build(logged)
    assert tuple(line) == FIELDS
    error = error_of(line)
    assert error["code"] == "internal.unexpected"
    assert error["action"] == "logged by horkos.server"
    assert "ValueError: bad port" in str(error["traceback"])


def test_a_given_error_object_is_kept_and_gets_the_traceback() -> None:
    line = build(make(horkos_error={"code": "state.locked", "id": "7f3a2c1b"}))
    assert line["error"] == {"code": "state.locked", "id": "7f3a2c1b"}


def test_a_library_record_and_a_python_warning_have_their_events() -> None:
    assert build(make("aiohttp.server"))["event"] == "library.logged"
    assert build(make("py.warnings"))["event"] == "python.warning"


def test_structured_reuses_the_record_built_by_the_queue() -> None:
    built = {"event": "server.listening"}
    assert structured(make(horkos=built)) is built
    assert structured(make())["event"] == "library.logged"


def test_json_is_one_ascii_line() -> None:
    text = JsonFormatter().format(event_record({"name": "café\n"}))
    assert "\n" not in text
    assert text.isascii()
    assert json.loads(text)["fields"] == {"name": "café\n"}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (True, True),
        (3, 3),
        (1.5, 1.5),
        (math.inf, "inf"),
        (math.nan, "nan"),
        ("text", "text"),
        (PurePosixPath("/srv/acme"), "/srv/acme"),
        (datetime(2026, 12, 13, 9, 30, tzinfo=UTC), "2026-12-13T09:30:00+00:00"),
        (date(2026, 12, 13), "2026-12-13"),
        (Colour.RED, "red"),
        ({"a": (1, Path("x"))}, {"a": [1, "x"]}),
        ({1: {2}}, {"1": [2]}),
    ],
)
def test_clean_keeps_each_type_json_can_hold(value: object, expected: object) -> None:
    assert clean(value) == expected


def test_clean_refuses_other_objects_in_the_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(TypeError, match="can't hold a object"):
        clean(object())
    monkeypatch.delenv("HORKOS_LOG_STRICT")
    assert clean(object()) == "<object>"  # Its type only: its text could hold anything.
    deep: list[object] = []
    for _ in range(12):
        deep = [deep]
    assert "<list>" in json.dumps(clean(deep))
