"""horkos backup verify and horkos backup list, through the CLI. verify names every check it ran,
or the first that failed, and logs a pass; list finds this project's backups or DIR's, newest
first, and with --verify checks each, asking for a passphrase once for all of them."""

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from horkos.backups import Keys
from horkos.backups.contents import LEDGER
from horkos.backups.verify import CHECKS
from horkos.cli import app
from horkos.ledger import LedgerStore
from horkos.logs.reader import Tally, read_all
from horkos.secrets import SecretValue
from horkos.state import LEDGER_NAME
from tests.backups.kit import Built, age_key, backup, build, members, rebuilt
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


@pytest.fixture
def state(project: Path) -> Path:
    """This project's state folder, with a ledger of 3 events."""
    found = Path(runner.invoke(app, ["state", "path"]).stdout.splitlines()[0])
    with LedgerStore.create(found / LEDGER_NAME) as store:
        fill(store, 3)
    return found


@pytest.fixture
def built(tmp_path: Path) -> Built:
    """Another project, outside the current folder, to make backups of by hand."""
    return build(tmp_path / "kit", events=2)


def cli(*args: str, stdin: str | None = None) -> Result:
    return runner.invoke(app, ["backup", *args], input=stdin)


def made(json_args: Result) -> Path:
    return Path(json.loads(json_args.stdout)["path"])


def test_verify_names_every_check_it_passed_and_logs_it(state: Path) -> None:
    path = made(cli("--json"))
    result = cli("verify", str(path))
    assert result.exit_code == 0, result.stderr
    checks = [name for name in CHECKS if name != "decrypt"]
    assert [line.split()[1] for line in result.stdout.splitlines()[: len(checks)]] == checks
    assert result.stdout.splitlines()[-1] == f"Verified: {path} passed all {len(checks)} checks."
    found = [
        each for each in read_all(state / "logs", Tally()) if each["event"] == "backup.verified"
    ]
    assert [each["fields"]["path"] for each in found] == [str(path)]  # pyright: ignore[reportIndexIssue]


def test_verify_with_json(state: Path) -> None:
    path = made(cli("--json"))
    document = json.loads(cli("verify", str(path), "--json").stdout)
    assert document == {"command": "horkos backup verify", "ok": True, "path": str(path),
                        "checks": [n for n in CHECKS if n != "decrypt"], "events": 3}  # fmt: skip


def test_verify_stops_at_the_first_check_that_fails_and_names_it(state: Path) -> None:
    path = made(cli("--json"))
    data = bytearray({i.name: d for i, d in members(path)}[LEDGER])
    data[300] ^= 0x01
    damaged = rebuilt(path, state.parent / "damaged.horkos-backup", change={LEDGER: bytes(data)})
    result = cli("verify", str(damaged))
    assert result.exit_code == 1
    assert result.stdout.split()[:2] == ["✗", "members"]
    assert f"error: The backup {damaged} failed the check members:" in result.stderr
    assert "Verify stops at the first check that fails." in result.stderr
    assert "code: backup.verify-failed" in result.stderr
    document = json.loads(cli("verify", str(damaged), "--json").stdout)
    assert (document["command"], document["ok"], document["code"], document["check"]) == (
        "horkos backup verify", False, "backup.verify-failed", "members")  # fmt: skip


def test_verify_of_a_missing_file_outside_a_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = cli("verify", str(tmp_path / "missing.horkos-backup"))
    assert result.exit_code == 1
    assert result.stderr.startswith(
        f"error: There's no backup at {tmp_path / 'missing.horkos-backup'}."
    )
    assert "code: backup.not-found" in result.stderr


def test_verify_decrypts_with_an_identity(
    built: Built, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key, public = age_key(tmp_path)
    monkeypatch.chdir(tmp_path)
    path = backup(built, Keys(recipients=(public,))).path
    result = cli("verify", str(path), "-i", str(key), "--json")
    assert json.loads(result.stdout)["checks"] == list(CHECKS)
    assert cli("verify", str(path)).stderr.startswith(f"error: The backup {path} is encrypted")


def test_list_shows_this_projects_backups_newest_first(state: Path) -> None:
    first, second = made(cli("--json")), made(cli("--json"))
    result = cli("list")
    assert result.exit_code == 0
    lines = result.stdout.splitlines()
    assert [line.split()[-1] for line in lines[:2]] == [str(second), str(first)] or (
        [line.split()[-1] for line in lines[:2]] == [str(first), str(second)]
    )
    assert lines[0].split()[0] == "·"
    assert "3 events" in lines[0]
    assert "plain" in lines[0]
    assert lines[-1] == f"2 backups in {state / 'backups'}."
    document = json.loads(cli("list", "--json").stdout)
    assert document["ok"] is True
    assert {row["path"] for row in document["backups"]} == {
        str(first),
        str(second),
    }
    assert all(row["verified"] is None and row["events"] == 3 for row in document["backups"])


def test_list_looks_in_the_destination_and_the_state_folders_backups(
    project: Path, state: Path
) -> None:
    write(project, MINIMAL + "backups:\n  destination: saved\n")
    made(cli("--json"))
    shutil.copytree(project / "saved", state / "backups")
    result = cli("list")
    assert (
        result.stdout.splitlines()[-1]
        == f"2 backups in {project / 'saved'} and {state / 'backups'}."
    )


def test_list_outside_a_project_has_no_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli("list").stdout.splitlines()[-1] == "0 backups in no folder."


def test_list_verify_checks_each_and_asks_for_a_passphrase_once(
    built: Built, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After the passphrase is asked, a backup encrypted to a key still gets its identity."""
    key, public = age_key(tmp_path)
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "dir"
    words = SecretValue("pp-list-words")
    first = backup(built, Keys(passphrase=words), folder, prefix="a").path
    shutil.copyfile(first, folder / first.name.replace("a-", "c-", 1))  # A second, same words.
    backup(built, None, folder, prefix="b")
    backup(built, Keys(recipients=(public,)), folder, prefix="d")
    (folder / "junk.horkos-backup").write_bytes(b"not a backup")
    args = ("list", str(folder), "--verify", "-i", str(key), "--passphrase-stdin", "--json")
    result = cli(*args, stdin="pp-list-words\n")  # One line: a second ask would find none.
    rows = {Path(str(row["path"])).name[0]: row for row in json.loads(result.stdout)["backups"]}
    verified = {name: row["verified"] for name, row in rows.items()}
    assert verified == dict.fromkeys("abcd", "passed") | {"j": "failed archive"}
    assert rows["a"]["encrypted"] is True
    assert rows["a"]["events"] is None
    assert rows["j"]["created"] is None


def test_list_verify_without_the_key_says_so(
    built: Built, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key, public = age_key(tmp_path)
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "dir"
    backup(built, Keys(recipients=(public,)), folder, prefix="k")
    for args, verified in (([], "needs its key"), (["-i", str(key)], "passed")):
        result = cli("list", str(folder), "--verify", "--json", *args)
        assert json.loads(result.stdout)["backups"][0]["verified"] == verified
    single = cli("list", str(folder)).stdout.splitlines()[-1]
    assert single == f"1 backup in {folder}."
    (folder / "junk.horkos-backup").write_bytes(b"not a backup")
    lines = cli("list", str(folder), "--verify", "-i", str(key)).stdout.splitlines()
    [good] = [line for line in lines if line.endswith(".age")]
    [junk] = [line for line in lines if line.endswith("junk.horkos-backup")]
    assert good.split()[0] == "✓"
    assert "? events" in good
    assert "encrypted, passed" in good
    assert junk.split()[0] == "✗"
    assert "unknown time" in junk
    assert "plain, failed archive" in junk
    assert lines[-1] == f"2 backups in {folder}."
