"""horkos ledger check: a ledger that passes, one with findings, --json, and no ledger."""

import json
import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.ledger import LedgerError

runner = CliRunner()


def drop_a_trigger(path: Path) -> None:
    connection = sqlite3.connect(path, autocommit=True)
    try:
        connection.execute("DROP TRIGGER events_refuse_delete")
    finally:
        connection.close()


def test_a_sound_ledger(ledger: Path) -> None:
    result = runner.invoke(app, ["ledger", "check"])
    assert (result.exit_code, result.stdout) == (0, "The ledger passed every check.\n")
    document = json.loads(runner.invoke(app, ["ledger", "check", "--json"]).stdout)
    assert (document["ok"], document["items"], document["ledger"]) == (True, [], str(ledger))


def test_each_finding_is_a_danger_item(ledger: Path) -> None:
    drop_a_trigger(ledger)
    result = runner.invoke(app, ["ledger", "check"])
    assert result.exit_code == 1
    assert result.stdout == (
        "✗ trigger events_refuse_delete   The trigger events_refuse_delete is missing.\n"
    )
    assert result.stderr == (
        f"error: The ledger failed 1 check: {ledger}.\n"
        "fix: stop the room server and restore a backup of it,\n"
        "fix: or save what's readable with horkos ledger export --output FILE.\n"
    )


def test_the_fix_names_the_newest_backup(ledger: Path) -> None:
    drop_a_trigger(ledger)
    backup = ledger.with_name("ledger.db.v1.bak")
    backup.write_bytes(b"")
    result = runner.invoke(app, ["ledger", "check"])
    assert f"fix: stop the room server and restore the newest backup, {backup},\n" in result.stderr


def test_json(ledger: Path) -> None:
    drop_a_trigger(ledger)
    result = runner.invoke(app, ["ledger", "check", "--json"])
    assert result.exit_code == 1
    document = json.loads(result.stdout)
    assert document["ok"] is False
    assert document["items"] == [
        {
            "tone": "danger",
            "what": "The trigger events_refuse_delete is missing.",
            "where": "trigger events_refuse_delete",
        }
    ]


def test_no_ledger(tmp_path: Path) -> None:
    result = runner.invoke(app, ["ledger", "check", "--ledger", str(tmp_path / "ledger.db")])
    assert result.exit_code == 1
    assert result.stderr.startswith(f"error: There's no ledger at {tmp_path / 'ledger.db'}.")


def test_a_folder_isnt_a_ledger(tmp_path: Path) -> None:
    result = runner.invoke(app, ["ledger", "check", "--ledger", str(tmp_path)])
    assert result.exit_code == 1


def test_a_ledger_that_cant_be_opened(ledger: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(_: Path) -> list[object]:
        what = f"Can't open the ledger at {ledger}: unable to open database file."
        raise LedgerError(what, code="ledger.cant-open")

    monkeypatch.setattr("horkos.ledger.commands.check.full_check", refused)
    result = runner.invoke(app, ["ledger", "check"])
    assert result.exit_code == 1
    assert result.stderr == (
        f"error: Can't open the ledger at {ledger}: unable to open database file.\n"
        "fix: check the path to the ledger file.\n"
        "code: ledger.cant-open\n"
    )
