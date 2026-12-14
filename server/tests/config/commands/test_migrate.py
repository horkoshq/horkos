"""horkos config migrate, with fake versions 1 to 3: the steps, the change, the check of the
result, the question, the backup, --check, --json and the exit codes."""

import json
import stat
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from horkos.cli import app
from horkos.config import (
    CURRENT_VERSION,
    MIGRATIONS,
    ConfigDocument,
    KeyPath,
    Migration,
    set_value,
)
from horkos.config.commands import migrate as command
from tests.config.loader.files import MINIMAL, write
from tests.config.migrations.fakes import FAKE_MIGRATIONS, V1, V3, use_fake_versions

runner = CliRunner()
STEPS = [
    "Steps",
    "~ version 1 to 2   Rename engine.sign_in to engine.auth",
    "~ version 2 to 3   Move port into server",
]


@pytest.fixture(autouse=True)
def fake_versions(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    use_fake_versions(monkeypatch)
    (tmp_path / "roles").mkdir()
    (tmp_path / "roles" / "reviewer.md").write_text("You review.\n", encoding="utf-8")


def terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make standard input a terminal, so migrate asks its question."""

    def is_tty(_: object) -> bool:
        return True

    monkeypatch.setattr(sys.modules["horkos.output.confirm"], "is_tty", is_tty)


def migrate(*args: str, answer: str = "") -> Result:
    return runner.invoke(app, ["config", "migrate", *args], input=answer)


def folder(tmp_path: Path) -> list[str]:
    return sorted(each.name for each in tmp_path.iterdir() if each.is_file())


def test_yes_shows_the_steps_and_the_change_then_writes_with_a_backup(tmp_path: Path) -> None:
    write(tmp_path, V1)
    result = migrate("--yes")
    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert lines[:5] == ["horkos.yaml is version 1; this Horkos reads version 3.", "", *STEPS]
    assert lines[5:9] == ["", "Changes", "--- horkos.yaml (now)", "+++ horkos.yaml (after)"]
    assert "-  sign_in: api-key  # Never the key itself." in lines
    assert "+  auth: api-key  # Never the key itself." in lines
    assert lines[-4:] == [
        "Written",
        "Backup   horkos.yaml.v1.bak",
        "",
        "horkos.yaml is now version 3.",
    ]
    assert (tmp_path / "horkos.yaml").read_text(encoding="utf-8") == V3
    assert (tmp_path / "horkos.yaml.v1.bak").read_text(encoding="utf-8") == V1


def test_it_asks_first_in_a_terminal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    terminal(monkeypatch)
    write(tmp_path, V1)
    result = migrate(answer="y\n")
    assert result.exit_code == 0, result.output
    assert "Apply these changes to horkos.yaml? [y/N] " in result.stdout
    assert (tmp_path / "horkos.yaml").read_text(encoding="utf-8") == V3


@pytest.mark.parametrize("answer", ["\n", "n\n", ""])
def test_any_answer_but_yes_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str
) -> None:
    terminal(monkeypatch)
    write(tmp_path, V1)
    result = migrate(answer=answer)
    assert result.exit_code == 1
    assert result.stdout.endswith("Nothing was written: horkos.yaml is still version 1.\n")
    assert folder(tmp_path) == ["horkos.yaml"]


def test_without_a_terminal_it_refuses_and_names_yes(tmp_path: Path) -> None:
    write(tmp_path, V1)
    result = migrate(answer="y\n")
    assert result.exit_code == 4
    assert result.stderr == (
        "error: this needs an answer from a terminal: Apply these changes to horkos.yaml?\n"
        "fix: pass --yes to answer yes without a terminal, or run the command again in an "
        "interactive terminal.\n" + "code: input.needs-terminal\n"
    )
    assert folder(tmp_path) == ["horkos.yaml"]


def test_check_says_a_migration_is_needed_and_writes_nothing(tmp_path: Path) -> None:
    write(tmp_path, V1)
    result = migrate("--check")
    assert result.exit_code == 1
    assert "Changes" in result.stdout
    assert result.stderr.startswith("error: horkos.yaml is version 1 and needs migrating to 3.\n")
    assert folder(tmp_path) == ["horkos.yaml"]


@pytest.mark.parametrize("args", [(), ("--check",)])
def test_a_current_file_is_left_alone(tmp_path: Path, args: tuple[str, ...]) -> None:
    write(tmp_path, V3)
    result = migrate(*args)
    assert result.exit_code == 0
    assert result.stdout == "horkos.yaml is already version 3.\n"


def test_a_newer_file_needs_a_newer_horkos(tmp_path: Path) -> None:
    write(tmp_path, V3.replace("version: 3", "version: 4"))
    result = migrate("--yes")
    assert result.exit_code == 3
    assert result.stdout.splitlines() == [
        "✗ horkos.yaml:2:10   version",
        "    horkos.yaml is version 4, from a newer Horkos.",
        "    fix: Update Horkos.",
    ]


def test_a_file_without_a_version_gets_the_fix(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL.removeprefix("version: 2\n"))
    result = migrate()
    assert result.exit_code == 3
    assert "horkos.yaml has no version." in result.stdout
    assert "fix: Add version: 2 as the first line." in result.stdout


def test_config_names_the_file(tmp_path: Path) -> None:
    team = tmp_path / "team"
    (team / "roles").mkdir(parents=True)
    (team / "roles" / "reviewer.md").write_text("You review.\n", encoding="utf-8")
    (team / "acme.yaml").write_text(V1, encoding="utf-8", newline="")
    result = migrate("--config", "team/acme.yaml", "--yes")
    assert result.exit_code == 0, result.output
    shown = str(Path("team", "acme.yaml"))  # As the user's system writes paths.
    assert result.stdout.endswith(f"Backup   {shown}.v1.bak\n\n{shown} is now version 3.\n")
    assert (team / "acme.yaml").read_text(encoding="utf-8") == V3


def test_json_reports_the_plan_and_what_was_done(tmp_path: Path) -> None:
    write(tmp_path, V1)
    result = migrate("--yes", "--json")
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert (data["from"], data["to"]) == (1, 3)
    assert data["steps"] == [
        {"from": 1, "to": 2, "description": "Rename engine.sign_in to engine.auth"},
        {"from": 2, "to": 3, "description": "Move port into server"},
    ]
    assert data["diff"].startswith("--- horkos.yaml (now)\n+++ horkos.yaml (after)\n@@")
    assert (data["valid"], data["applied"], data["backup"]) == (True, True, "horkos.yaml.v1.bak")


def test_json_check_writes_nothing(tmp_path: Path) -> None:
    write(tmp_path, V1)
    result = migrate("--check", "--json")
    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert (data["valid"], data["applied"], data["backup"]) == (True, False, None)
    assert data["error"] == "horkos.yaml is version 1 and needs migrating to 3."
    assert folder(tmp_path) == ["horkos.yaml"]


def test_json_needs_yes_to_write(tmp_path: Path) -> None:
    write(tmp_path, V1)
    result = migrate("--json")
    assert result.exit_code == 2
    data = json.loads(result.stdout)
    assert (data["ok"], data["applied"]) == (False, False)
    assert (data["error"], data["fix"]) == (
        "--json can't ask before writing.",
        ["pass --yes to apply the changes."],
    )
    assert folder(tmp_path) == ["horkos.yaml"]


def test_a_result_that_fails_its_checks_is_a_bug_and_nothing_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(document: ConfigDocument) -> None:
        set_value(document, KeyPath.parse("engine.kind"), "nothing-like-it")

    registry = (FAKE_MIGRATIONS[0], Migration(2, "Break engine.kind", broken))
    monkeypatch.setattr(command, "_registry", registry)
    write(tmp_path, V1)
    result = migrate("--yes")
    assert result.exit_code == 1
    assert "Problems" in result.stdout
    assert "engine.kind" in result.stdout
    assert result.stderr.startswith(
        "error: the migrated horkos.yaml doesn't pass its checks, so nothing was written.\n"
    )
    assert command.REPORT_URL in result.stderr
    assert folder(tmp_path) == ["horkos.yaml"]


def test_a_step_that_fails_is_a_bug_and_nothing_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(document: ConfigDocument) -> None:
        set_value(document, KeyPath.parse("nothing.here"), 1)

    monkeypatch.setattr(command, "_registry", (Migration(1, "Break", broken), FAKE_MIGRATIONS[1]))
    write(tmp_path, V1)
    result = migrate("--yes")
    assert result.exit_code == 1
    assert result.stderr == (
        "error: a migration step failed: horkos.yaml has no nothing.here. Nothing was written.\n"
        f"fix: it's a bug in Horkos: please report it at {command.REPORT_URL} with this output.\n"
        + "code: config.migration-failed\n"
    )
    assert folder(tmp_path) == ["horkos.yaml"]


def test_a_read_only_file_is_left_alone_with_the_fix(tmp_path: Path) -> None:
    write(tmp_path, V1)
    (tmp_path / "horkos.yaml").chmod(stat.S_IREAD)
    try:
        result = migrate("--yes")
    finally:
        (tmp_path / "horkos.yaml").chmod(stat.S_IREAD | stat.S_IWRITE)
    assert result.exit_code == 1
    assert result.stderr == (
        "error: horkos.yaml is read-only, so it wasn't changed.\n"
        "fix: Make horkos.yaml writable, then run the command again.\n"
        + "code: config.write-failed\n"
    )
    assert (tmp_path / "horkos.yaml").read_text(encoding="utf-8") == V1


def test_the_real_registry_has_nothing_to_do_for_a_current_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("horkos.config.root.CURRENT_VERSION", CURRENT_VERSION)
    monkeypatch.setattr("horkos.config.migrations.version.CURRENT_VERSION", CURRENT_VERSION)
    monkeypatch.setattr(command, "_registry", MIGRATIONS)
    write(tmp_path, MINIMAL)
    result = migrate("--check")
    assert result.exit_code == 0
    assert result.stdout == "horkos.yaml is already version 2.\n"
