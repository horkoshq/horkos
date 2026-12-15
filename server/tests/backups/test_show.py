"""show.py and horkos backup show: what a backup holds in plain words, and its config snapshot,
written with --config DIR into a new or empty folder only, so it can be compared with diff. An
encrypted backup is decrypted only into a temporary owner-only folder, removed when it ends."""

import json
import tempfile
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.backups import Keys
from horkos.backups.errors import BackupError
from horkos.backups.manifest import HeldFiles, ProjectFacts
from horkos.backups.show import describe, show_backup
from horkos.cli import app
from tests.backups.kit import CONFIG, Built, age_key, backup, build

runner = CliRunner()


@pytest.fixture
def built(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Built:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("COLUMNS", "300")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temp"))
    (tmp_path / "temp").mkdir()
    return build(tmp_path, events=3)


@pytest.fixture
def made(built: Built) -> Path:
    return backup(built).path


def leftovers(built: Built) -> list[Path]:
    return list((built.root / "temp").iterdir())


def test_show_reads_the_manifest_and_writes_nothing(built: Built, made: Path) -> None:
    manifest = show_backup(made, None)
    assert manifest.project.id == "acme-0a1b2c"
    assert manifest.ledger.events == 3
    assert not leftovers(built)


def test_the_config_snapshot_goes_into_a_new_folder_only(built: Built, made: Path) -> None:
    into = built.root / "snapshot" / "new"
    show_backup(made, None, into)
    assert (into / "horkos.yaml").read_text(encoding="utf-8") == CONFIG
    assert (into / "roles" / "a.md").read_text(encoding="utf-8") == "# Reviewer\n"
    assert sorted(p.name for p in into.rglob("*")) == ["a.md", "horkos.yaml", "roles"]
    assert not leftovers(built)


def test_an_empty_folder_is_fine_and_a_full_one_is_refused(built: Built, made: Path) -> None:
    empty = built.root / "empty"
    empty.mkdir()
    show_backup(made, None, empty)
    with pytest.raises(BackupError) as caught:
        show_backup(made, None, empty)
    assert (caught.value.what, caught.value.code) == (f"{empty} isn't empty.", "backup.failed")
    assert (empty / "horkos.yaml").read_text(encoding="utf-8") == CONFIG


def test_a_missing_backup_is_named(built: Built) -> None:
    with pytest.raises(BackupError) as caught:
        show_backup(built.root / "missing.horkos-backup", None)
    assert caught.value.code == "backup.not-found"
    assert not leftovers(built)


def test_an_encrypted_backup_is_decrypted_only_into_a_temporary_folder(built: Built) -> None:
    key, public = age_key(built.root)
    locked = backup(built, Keys(recipients=(public,))).path
    assert show_backup(locked, Keys(identities=(key,))).ledger.events == 3
    assert not leftovers(built)
    with pytest.raises(BackupError) as caught:
        show_backup(locked, None)
    assert caught.value.code == "backup.encrypted-needs-key"
    assert not leftovers(built)


def test_describe_a_backup_in_plain_words(made: Path) -> None:
    manifest = show_backup(made, None)
    facts = describe(manifest)
    assert [label for label, _ in facts] == [
        "Made",
        "Project",
        "Events",
        "Schema",
        "Includes",
        "Files",
        "Config",
    ]
    words = dict(facts)
    assert words["Made"] == (
        f"{manifest.created:%Y-%m-%d %H:%M} UTC, by Horkos {manifest.horkos_version}"
    )
    assert words["Project"] == "Acme (acme-0a1b2c)"
    assert words["Events"].startswith("3, seq 1 to 3, the last at ")
    assert words["Includes"] == "the ledger, project.json, the config snapshot (2 files), no logs"
    assert words["Config"] == "horkos.yaml, roles/a.md"


def test_describe_a_bare_backup(made: Path) -> None:
    manifest = show_backup(made, None)
    bare = replace(
        manifest,
        project=ProjectFacts(None, None, None),
        ledger=replace(manifest.ledger, events=0, first_seq=0, last_seq=0, last_time=None),
        includes_logs=True,
        files=tuple(e for e in manifest.files if e.path == "state/ledger.db"),
    )
    assert dict(describe(bare)) == {
        "Made": dict(describe(manifest))["Made"],
        "Project": "unknown (no id)",
        "Events": "0, seq 0 to 0",
        "Schema": f"version {manifest.ledger.schema_version}",
        "Includes": "the ledger, no config snapshot, the logs",
        "Files": "none",
    }


def test_the_files_line_says_what_a_backup_holds_and_left_out(made: Path) -> None:
    """The danger: show hiding that a backup left a file out, or that an old one holds none."""
    manifest = show_backup(made, None)
    two = replace(manifest, held_files=HeldFiles(12, 50_540_544, ("3f" * 32,), ("4e" * 32,)))
    assert dict(describe(two))["Files"] == "12, 48.2 MiB, 1 missing, left out, 1 damaged, left out"
    old = replace(manifest, format=1, held_files=None)
    assert dict(describe(old))["Files"] == "none: made before backups held files"


def test_the_show_command_in_words_and_with_config(built: Built, made: Path) -> None:
    result = runner.invoke(app, ["backup", "show", str(made)])
    assert result.exit_code == 0, result.stderr
    assert [line.split()[0] for line in result.stdout.splitlines()] == [
        "Made", "Project", "Events", "Schema", "Includes", "Files", "Config"]  # fmt: skip
    into = built.root / "into"
    result = runner.invoke(app, ["backup", "show", str(made), "--config", str(into)])
    assert result.exit_code == 0, result.stderr
    assert f"Wrote the config snapshot to {into}." in result.stdout
    assert f"diff -r {into} <project>" in result.stdout
    assert (into / "horkos.yaml").is_file()
    refused = runner.invoke(app, ["backup", "show", str(made), "--config", str(into)])
    assert refused.exit_code == 1
    assert refused.stderr.startswith(f"error: {into} isn't empty.\n")
    assert "code: backup.failed" in refused.stderr
    document = json.loads(
        runner.invoke(app, ["backup", "show", str(made), "--config", str(into), "--json"]).stdout
    )
    assert (document["command"], document["ok"], document["code"]) == (
        "horkos backup show", False, "backup.failed")  # fmt: skip


def test_the_show_command_with_json(made: Path) -> None:
    document = json.loads(runner.invoke(app, ["backup", "show", str(made), "--json"]).stdout)
    assert (document["command"], document["ok"], document["path"]) == (
        "horkos backup show", True, str(made))  # fmt: skip
    assert document["manifest"]["project"]["id"] == "acme-0a1b2c"
    assert document["manifest"]["ledger"]["events"] == 3
