"""horkos backup auto, enable, disable and run, through the CLI: the status screen off and on, the
diff enable shows and writes (comments kept), --yes and the refusal without a terminal, disable
deleting nothing, and run's exit codes: 0 made or skipped, 1 failed, 3 a bad horkos.yaml, 4
locked."""

import json
import sys
import threading
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from horkos.backups.automatic import checks, run_command
from horkos.backups.lock import backup_lock
from horkos.cli import app
from horkos.config import load_config
from horkos.ledger import LedgerStore
from horkos.state import LEDGER_NAME
from tests.backups.kit import age_or_skip
from tests.config.loader.files import MINIMAL, write
from tests.ledger.helpers import fill

runner = CliRunner()
COMMENTED = MINIMAL.replace("version: 2\n", "# Acme's room.\nversion: 2  # Keep this.\n")


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "acme"
    folder.mkdir()
    write(folder, COMMENTED)
    monkeypatch.chdir(folder)
    monkeypatch.setenv("COLUMNS", "300")
    return folder


@pytest.fixture
def state(project: Path) -> Path:
    found = Path(runner.invoke(app, ["state", "path"]).stdout.splitlines()[0])
    with LedgerStore.create(found / LEDGER_NAME) as store:
        fill(store, 3)
    return found


def auto(*args: str, answer: str | None = None) -> Result:
    return runner.invoke(app, ["backup", "auto", *args], input=answer)


def text(project: Path) -> str:
    return (project / "horkos.yaml").read_text(encoding="utf-8")


def test_the_status_says_off_and_how_to_turn_it_on(state: Path) -> None:
    result = auto()
    assert result.exit_code == 0, result.stderr
    assert result.stdout.splitlines() == [
        "Automatic backups: off. Turn them on with horkos backup auto enable.",
        "",
        "Last backup:   none yet",
        "Kept:          0 automatic backups, 0 bytes in all",
    ]
    assert auto("status").stdout == result.stdout


def test_enable_shows_the_diff_it_writes_and_keeps_the_comments(
    project: Path, state: Path, tmp_path: Path
) -> None:
    disk = tmp_path / "usb"
    disk.mkdir()
    result = auto("enable", "--every", "1h", "--keep-last", "3", "--folder", str(disk), "--yes")
    assert result.exit_code == 0, result.stderr
    after = text(project)
    assert after.startswith("# Acme's room.\nversion: 2  # Keep this.\n")
    added = [line[1:] for line in result.stdout.splitlines()
             if line.startswith("+") and not line.startswith("+++")]  # fmt: skip
    assert all(line in after.splitlines() for line in added)
    assert "    every: 1h" in after
    assert "    keep_last: 3" in after
    loaded = load_config(project / "horkos.yaml", environ={}, cwd=project)
    assert loaded.config.backups.automatic.folder == str(disk)
    assert f"Backups go to {disk}. Not encrypted." in result.stdout
    assert "Turned on automatic backups in horkos.yaml." in result.stdout
    status = auto()
    assert f"Automatic backups: on, every hour, in {disk}" in status.stdout
    assert "Keeping the newest 3." in status.stdout
    assert auto("enable", "--yes").stdout.endswith(
        "Automatic backups are on already in horkos.yaml.\n")  # fmt: skip


def test_enable_refuses_a_folder_that_isnt_there_and_writes_nothing(
    project: Path, state: Path, tmp_path: Path
) -> None:
    missing = tmp_path / "usb" / "horkos"
    result = auto("enable", "--folder", str(missing), "--yes")
    assert result.exit_code == 1
    assert f"The folder {missing} isn't there" in result.stderr
    assert not missing.exists()
    assert text(project) == COMMENTED


def test_enable_warns_when_the_backups_share_the_state_folders_disk(state: Path) -> None:
    result = auto("enable", "--yes")
    assert result.exit_code == 0, result.stderr
    assert "Warning: that's the same disk as the state folder" in result.stdout
    assert "These backups won't survive that disk failing" in auto().stdout


def test_enable_without_a_terminal_refuses_and_names_yes(project: Path, state: Path) -> None:
    result = auto("enable", answer="y\n")
    assert result.exit_code == 4
    assert "fix: pass --yes" in result.stderr
    assert text(project) == COMMENTED


def test_enable_asks_in_a_terminal(
    project: Path, state: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def is_tty(_: object) -> bool:
        return True

    monkeypatch.setattr(sys.modules["horkos.output.confirm"], "is_tty", is_tty)
    assert auto("enable", answer="n\n").exit_code == 1
    assert text(project) == COMMENTED
    assert auto("enable", answer="y\n").exit_code == 0
    assert "enabled: true" in text(project)


def test_enable_refuses_a_bad_value_with_the_configs_own_words(project: Path, state: Path) -> None:
    result = auto("enable", "--every", "90m", "--yes")
    assert result.exit_code == 3
    assert "90m isn't a duration Horkos takes" in result.stdout
    assert result.stderr.startswith("error: with this change, horkos.yaml has 1 problem")
    assert text(project) == COMMENTED


def test_disable_turns_it_off_and_deletes_nothing(project: Path, state: Path) -> None:
    assert auto("enable", "--yes").exit_code == 0
    assert auto("run").exit_code == 0
    kept = sorted((state / "backups").iterdir())
    result = auto("disable", "--yes")
    assert result.exit_code == 0, result.stderr
    assert "nothing was deleted" in result.stdout
    assert "enabled: false" in text(project)
    assert sorted((state / "backups").iterdir()) == kept
    assert auto("disable", "--yes").stdout.endswith(
        f"They're off already in horkos.yaml. Every automatic backup is kept, in "
        f"{state / 'backups'}: nothing was deleted.\n"
    )


def test_run_makes_one_then_skips_unchanged_both_exit_0(state: Path) -> None:
    made = auto("run")
    assert made.exit_code == 0, made.stderr
    assert made.stdout.startswith(
        "Automatic backups are off: this runs one now, with the configured rules.\nMade "
    )
    assert ": 3 events and no files, " in made.stdout
    skipped = auto("run")
    assert skipped.exit_code == 0
    assert "No backup was made: no event was added since the last." in skipped.stdout
    assert auto("run", "--if-due").stdout.splitlines()[-1].startswith(
        "No backup was made: it isn't due yet.")  # fmt: skip


def test_run_exits_1_on_a_failure_with_the_error_id(
    project: Path, state: Path, tmp_path: Path
) -> None:
    missing = tmp_path / "nowhere" / "at-all"
    write(project, COMMENTED + f"backups:\n  automatic:\n    folder: '{missing}'\n")
    result = auto("run", "--json")
    assert result.exit_code == 1
    found = json.loads(result.stdout)
    assert (found["outcome"], found["reason"]) == ("failed", "folder-missing")
    assert found["code"] == "backup.auto-folder-missing"
    assert found["error_id"]
    assert found["error"].startswith(f"The backup folder {missing} isn't there.")
    assert not missing.exists()
    assert not missing.parent.exists()


def test_run_exits_3_on_a_bad_config(project: Path, state: Path) -> None:
    write(project, COMMENTED + "backups:\n  automatic:\n    every: 90m\n")
    assert auto("run").exit_code == 3


def test_run_exits_4_when_another_backup_holds_the_lock(
    state: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run_command, "WAIT_SECONDS", 0.2)
    held, release = threading.Event(), threading.Event()

    def hold() -> None:
        with backup_lock(state):
            held.set()
            release.wait(30)

    holder = threading.Thread(target=hold)
    holder.start()
    try:
        held.wait(30)
        result = auto("run")
    finally:
        release.set()
        holder.join(30)
    assert result.exit_code == 4
    assert "Another backup of this project has held backup.lock for 0.2 s." in result.stderr
    assert not (state / "backups").exists()


def test_run_dry_run_writes_nothing_and_says_what_it_would_do(state: Path) -> None:
    result = auto("run", "--dry-run")
    assert result.exit_code == 0, result.stderr
    lines = result.stdout.splitlines()
    assert lines[1] == "Dry run: nothing was written. A backup is due now."
    assert lines[-1] == "After the next backup, pruning would delete nothing."
    assert not (state / "backups").exists()
    assert not (state / "automatic-backups.json").exists()


def test_the_status_and_a_run_as_json(state: Path) -> None:
    made = json.loads(auto("run", "--json").stdout)
    assert (made["outcome"], made["ok"], made["enabled"]) == ("made", True, False)
    assert Path(made["path"]).exists()
    shown = json.loads(auto("--json").stdout)
    assert shown["command"] == "horkos backup auto"
    assert shown["kept"] == [made["path"]]
    assert shown["last_attempt"]["outcome"] == "made"
    dry = json.loads(auto("run", "--dry-run", "--json").stdout)
    assert dry["outcome"] == "dry-run"
    assert dry["needed_bytes"] > 100 * 1024**2


def test_enable_with_a_passphrase_on_another_disk_checks_age_and_warns_of_nothing(
    project: Path, state: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    age_or_skip()
    monkeypatch.setenv("HORKOS_SECRET_BACKUP_PASSPHRASE", "correct horse battery staple")
    disk = tmp_path / "usb"
    disk.mkdir()
    real = checks.device

    def device(path: Path | str) -> int:
        return real(path) + (Path(path).name == disk.name)  # Whatever links the path holds.

    monkeypatch.setattr(checks, "device", device)
    result = auto("enable", "--encrypt", "passphrase", "--folder", str(disk), "--yes")
    assert result.exit_code == 0, result.stderr
    assert "Encrypted with the passphrase in the secret backup-passphrase." in result.stdout
    assert "correct horse" not in result.stdout + result.stderr
    assert "Warning" not in result.stdout
    assert "(another disk)" in auto().stdout


def test_run_quiet_prints_only_a_failure(project: Path, state: Path, tmp_path: Path) -> None:
    """The danger: cron mailing every hourly run until the mails go unread, failures included."""
    made = auto("run", "--if-due", "--quiet")
    assert (made.exit_code, made.stdout, made.stderr) == (0, "", "")
    assert len(list((state / "backups").glob("acme-auto-*"))) == 1
    assert auto("run", "--if-due", "--quiet").stdout == ""
    missing = tmp_path / "unplugged"
    write(project, COMMENTED + f"backups:\n  automatic:\n    folder: '{missing}'\n")
    failed = auto("run", "--quiet")
    assert failed.exit_code == 1
    assert failed.stderr.startswith(f"error: The backup folder {missing} isn't there.")
