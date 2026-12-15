"""horkos restore FILE and horkos restore --undo, through the CLI: the preview and the question
(the project's name when events would be lost, yes or no otherwise, --yes for scripts, --json
only with --yes), what it says after, and its refusals. test_restore_safety.py covers the
dangers themselves; here it's what the person sees."""

import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from horkos.cli import app
from horkos.ledger import LedgerStore
from horkos.state import LEDGER_NAME
from tests.backups.kit import age_key, backup, build, events, state_bytes
from tests.config.loader.files import MINIMAL, write
from tests.ledger.helpers import fill

runner = CliRunner()


def always(_: object) -> bool:
    return True


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "acme"
    folder.mkdir()
    write(folder, MINIMAL)
    monkeypatch.chdir(folder)
    monkeypatch.setenv("COLUMNS", "300")
    return folder


@pytest.fixture
def state(project: Path) -> Path:
    """This project's state folder, with a ledger of 4 events."""
    found = Path(runner.invoke(app, ["state", "path"]).stdout.splitlines()[0])
    with LedgerStore.create(found / LEDGER_NAME) as store:
        fill(store, 4)
    return found


@pytest.fixture
def older(state: Path) -> Path:
    """A backup of the 4 events, before 2 more: restoring it loses those 2."""
    made = Path(json.loads(runner.invoke(app, ["backup", "--json"]).stdout)["path"])
    with LedgerStore.open(state / LEDGER_NAME) as store:
        fill(store, 2)
    return made


def restore(*args: str, stdin: str | None = None) -> Result:
    return runner.invoke(app, ["restore", *args], input=stdin)


def terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys.modules["horkos.output.confirm"], "is_tty", always)


def flat(text: str) -> str:
    return " ".join(text.split())


@pytest.mark.parametrize("args", [[], ["x.horkos-backup", "--undo"]], ids=["neither", "both"])
def test_one_backup_or_undo_is_needed(project: Path, args: list[str]) -> None:
    result = restore(*args)
    assert result.exit_code == 2
    assert result.stderr.startswith("error: Name one backup to restore, or pass --undo, not both.")
    assert "code: backup.not-found" in result.stderr
    document = json.loads(restore(*args, "--json").stdout)
    assert (document["command"], document["ok"]) == ("horkos restore", False)


def test_yes_restores_and_says_how_to_undo(state: Path, older: Path) -> None:
    result = restore(str(older), "--yes")
    assert result.exit_code == 0, result.stderr
    [pre] = (state / "backups").glob("pre-restore-*")
    text = flat(result.stdout)
    assert (
        "This backup is less than a minute older than your ledger: 2 events made since it" in text
    )
    assert f"Restored {older.name}: 4 events, the last at " in text
    assert f"Before it {pre}" in text
    assert result.stdout.splitlines()[-1] == "Restored. Run horkos restore --undo to undo it."
    assert len(events(state / LEDGER_NAME)) == 4


def test_json_with_yes_gives_the_preview_and_the_result(state: Path, older: Path) -> None:
    document = json.loads(restore(str(older), "--yes", "--json").stdout)
    [pre] = (state / "backups").glob("pre-restore-*")
    assert document == {
        "command": "horkos restore", "backup": str(older), "events": 4, "current_events": 6,
        "difference": document["difference"], "dangerous": True, "ok": True, "applied": True,
        "files_held": 0, "files_filled": 0, "files_missing": 0, "pre_restore": str(pre),
    }  # fmt: skip


def test_json_without_yes_changes_nothing(state: Path, older: Path) -> None:
    before = state_bytes(state)
    result = restore(str(older), "--json")
    assert result.exit_code == 2
    document = json.loads(result.stdout)
    assert (document["applied"], document["code"]) == (False, "input.needs-terminal")
    assert state_bytes(state) == before


def test_losing_events_asks_for_the_projects_name(
    state: Path, older: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    terminal(monkeypatch)
    before = state_bytes(state)
    declined = restore(str(older), stdin="acme\n")
    assert declined.exit_code == 1
    assert "Type Acme to replace this ledger with the backup" in declined.stdout
    assert declined.stdout.splitlines()[-1] == "Nothing was changed."
    assert state_bytes(state) == before
    assert restore(str(older), stdin="Acme\n").exit_code == 0
    assert len(events(state / LEDGER_NAME)) == 4


def test_losing_nothing_is_yes_or_no_and_needs_a_terminal(
    state: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    same = Path(json.loads(runner.invoke(app, ["backup", "--json"]).stdout)["path"])
    refused = restore(str(same))
    assert refused.exit_code == 4
    assert "pass --yes" in refused.stderr
    terminal(monkeypatch)
    result = restore(str(same), stdin="y\n")
    assert result.exit_code == 0, result.stderr
    assert "Restore this backup? [y/N]" in result.stdout
    assert "Type Acme" not in result.stdout


def test_another_projects_backup_is_refused_with_a_warning(state: Path, tmp_path: Path) -> None:
    theirs = backup(build(tmp_path / "other", events=1, name="other-9f9f9f")).path
    result = restore(str(theirs), "--yes")
    assert result.exit_code == 4
    assert "code: restore.other-project" in result.stderr
    document = json.loads(restore(str(theirs), "--yes", "--json").stdout)
    assert (document["command"], document["applied"], document["code"]) == (
        "horkos restore", False, "restore.other-project")  # fmt: skip
    moved = restore(str(theirs), "--yes", "--other-project")
    assert moved.exit_code == 0, moved.stderr
    assert "Warning: this backup is of another project, other-9f9f9f." in flat(moved.stdout)


def test_undo_puts_back_what_was_there_and_nothing_to_undo_is_refused(
    state: Path, older: Path
) -> None:
    nothing = restore("--undo", "--yes")
    assert nothing.exit_code == 1
    assert "code: restore.nothing-to-undo" in nothing.stderr
    before = events(state / LEDGER_NAME)
    assert restore(str(older), "--yes").exit_code == 0
    undone = restore("--undo", "--yes")
    assert undone.exit_code == 0, undone.stderr
    assert undone.stdout.splitlines()[-1] == "Undone. Run horkos restore --undo to undo it."
    assert events(state / LEDGER_NAME) == before


def test_after_a_restore_a_changed_config_is_pointed_out(
    project: Path, state: Path, older: Path
) -> None:
    (project / "roles" / "reviewer.md").write_text("You review twice.\n", encoding="utf-8")
    result = restore(str(older), "--yes")
    assert (
        "Config the backup's config snapshot differs from yours now, which wasn't changed. "
        f"Compare: horkos backup show {older} --config DIR" in flat(result.stdout)
    )


def test_a_folder_without_a_ledger_keeps_nothing_first(state: Path, older: Path) -> None:
    for name in (LEDGER_NAME, f"{LEDGER_NAME}-wal", f"{LEDGER_NAME}-shm"):
        (state / name).unlink(missing_ok=True)
    result = restore(str(older), "--yes")
    assert result.exit_code == 0, result.stderr
    text = flat(result.stdout)
    assert "Current no ledger" in text
    assert "First nothing to back up: there's no ledger" in text
    assert "Before it nothing to keep: there was no ledger" in text
    assert not list((state / "backups").glob("pre-restore-*"))


def test_a_backup_encrypted_to_a_key_restores_with_its_identity(
    state: Path, tmp_path: Path
) -> None:
    key, public = age_key(tmp_path)
    locked = Path(
        json.loads(runner.invoke(app, ["backup", "--to", public, "--json"]).stdout)["path"]
    )
    refused = restore(str(locked), "--yes")
    assert refused.exit_code == 1
    assert "code: backup.encrypted-needs-key" in refused.stderr
    assert restore(str(locked), "--yes", "-i", str(key)).exit_code == 0


def test_ledger_names_the_state_folder_without_reading_the_config(state: Path, older: Path) -> None:
    result = restore(str(older), "--yes", "--ledger", str(state / LEDGER_NAME), "--json")
    assert result.exit_code == 0, result.stderr
    assert json.loads(result.stdout)["applied"] is True
