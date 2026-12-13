"""horkos sample create and horkos sample manifest."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.output import TRY_AND_TEST, ExitCode
from horkos.output.commands import home_commands
from horkos.sample import SampleError
from horkos.sample import builder as builder_module
from horkos.sample.commands import SITUATIONS_HEADER
from horkos.sample.signing import INSTALL_SSH_KEYGEN
from tests.sample.fixtures import SampleBuild

runner = CliRunner()


def test_create_shows_the_folder_the_branches_and_the_situations(tmp_path: Path) -> None:
    folder = tmp_path / "acme"
    result = runner.invoke(app, ["sample", "create", str(folder), "--ascii"])
    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert lines[0].split() == ["Folder", str(folder.resolve())]
    assert "Branches" in lines
    assert any(line.split()[1:2] == ["feature/clean-shifted"] for line in lines if line)
    assert any("feature/clean -> feature/clean-shifted" in line for line in lines)
    assert any("no earlier review -> feature/first" in line for line in lines)
    assert lines[-1].startswith("Built Acme Platform: 13 branches and 8 situations. Run git -C ")


def test_create_with_json_prints_the_manifest(tmp_path: Path, sample_build: SampleBuild) -> None:
    result = runner.invoke(app, ["sample", "create", str(tmp_path / "acme"), "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == sample_build.manifest.to_json()


def test_create_refuses_a_folder_that_is_not_empty(tmp_path: Path) -> None:
    (tmp_path / "keep.txt").write_text("mine\n")
    result = runner.invoke(app, ["sample", "create", str(tmp_path)])
    assert result.exit_code == ExitCode.USAGE
    assert result.stderr.splitlines() == [
        f"error: {tmp_path} is a folder that is not empty: the sample repo is built only into a "
        "new or empty folder",
        "fix: name a folder that doesn't exist yet, or an empty one",
        "code: sample.failed",
    ]


def test_create_gives_the_install_fix_for_a_missing_ssh_keygen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing(_git: str) -> str:
        raise SampleError("ssh-keygen is not installed, or not on PATH", INSTALL_SSH_KEYGEN)

    monkeypatch.setattr(builder_module, "find_ssh_keygen", missing)
    result = runner.invoke(app, ["sample", "create", str(tmp_path / "acme")])
    assert result.exit_code == ExitCode.FAILED
    assert result.stderr.splitlines()[1:] == [
        *(f"fix: {line}" for line in INSTALL_SSH_KEYGEN),
        "code: sample.failed",
    ]


def test_manifest_prints_the_manifest(sample_build: SampleBuild) -> None:
    result = runner.invoke(app, ["sample", "manifest"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == sample_build.manifest.to_json()


def test_manifest_writes_the_golden_file_s_bytes(tmp_path: Path) -> None:
    output = tmp_path / "data" / "manifest.json"
    result = runner.invoke(app, ["sample", "manifest", "--output", str(output)])
    assert result.exit_code == 0, result.output
    assert result.stdout == f"Wrote {output}.\n"
    golden = Path(__file__).resolve().parents[1] / "data" / "sample_repo_manifest.json"
    assert output.read_bytes() == golden.read_bytes()


def test_manifest_fails_like_create(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing() -> str:
        raise SampleError("git is not installed, or not on PATH")

    monkeypatch.setattr(builder_module, "find_git", missing)
    result = runner.invoke(app, ["sample", "manifest"])
    assert result.exit_code == ExitCode.FAILED
    assert (
        result.stderr == "error: git is not installed, or not on PATH\n" + "code: sample.failed\n"
    )


def test_create_is_on_the_home_screen() -> None:
    [entry] = [entry for entry in home_commands() if entry.usage.startswith("horkos sample")]
    assert entry.usage == "horkos sample create <path>"
    assert entry.group == TRY_AND_TEST
    assert entry.description == "Create a made-up project repo to try Horkos on"


def test_manifest_writes_the_situations_table(tmp_path: Path) -> None:
    table = tmp_path / "situations.md"
    result = runner.invoke(app, ["sample", "manifest", "--situations", str(table)])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["format"] == 1
    lines = table.read_bytes().decode().splitlines()
    assert lines[0] == SITUATIONS_HEADER
    assert lines[2] == "| Situation | What it shows | Before | After |"
    assert lines[4].startswith("| `clean` | The branch is reviewed")
    assert lines[-1].endswith("| none | `feature/first` |")


def test_manifest_names_both_files_it_wrote(tmp_path: Path) -> None:
    output, table = tmp_path / "manifest.json", tmp_path / "situations.md"
    arguments = ["sample", "manifest", "--output", str(output), "--situations", str(table)]
    result = runner.invoke(app, arguments)
    assert result.stdout == f"Wrote {output} and {table}.\n"
