"""horkos ledger migrate, with fake versions 2 and 3: the steps, --check, the question, the
backup, a failed step, a newer ledger, --json and the exit codes."""

import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner, Result

from horkos.cli import app
from horkos.ledger.commands import migrate as migrate_module
from horkos.ledger.migrations.registry import read_migration
from horkos.output import ExitCode
from horkos.state import StateLock, running_server
from tests.ledger.migrations.fakes import (
    FAKE_MIGRATIONS,
    event_rows,
    make_v1_ledger,
    use_fake_versions,
    version_of,
)
from tests.log_kit import LOGGED, logged_ids

runner = CliRunner()
STEPS = [
    "Steps",
    "~ version 1 to 2   Add a trace to each event, and the traces table",
    "~ version 2 to 3   Index events by stream and type, and show the trace in events_readable",
]


@pytest.fixture(autouse=True)
def fake_versions(monkeypatch: pytest.MonkeyPatch) -> None:
    use_fake_versions(monkeypatch)


@pytest.fixture
def old(tmp_path: Path) -> Path:
    return make_v1_ledger(tmp_path / "ledger.db", 20)


def terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make standard input a terminal, so migrate asks its question."""

    def is_tty(_: object) -> bool:
        return True

    monkeypatch.setattr(sys.modules["horkos.output.confirm"], "is_tty", is_tty)


def migrate(path: Path, *args: str, answer: str = "") -> Result:
    return runner.invoke(app, ["ledger", "migrate", "--ledger", str(path), *args], input=answer)


def backups(path: Path) -> list[str]:
    return sorted(each.name for each in path.parent.glob("*.bak"))


def test_check_shows_the_steps_and_writes_nothing(old: Path) -> None:
    result = migrate(old, "--check")
    assert result.exit_code == 1
    assert result.stdout.splitlines() == [
        "The ledger is version 1; this Horkos uses version 3.",
        "",
        *STEPS,
    ]
    assert result.stderr.startswith(
        "error: The ledger is version 1 and needs migrating to 3.\n"
        "fix: run horkos ledger migrate to update it.\n"
    )
    ((code, error_id),) = LOGGED.findall(result.stderr)
    assert code == "ledger.older-version"
    assert logged_ids(old.parent / "logs") == [error_id]
    assert version_of(old) == 1
    assert backups(old) == []


def test_it_asks_then_backs_up_and_migrates(old: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    terminal(monkeypatch)
    before = event_rows(old)
    result = migrate(old, answer="y\n")
    assert result.exit_code == 0, result.output
    backup = old.with_name("ledger.db.v1.bak")
    assert result.stdout.splitlines() == [
        "The ledger is version 1; this Horkos uses version 3.",
        "",
        *STEPS,
        "Back up the ledger and migrate it? [y/N] ",
        "Migrated",
        f"Backup   {backup}",
        "",
        "The ledger is now version 3.",
    ]
    assert version_of(old) == 3
    assert event_rows(backup) == before


@pytest.mark.parametrize("answer", ["\n", "n\n", ""])
def test_any_answer_but_yes_changes_nothing(
    old: Path, monkeypatch: pytest.MonkeyPatch, answer: str
) -> None:
    terminal(monkeypatch)
    result = migrate(old, answer=answer)
    assert result.exit_code == 1
    assert result.stdout.endswith("\nNothing was changed: the ledger is still version 1.\n")
    assert version_of(old) == 1
    assert backups(old) == []


def test_without_a_terminal_it_needs_yes(old: Path) -> None:
    result = migrate(old)
    assert result.exit_code == 4
    assert "pass --yes" in result.stderr
    assert version_of(old) == 1


def test_yes_migrates_without_asking(old: Path) -> None:
    result = migrate(old, "--yes")
    assert result.exit_code == 0, result.output
    assert "[y/N]" not in result.stdout
    assert result.stdout.endswith("The ledger is now version 3.\n")
    assert backups(old) == ["ledger.db.v1.bak"]


def test_an_up_to_date_ledger(old: Path) -> None:
    migrate(old, "--yes")
    result = migrate(old)
    assert (result.exit_code, result.stdout) == (0, "The ledger is already version 3.\n")
    assert migrate(old, "--check").exit_code == 0


def test_a_newer_ledger_is_refused(old: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert migrate(old, "--yes").exit_code == 0
    monkeypatch.setattr("horkos.ledger.layout.SCHEMA_VERSION", 1)  # An older Horkos.
    monkeypatch.setattr("horkos.ledger.migrations.SCHEMA_MIGRATIONS", ())
    result = migrate(old, "--yes")
    assert result.exit_code == 3
    assert result.stderr.startswith(
        f"error: This ledger is version 3, from a newer Horkos: {old}. This one reads version 1.\n"
        f"fix: update Horkos, or restore the backup it made: {old}.v1.bak.\n"
    )
    ((code, error_id),) = LOGGED.findall(result.stderr)
    assert code == "ledger.newer-version"
    assert logged_ids(old.parent / "logs") == [error_id]


def test_a_failed_step(old: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    broken = read_migration(
        "0003_index_streams_and_types.sql", "-- Break\nCREATE INDEX i ON no_such_table (a);\n"
    )
    monkeypatch.setattr("horkos.ledger.migrations.SCHEMA_MIGRATIONS", (FAKE_MIGRATIONS[0], broken))
    result = migrate(old, "--yes")
    assert result.exit_code == 1
    backup = old.with_name("ledger.db.v1.bak")
    lines = result.stderr.splitlines()
    assert lines[0].startswith("error: The migration 0003_index_streams_and_types.sql failed: ")
    assert lines[0].endswith("The ledger was left at version 2.")
    assert lines[1].startswith(f"fix: the backup made first is {backup}. Report the error at")
    assert version_of(old) == 2


def test_json(old: Path) -> None:
    result = migrate(old, "--yes", "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document == {
        "applied": True,
        "ok": True,
        "ledger": str(old),
        "from": 1,
        "to": 3,
        "steps": [
            {"from": 1, "to": 2, "file": "0002_add_traces.sql", "description": STEPS[1][19:]},
            {
                "from": 2,
                "to": 3,
                "file": "0003_index_streams_and_types.sql",
                "description": STEPS[2][19:],
            },
        ],
        "backup": str(old.with_name("ledger.db.v1.bak")),
    }


def test_json_check_and_json_without_yes(old: Path) -> None:
    checked = json.loads(migrate(old, "--check", "--json").stdout)
    assert (checked["ok"], checked["applied"], checked["backup"]) == (False, False, None)
    asked = migrate(old, "--json")
    assert asked.exit_code == 2
    assert json.loads(asked.stdout)["error"] == "--json can't ask before writing."


def test_no_ledger_or_not_a_ledger(tmp_path: Path) -> None:
    missing = migrate(tmp_path / "ledger.db")
    assert missing.exit_code == 1
    assert missing.stderr.startswith(f"error: There's no ledger at {tmp_path / 'ledger.db'}.")
    notes = tmp_path / "notes.txt"
    notes.write_bytes(b"Acme notes. " * 100)
    result = migrate(notes)
    assert result.exit_code == 1
    assert "isn't a ledger" in result.stderr


def test_a_damaged_ledger_isnt_migrated(old: Path) -> None:
    data = bytearray(old.read_bytes())
    data[4096 * 2 : 4096 * 3] = bytes(4096)
    old.write_bytes(bytes(data))
    result = migrate(old, "--yes")
    assert result.exit_code == 1
    assert "is damaged" in result.stderr
    assert backups(old) == []


def test_migrated_meanwhile_by_another_process(old: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Between reading the version and opening the store, a process that takes no lock, such as
    an older Horkos, migrated it."""
    assert migrate(old, "--yes").exit_code == 0

    def still_old(*_: object) -> int:
        return 1

    monkeypatch.setattr("horkos.ledger.commands.migrate._version", still_old)
    result = migrate(old, "--yes", "--json")
    assert result.exit_code == 0
    document = json.loads(result.stdout)
    assert (document["applied"], document["backup"]) == (True, None)


def test_refused_with_exit_4_while_the_server_holds_the_folder(old: Path) -> None:
    with StateLock.acquire(old.parent, "server") as lock:
        lock.record(listening=("http://127.0.0.1:8787",))
        result = migrate(old, "--yes")
        document = json.loads(migrate(old, "--check", "--json").stdout)
    assert result.exit_code == ExitCode.REFUSED
    lines = result.stderr.splitlines()
    assert lines[0] == "error: Another Horkos server is already using this state folder."
    assert lines[1].startswith(f"  Process {os.getpid()} started at ")
    assert lines[1].endswith(", listening on http://127.0.0.1:8787.")
    assert lines[2].startswith("fix: stop that server (horkos stop, or Ctrl+C in its terminal)")
    assert result.stdout == ""
    assert version_of(old) == 1
    assert backups(old) == []
    assert document == {
        "ok": False,
        "applied": False,
        "ledger": str(old),
        "holder": lock.holder.data(),
        "error": "Another Horkos server is already using this state folder.",
        "fix": [
            "stop that server (horkos stop, or Ctrl+C in its terminal), or point this one at "
            "another state folder with paths.state or --ledger."
        ],
        "code": "state.locked",
        "error_id": None,  # Refused before the command's log starts: nothing to look up.
    }
    assert migrate(old, "--yes").exit_code == 0  # Once the server has stopped.


def test_it_holds_the_lock_for_the_whole_migration(
    old: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str | None] = []
    real = migrate_module._migrate  # pyright: ignore[reportPrivateUsage]

    def migrate_and_check(*args: Any) -> None:
        holder = running_server(old.parent)
        seen.append(holder.purpose if holder else None)
        real(*args)

    monkeypatch.setattr(migrate_module, "_migrate", migrate_and_check)
    assert migrate(old, "--yes").exit_code == 0
    assert seen == ["ledger migrate"]
    assert running_server(old.parent) is None
    assert not (old.parent / "server.json").exists()


def test_a_lock_file_that_cant_be_opened_fails_with_the_fix(
    old: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def denied(folder: Path, purpose: str) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(StateLock, "acquire", denied)
    result = migrate(old, "--yes")
    assert result.exit_code == 1
    assert result.stderr == (
        f"error: Can't lock the state folder {old.parent}: Permission denied.\n"
        "fix: check that you can write to the ledger's folder.\n" + "code: state.cant-lock\n"
    )
