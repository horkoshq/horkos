"""The read-only git runner: its allowlist, environment, timeout, refusals and messages."""

import subprocess
import sys
from pathlib import Path

import pytest

from horkos.git_tool import GitToolError
from horkos.repos import DubiousOwnership, GitReadError
from horkos.repos import git as git_module
from horkos.repos.allowlist import FIXED_OPTIONS, REPOSITORY_VARIABLES
from horkos.repos.git import BadCommit, check_sha, run_git
from tests.repos.kit import Scene, git


def test_every_command_gets_no_pager_and_fsmonitor_off(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    """--no-pager and -c core.fsmonitor=false lead every command, and stdin is closed."""
    seen: list[list[str]] = []
    real = subprocess.run

    def spy(command: list[str], **options: object) -> subprocess.CompletedProcess[str]:
        seen.append(command)
        assert options["stdin"] == subprocess.DEVNULL
        return real(command, **options)  # type: ignore[call-overload, no-any-return]

    monkeypatch.setattr(git_module.subprocess, "run", spy)
    run_git(scene.clone, "rev-parse", "--show-toplevel", shown="~/x")
    assert seen[-1][1:4] == list(FIXED_OPTIONS)  # After any git --version from find_git.
    assert FIXED_OPTIONS == ("--no-pager", "-c", "core.fsmonitor=false")


def test_an_fsmonitor_hook_in_the_repo_config_never_runs(scene: Scene, tmp_path: Path) -> None:
    """A repository whose config names a program as its fsmonitor can't make inspect run it."""
    from horkos.repos import RepoRegistry, inspect
    from tests.repos.kit import entry, registry

    marker = tmp_path / "ran"
    if sys.platform == "win32":
        hook = tmp_path / "hook.bat"
        hook.write_text(f'@echo off\r\necho ran > "{marker}"\r\n', encoding="utf-8")
    else:
        hook = tmp_path / "hook.sh"
        hook.write_text(f"#!/bin/sh\necho ran > '{marker}'\n", encoding="utf-8")
        hook.chmod(0o755)
    git(scene.clone, "config", "core.fsmonitor", str(hook))
    git(scene.clone, "config", "core.fsmonitorHookVersion", "2")
    found: RepoRegistry = registry(tmp_path, [entry("shop", scene.clone)])
    facts = inspect(found.default, found)
    assert facts.status in {"ok", "warning"}
    assert not marker.exists()
    if sys.platform != "win32":  # The control: git status, which Horkos never runs, runs it.
        git(scene.clone, "status")
        assert marker.exists()


def test_secrets_and_repository_variables_never_reach_git(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HORKOS_SECRET_* and GIT_DIR and its kind are left out of what git is given."""
    monkeypatch.setenv("HORKOS_SECRET_GITHUB_TOKEN", "ghp_" + "x" * 36)
    monkeypatch.setenv("GIT_DIR", str(scene.remote))
    monkeypatch.setenv("GIT_WORK_TREE", str(scene.fork))
    seen: list[dict[str, str]] = []
    real = subprocess.run

    def spy(command: list[str], **options: object) -> subprocess.CompletedProcess[str]:
        seen.append(dict(options["env"]))  # type: ignore[call-overload]
        return real(command, **options)  # type: ignore[call-overload, no-any-return]

    monkeypatch.setattr(git_module.subprocess, "run", spy)
    top = run_git(scene.clone, "rev-parse", "--show-toplevel", shown="~/x").line
    assert Path(top).samefile(scene.clone)  # GIT_DIR didn't redirect it.
    assert not any(name.startswith("HORKOS_SECRET_") for name in seen[-1])
    assert not set(REPOSITORY_VARIABLES) & seen[-1].keys()


def test_a_timeout_names_the_repo_and_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A git that hangs is stopped after 10 seconds, with a clear error."""

    def hang(command: list[str], **options: object) -> None:
        assert options["timeout"] == 10
        raise subprocess.TimeoutExpired(command, 10)

    monkeypatch.setattr(git_module.subprocess, "run", hang)
    with pytest.raises(GitReadError) as caught:
        run_git(tmp_path, "rev-parse", "--show-toplevel", shown="~/src/acme")
    assert caught.value.what == (
        "git rev-parse --show-toplevel took more than 10 seconds in ~/src/acme, so Horkos "
        "stopped it."
    )


def test_a_folder_git_cant_enter_is_a_read_error(tmp_path: Path) -> None:
    """A folder that vanished between the check and the call is an error, not a crash."""
    with pytest.raises(GitReadError, match="Can't run git in ~/gone"):
        run_git(tmp_path / "gone", "rev-parse", shown="~/gone")


def test_a_missing_git_is_a_read_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No git on PATH says so, with how to install it."""

    def missing() -> str:
        raise GitToolError("git is not installed, or not on PATH")

    monkeypatch.setattr(git_module, "find_git", missing)
    with pytest.raises(GitReadError, match="Can't read ~/x: git is not installed") as caught:
        run_git(tmp_path, "rev-parse", shown="~/x")
    assert caught.value.fix.startswith("Linux:")


DUBIOUS_STDERR = (
    "fatal: detected dubious ownership in repository at '/srv/acme'\n"
    "To add an exception for this directory, call:\n\n"
    "\tgit config --global --add safe.directory /srv/acme\n"
)
"""What git 2.56 prints, with exit code 128, for a repository another user owns."""


def test_dubious_ownership_from_captured_stderr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """git's refusal of another user's repository becomes the safe.directory fix, never run."""

    def refused(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 128, "", DUBIOUS_STDERR)

    monkeypatch.setattr(git_module.subprocess, "run", refused)
    with pytest.raises(DubiousOwnership) as caught:
        run_git(tmp_path, "rev-parse", "--show-toplevel", shown="/srv/acme")
    assert caught.value.what == (
        "Git refuses to read /srv/acme because it belongs to another user."
    )
    assert caught.value.fix == (
        "if you trust it, run git config --global --add safe.directory /srv/acme"
    )
    assert caught.value.code == "repos.dubious-ownership"


def test_dubious_ownership_from_real_git(scene: Scene, monkeypatch: pytest.MonkeyPatch) -> None:
    """Real git's message is recognised: git's own tests fake another owner this way."""
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    with pytest.raises(DubiousOwnership):
        run_git(scene.clone, "rev-parse", "--show-toplevel", shown="~/acme")


@pytest.mark.parametrize("value", ["4f2a9c1", "4F2A9C1D", "a" * 40])
def test_a_sha_of_7_to_40_hex_digits_is_taken(value: str) -> None:
    """A SHA from a prompt is used, in lowercase."""
    assert check_sha(value) == value.lower()


@pytest.mark.parametrize(
    "value", ["-4f2a9c1", "--output=x", "HEAD", "main", "4f2a9c", "a" * 41, "4f2a9cg", ""]
)
def test_anything_else_is_refused_before_git_sees_it(value: str) -> None:
    """A SHA that starts with - or isn't 7 to 40 hex digits never reaches git."""
    with pytest.raises(BadCommit, match="isn't a commit Horkos looks up") as caught:
        check_sha(value)
    assert caught.value.code == "repos.bad-commit"
