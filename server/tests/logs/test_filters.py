"""The filters of horkos logs: level, time, event, context and text."""

from datetime import timedelta

import pytest

from horkos.logs.filters import BadLogsOption, Filters, make_filters, parse_when
from tests.log_kit import T0, record


@pytest.mark.parametrize(
    ("given", "back"),
    [("30s", timedelta(seconds=30)), ("10m", timedelta(minutes=10)),
     ("2h", timedelta(hours=2)), (" 3d ", timedelta(days=3))],
)  # fmt: skip
def test_a_duration_is_back_from_now(given: str, back: timedelta) -> None:
    assert parse_when("--since", given, T0) == T0 - back


def test_a_time_is_iso_and_local_when_it_has_no_offset() -> None:
    assert parse_when("--since", "2026-12-13T09:30:00+00:00", T0) == T0
    naive = parse_when("--until", "2026-12-13T09:30", T0)
    assert naive.tzinfo is not None
    assert (
        naive.replace(tzinfo=None).isoformat()
        == naive.astimezone().replace(tzinfo=None).isoformat()
    )


def test_anything_else_is_refused_with_the_flag() -> None:
    with pytest.raises(BadLogsOption) as raised:
        parse_when("--since", "yesterday", T0)
    assert raised.value.what == "--since is 'yesterday', which isn't a duration or a time."
    assert raised.value.code == "logs.bad-setting"


def test_each_filter() -> None:
    context = {"agent": "lead", "request_id": "r1"}
    line = record("server.stopping", "Stopping (horkos stop).", at=10, level="warning",
                  context=context, fields={"reason": "Horkos Stop"})  # fmt: skip
    assert Filters().passes(line)
    assert Filters(level="warning").passes(line)
    assert not Filters(level="error").passes(line)
    assert Filters(since=T0, until=T0 + timedelta(seconds=10)).passes(line)
    assert not Filters(since=T0 + timedelta(seconds=11)).passes(line)
    assert not Filters(until=T0 + timedelta(seconds=9)).passes(line)
    assert Filters(event="server.stopping").passes(line)
    assert Filters(event="server.").passes(line)
    assert not Filters(event="server").passes(line)
    assert not Filters(event="server.stop").passes(line)
    assert Filters(context=(("agent", "lead"), ("request_id", "r1"))).passes(line)
    assert not Filters(context=(("agent", "reviewer"),)).passes(line)
    assert Filters(grep="horkos STOP").passes(line)
    assert not Filters(grep="restart").passes(line)
    assert Filters(level="error").passes(record(level="library"))  # A level it doesn't know.


def test_make_filters_from_the_options() -> None:
    found = make_filters(level=None, since="10m", until=None, event="engine.",
                         context={"agent": "lead", "unit": None, "request": "r1"},
                         grep="x", now=T0)  # fmt: skip
    assert found == Filters("debug", T0 - timedelta(minutes=10), None, "engine.",
                            (("agent", "lead"), ("request_id", "r1")), "x")  # fmt: skip
    assert make_filters(level="info", since=None, until=None, event=None, context={},
                        grep=None).since is None  # fmt: skip
