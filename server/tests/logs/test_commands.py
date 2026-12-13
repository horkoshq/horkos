"""horkos logs: every flag, through the CLI, on segments written by hand."""

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from horkos.cli import app
from horkos.logs import commands
from horkos.logs.reader import Follower, Line
from tests.log_kit import T0, record, write_segment

runner = CliRunner()
ERROR = {
    "code": "internal.unexpected", "id": "7f3a2c1b", "type": "RuntimeError",
    "cause_chain": [{"type": "RuntimeError", "message": "Boom."},
                    {"type": "OSError", "message": "[Errno 28] No space left on device"}],
    "affected": "the request GET /boom", "action": "answered 500 with the error id",
    "fix": "run horkos logs --error 7f3a2c1b.", "docs": "https://example.org/#x",
    "traceback": "Traceback (most recent call last):\nRuntimeError: Boom.",
}  # fmt: skip


@pytest.fixture
def state(tmp_path: Path) -> Path:
    folder = tmp_path / "state"
    write_segment(folder / "logs", [
        record("server.starting", "Starting Horkos 0.1.0.", at=0),
        record("server.listening", "Listening on http://127.0.0.1:8787.", at=1),
        record("request.started", "GET /boom arrived.", at=2, level="debug",
               context={"request_id": "r1", "agent": "lead"}),
        record("request.failed", "Boom.", at=3, level="error",
               context={"request_id": "r1", "agent": "lead"}, error=ERROR),
        record("server.stopping_now", "Stopping now: out of time.", at=4, level="warning",
               context={"unit": "T-18", "room": "acme"}),
    ])  # fmt: skip
    return folder


def logs(state: Path, *args: str) -> Result:
    return runner.invoke(app, ["logs", "--ledger", str(state / "ledger.db"), "--utc", *args])


def messages(result: Result) -> list[str]:
    assert result.exit_code == 0, result.output
    return [json.loads(line)["message"] for line in result.stdout.splitlines()]


def test_every_record_in_order_with_a_hint(state: Path) -> None:
    result = logs(state)
    assert result.exit_code == 0
    rows = result.stdout.splitlines()
    assert rows[0] == (
        "2026-12-13 09:30:00.000 info    Starting Horkos 0.1.0.  event=server.starting"
    )
    assert "  fix: run horkos logs --error 7f3a2c1b." in rows
    assert rows[-1] == (
        f"5 records from {state / 'logs'}. Run horkos logs --error 7f3a2c1b to see the last "
        "error in full."
    )
    assert "Traceback" not in result.stdout  # Only --error shows it.


def test_json_is_one_record_per_line(state: Path) -> None:
    lines = [json.loads(line) for line in logs(state, "--json").stdout.splitlines()]
    assert [line["event"] for line in lines][:2] == ["server.starting", "server.listening"]
    assert lines[3]["error"]["id"] == "7f3a2c1b"


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--level", "warning"], ["Boom.", "Stopping now: out of time."]),
        (["--event", "server."], ["Starting Horkos 0.1.0.", "Listening on http://127.0.0.1:8787.",
                                  "Stopping now: out of time."]),
        (["--event", "request.failed"], ["Boom."]),
        (["--agent", "lead"], ["GET /boom arrived.", "Boom."]),
        (["--request", "r1", "--level", "error"], ["Boom."]),
        (["--unit", "T-18"], ["Stopping now: out of time."]),
        (["--room", "acme"], ["Stopping now: out of time."]),
        (["--grep", "BOOM"], ["GET /boom arrived.", "Boom."]),
        (["--since", "2026-12-13T09:30:03+00:00", "--until", "2026-12-13T09:30:03+00:00"],
         ["Boom."]),
    ],
)  # fmt: skip
def test_each_filter_flag(state: Path, args: list[str], expected: list[str]) -> None:
    assert messages(logs(state, "--json", *args)) == expected


def test_since_takes_a_duration(state: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    later = T0 + timedelta(minutes=10, seconds=3)

    class Clock(datetime):
        @classmethod
        def now(cls, tz: object = None) -> "Clock":  # pyright: ignore[reportIncompatibleMethodOverride]
            return cls.fromtimestamp(later.timestamp(), UTC)

    monkeypatch.setattr("horkos.logs.filters.datetime", Clock)
    assert messages(logs(state, "--json", "--since", "10m")) == [
        "Boom.",
        "Stopping now: out of time.",
    ]


def test_error_shows_it_in_full_then_its_timeline(state: Path) -> None:
    result = logs(state, "--error", " 7f3a2c1b ")
    assert result.exit_code == 0
    text = result.stdout
    assert text.startswith("Error 7f3a2c1b: internal.unexpected\n")
    assert "  Traceback (most recent call last):" in text
    assert "Caused by 1" in text
    assert "OSError: [Errno 28] No space left on device" in text
    assert "the request GET /boom" in text
    assert "answered 500 with the error id" in text
    before = text.split("Before it: 1 record from the two minutes before")[1]
    assert "GET /boom arrived." in before
    assert "Listening" not in before  # Another context.
    data = json.loads(logs(state, "--error", "7f3a2c1b", "--json").stdout)
    assert (data["error"]["message"], [line["message"] for line in data["timeline"]]) == (
        "Boom.", ["GET /boom arrived."]
    )  # fmt: skip


def test_an_unknown_error_id_says_why_it_may_be_gone(state: Path) -> None:
    result = logs(state, "--error", "00000000")
    assert result.exit_code == 1
    assert result.stderr.splitlines() == [
        f"error: No log record has the error id 00000000 in {state / 'logs'}.",
        "fix: copy the id from the error again; a record past logging.keep_days, or over the "
        "folder's size cap, was deleted.",
        "code: logs.no-such-error",
    ]


def test_path_prints_the_folder_even_before_it_exists(tmp_path: Path) -> None:
    assert logs(tmp_path, "--path").stdout == f"{tmp_path / 'logs'}\n"
    data = json.loads(logs(tmp_path, "--path", "--json").stdout)
    assert data == {"command": "horkos logs", "ok": True, "path": str(tmp_path / "logs")}


def test_no_folder_is_an_error_with_a_fix(tmp_path: Path) -> None:
    result = logs(tmp_path)
    assert result.exit_code == 1
    assert result.stderr.startswith("error: There are no logs for this project yet: ")
    data = json.loads(logs(tmp_path, "--json").stdout)
    assert (data["ok"], data["code"]) == (False, "logs.no-folder")


def test_a_bad_time_is_a_usage_error(state: Path) -> None:
    result = logs(state, "--since", "soon")
    assert result.exit_code == 2
    assert "code: logs.bad-setting" in result.stderr


def test_partial_lines_are_counted_and_a_quiet_log_suggests_narrowing(tmp_path: Path) -> None:
    path = write_segment(tmp_path / "logs", [record()])
    with path.open("a", encoding="utf-8") as file:
        file.write("{cut short by a crash\n")
    rows = logs(tmp_path).stdout.splitlines()
    assert rows[-1] == (
        f"1 record from {tmp_path / 'logs'}. Skipped 1 partial line. Run horkos logs --level "
        "warning --since 1h to narrow down, or add --event, --agent or --grep."
    )


def test_follow_prints_what_is_written_after_the_existing_records(
    state: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def once(follower: Follower, show: Callable[[Line], object]) -> None:
        write_segment(state / "logs", [record(message="written later", at=9)], pid=99, at=9)
        for line in follower.poll():
            show(line)
        raise KeyboardInterrupt  # Ctrl-C ends --follow.

    monkeypatch.setattr(commands, "follow", once)
    result = logs(state, "--follow", "--json")
    assert result.exit_code == 0
    assert messages(result)[-1] == "written later"
    assert len(messages(result)) == 6
