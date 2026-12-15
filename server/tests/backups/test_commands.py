"""horkos backup, through the CLI: where the backup goes (backups/, backups.destination, --output
as a folder, a file or -), what it holds (--no-config, --with-logs), how it's encrypted (--to,
--encrypt, backups.encrypt_to), what it prints in words and as --json, its failures, and the help
texts and home screen of horkos backup and horkos restore."""

import gzip
import io
import json
import re
import tarfile
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from horkos.backups.age import kind
from horkos.cli import app
from horkos.ledger import LedgerStore
from horkos.state import LEDGER_NAME
from tests.backups.kit import age_key, age_or_skip, members
from tests.config.loader.files import MINIMAL, write
from tests.ledger.helpers import fill

runner = CliRunner()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "acme"
    folder.mkdir()
    write(folder, MINIMAL)
    monkeypatch.chdir(folder)
    monkeypatch.setenv("COLUMNS", "300")
    return folder


def ledger(events: int) -> Path:
    """This project's state folder, made, with a ledger of `events` events."""
    state = Path(runner.invoke(app, ["state", "path"]).stdout.splitlines()[0])
    with LedgerStore.create(state / LEDGER_NAME) as store:
        if events:
            fill(store, events)
    return state


@pytest.fixture
def state(project: Path) -> Path:
    return ledger(4)


def backup(*args: str, stdin: str | None = None) -> Result:
    return runner.invoke(app, ["backup", *args], input=stdin)


def names(path: Path) -> list[str]:
    return [info.name for info, _ in members(path)]


def test_a_backup_goes_to_backups_in_the_state_folder(state: Path) -> None:
    result = backup()
    assert result.exit_code == 0, result.stderr
    [made] = (state / "backups").glob("acme-*.horkos-backup")
    lines = result.stdout.splitlines()
    assert lines[0].split() == ["Backup", str(made)]
    assert lines[2].split() == ["Events", "4,", "to", "seq", "4"]
    assert re.fullmatch(r"Last event +\d{4}-\d\d-\d\d \d\d:\d\d:\d\d UTC", lines[3])
    assert lines[4].split() == ["Files", "no", "files"]
    assert lines[5].split() == ["Encrypted", "no"]
    assert lines[1].split()[0] == "Size"
    assert lines[1].endswith("KiB")
    assert lines[-1] == f"Verified. Run horkos backup verify {made} to check it again."
    assert names(made)[:2] == ["manifest.json", "state/ledger.db"]
    assert "config/horkos.yaml" in names(made)
    assert "config/roles/reviewer.md" in names(made)


def test_json_gives_one_document(state: Path) -> None:
    document = json.loads(backup("--json").stdout)
    [made] = (state / "backups").glob("acme-*.horkos-backup")
    assert document == {
        "command": "horkos backup", "ok": True, "path": str(made), "size": made.stat().st_size,
        "events": 4, "last_seq": 4, "last_event_time": document["last_event_time"],
        "files": 0, "file_bytes": 0, "missing": 0, "damaged": 0,
        "encrypted": False, "verified": True,
    }  # fmt: skip
    assert str(document["last_event_time"]).endswith("Z")


def test_an_empty_ledger_has_no_last_event(project: Path) -> None:
    ledger(0)
    assert "Last event none yet" in " ".join(backup().stdout.split())
    assert json.loads(backup("--json").stdout)["last_event_time"] is None


def test_output_names_a_folder_or_a_file(state: Path, tmp_path: Path) -> None:
    (tmp_path / "disk").mkdir()
    assert backup("--output", str(tmp_path / "disk")).exit_code == 0
    assert len(list((tmp_path / "disk").glob("acme-*.horkos-backup"))) == 1
    assert backup("-o", str(tmp_path / "disk" / "mine.horkos-backup")).exit_code == 0
    assert (tmp_path / "disk" / "mine.horkos-backup").is_file()
    assert not (state / "backups").exists()


def test_output_dash_writes_the_verified_archive_to_stdout(state: Path) -> None:
    result = backup("--output", "-")
    assert result.exit_code == 0, result.stderr
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(result.stdout_bytes))) as tar:
        found = tar.getnames()
    assert found[0] == "manifest.json"
    assert found[-1] == "manifest.sha256"
    assert not list(state.rglob("*.horkos-backup*"))  # Nothing on disk, not even a partial.
    assert not (state / "backups").exists()  # Not even the folder it would have gone in.


def test_no_config_leaves_the_snapshot_out_and_with_logs_adds_them(state: Path) -> None:
    plain = Path(json.loads(backup("--no-config", "--json").stdout)["path"])
    logged = Path(json.loads(backup("--with-logs", "--json").stdout)["path"])
    assert not [name for name in names(plain) if name.startswith(("config/", "logs/"))]
    assert [name for name in names(logged) if name.startswith("logs/")]
    assert "config/horkos.yaml" in names(logged)


def test_destination_and_encrypt_to_come_from_horkos_yaml(project: Path) -> None:
    _, public = age_key(project.parent)
    section = f"backups:\n  destination: saved\n  encrypt_to:\n    - {public}\n"
    write(project, MINIMAL + section)
    ledger(2)
    result = backup()
    assert result.exit_code == 0, result.stderr
    [made] = (project / "saved").glob("acme-*.horkos-backup.age")
    assert kind(made) == "keys"
    assert "Encrypted yes, with age" in " ".join(result.stdout.split())


def test_to_encrypts_to_a_public_key(state: Path, tmp_path: Path) -> None:
    _, public = age_key(tmp_path)
    result = backup("--to", public, "--json")
    assert result.exit_code == 0, result.stderr
    document = json.loads(result.stdout)
    assert document["encrypted"] is True
    assert document["path"].endswith(".horkos-backup.age")
    assert kind(Path(document["path"])) == "keys"


def test_encrypt_reads_the_passphrase_from_stdin(state: Path) -> None:
    age_or_skip()
    result = backup("--encrypt", "--passphrase-stdin", stdin="pp-backup-words\n")
    assert result.exit_code == 0, result.stderr
    [made] = (state / "backups").glob("*.age")
    assert kind(made) == "passphrase"
    assert "pp-backup-words" not in result.stdout + result.stderr


def test_encrypt_with_to_is_refused_and_writes_nothing(state: Path) -> None:
    result = backup("--encrypt", "--to", "age1abc")
    assert result.exit_code == 1
    assert result.stderr.startswith("error: --encrypt and --to can't be used together.\n")
    assert "code: backup.failed" in result.stderr
    assert not (state / "backups").exists()
    document = json.loads(backup("--encrypt", "--to", "age1abc", "--json").stdout)
    assert (document["command"], document["ok"], document["code"]) == (
        "horkos backup", False, "backup.failed")  # fmt: skip


def test_no_ledger_fails_and_says_nothing_was_changed(project: Path) -> None:
    result = backup()
    assert result.exit_code == 1
    assert result.stderr.startswith("error: The backup failed: There's no ledger at ")
    assert "Nothing was changed." in result.stderr


def test_a_ledger_outside_any_project_is_named_after_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "loose"
    folder.mkdir()
    monkeypatch.chdir(folder)
    with LedgerStore.create(folder / LEDGER_NAME) as store:
        fill(store, 1)
    result = backup("--ledger", str(folder / LEDGER_NAME), "--json")
    assert result.exit_code == 0, result.stderr
    assert Path(json.loads(result.stdout)["path"]).name.startswith("loose-")


@pytest.mark.parametrize(
    ("args", "words"),
    [
        (["backup"], "Make a verified backup of this project's state"),
        (["backup", "verify"], "Run every check on a backup, and name the first that fails."),
        (["backup", "show"], "Say what a backup holds: when it was made, its project,"),
        (["backup", "list"], "List the backups, newest first, without decrypting any."),
        (["restore"], "Restore a verified backup into this project's state folder,"),
    ],
)
def test_the_help_texts_render(project: Path, args: list[str], words: str) -> None:
    result = runner.invoke(app, [*args, "--help"])
    assert result.exit_code == 0
    assert words in " ".join(result.stdout.split())


def test_the_home_screen_lists_backup_and_restore(project: Path) -> None:
    text = runner.invoke(app, []).stdout
    assert "horkos backup" in text
    assert "Make a verified backup" in text
    assert "horkos restore" in text
    assert "Restore a backup" in text
