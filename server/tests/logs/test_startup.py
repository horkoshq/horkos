"""The start-up record, and a command that changes state logged to its own segment."""

import io
import platform
from pathlib import Path

import pytest
import typer

from horkos import __version__
from horkos.ledger import LedgerError
from horkos.logs import (
    BadLogLevel,
    LogSettings,
    log_failure,
    logged_command,
    running,
    startup_fields,
)
from horkos.logs.reader import Tally, read_all
from horkos.output import Console
from tests.log_kit import LOGGED


def test_the_startup_fields_say_what_a_bug_report_needs(tmp_path: Path) -> None:
    found = startup_fields(
        LogSettings(), config=tmp_path / "horkos.yaml", state=tmp_path, chosen_by="standard",
        engine="fake", listeners=["127.0.0.1:8787"],
    )  # fmt: skip
    assert list(found) == [
        "version", "python", "python_implementation", "os", "os_release", "arch", "config",
        "state", "state_chosen_by", "engine", "listeners", "log_levels", "pid", "argv0",
    ]  # fmt: skip
    assert (found["version"], found["python"]) == (__version__, platform.python_version())
    assert found["log_levels"] == {"file": "info", "console": "info", "areas": {}}


def records(state: Path) -> list[dict[str, object]]:
    return list(read_all(state / "logs", Tally()))


def test_a_logged_command_writes_its_start_and_stops_after(tmp_path: Path) -> None:
    with logged_command("ledger migrate", tmp_path, environ={}):
        assert running() is not None
    assert running() is None
    (line,) = records(tmp_path)
    assert (line["event"], line["context"]) == ("command.started", {"command": "ledger migrate"})
    assert line["fields"]["state"] == str(tmp_path)  # pyright: ignore[reportIndexIssue, reportCallIssue, reportArgumentType]


def console() -> tuple[Console, io.StringIO]:
    err = io.StringIO()
    return Console(command="ledger migrate", stdout=io.StringIO(), stderr=err, environ={}), err


def test_a_failure_is_logged_once_and_its_id_shown(tmp_path: Path) -> None:
    out, err = console()
    with pytest.raises(typer.Exit), logged_command("ledger migrate", tmp_path, environ={}):
        out.fail("The ledger is busy.", "wait for it.", error_code="ledger.cant-open")
    ((code, error_id),) = LOGGED.findall(err.getvalue())
    failed = [line for line in records(tmp_path) if line["event"] == "command.failed"]
    assert len(failed) == 1
    error = failed[0]["error"]
    assert isinstance(error, dict)
    assert (error["id"], error["code"], error["type"]) == (  # pyright: ignore[reportUnknownMemberType]
        error_id, code, "horkos.logs.startup.CommandFailed"
    )  # fmt: skip
    assert error["affected"] == "horkos ledger migrate"  # pyright: ignore[reportUnknownMemberType]


def test_the_exception_being_handled_is_logged_itself_or_as_the_cause(tmp_path: Path) -> None:
    same = LedgerError("There's no ledger.", "run horkos serve.", code="ledger.missing")
    with logged_command("ledger list", tmp_path, environ={}):
        try:
            raise same
        except LedgerError:
            log_failure(same.what, same.fix, same.code, same)
            log_failure("Can't list the ledger.", "retry.", "ledger.cant-open", same)
    failed = [line["error"] for line in records(tmp_path) if line["event"] == "command.failed"]
    chains = [[link["type"] for link in error["cause_chain"]] for error in failed]  # pyright: ignore[reportIndexIssue, reportCallIssue, reportArgumentType, reportUnknownVariableType]
    assert chains == [
        ["horkos.ledger.errors.LedgerError"],
        ["horkos.logs.startup.CommandFailed", "horkos.ledger.errors.LedgerError"],
    ]


def test_outside_a_logged_command_nothing_is_logged() -> None:
    assert log_failure("What.", "fix.", "ledger.missing", None) == ""


def test_a_bad_level_variable_is_refused_before_anything_starts(tmp_path: Path) -> None:
    with (
        pytest.raises(BadLogLevel),
        logged_command("x", tmp_path, environ={"HORKOS_LOG_LEVEL": "x"}),
    ):
        pass
    assert not (tmp_path / "logs").exists()
