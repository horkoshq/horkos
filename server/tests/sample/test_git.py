"""The isolated git runner: the version check, the environment, and failures."""

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from horkos.sample import SampleError
from horkos.sample import git as git_module
from horkos.sample.git import (
    FIXED_CONFIG,
    INSTALL_GIT,
    Git,
    Isolation,
    check_version,
    environment,
    find_git,
    parse_version,
    skip_launcher,
)


@pytest.fixture
def isolation(tmp_path: Path) -> Isolation:
    made = Isolation(tmp_path / "private")
    made.make()
    return made


@pytest.fixture
def fresh_git_check() -> Iterator[None]:
    """find_git checks once per process: forget it before and after the test."""
    find_git.cache_clear()
    yield
    find_git.cache_clear()


def nowhere(*_args: object, **_kwargs: object) -> None:
    """shutil.which on a machine without the program."""


@pytest.mark.parametrize(
    ("text", "version"),
    [
        ("git version 2.56.1\n", (2, 56, 1)),
        ("git version 2.47.1.windows.1", (2, 47, 1)),
        ("git version 2.39.5 (Apple Git-154)", (2, 39, 5)),
        ("git version 2.34", (2, 34, 0)),
    ],
)
def test_parse_version_reads_every_platform_s_format(
    text: str, version: tuple[int, int, int]
) -> None:
    assert parse_version(text) == version


def test_parse_version_refuses_what_is_not_a_version() -> None:
    with pytest.raises(SampleError, match="can't read the git version") as caught:
        parse_version("bash: git: command not found")
    assert caught.value.fix == INSTALL_GIT


def test_check_version_accepts_the_minimum() -> None:
    check_version("git version 2.34.0")


def test_check_version_refuses_a_git_without_ssh_signing() -> None:
    with pytest.raises(SampleError, match=r"git 2\.33\.9 is too old.*2\.34 or later") as caught:
        check_version("git version 2.33.9")
    assert caught.value.fix == INSTALL_GIT


@pytest.mark.usefixtures("fresh_git_check")
def test_find_git_explains_a_missing_git(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(git_module.shutil, "which", nowhere)
    with pytest.raises(SampleError, match="git is not installed") as caught:
        find_git()
    assert any(line.startswith("Windows: winget") for line in caught.value.fix)


@pytest.mark.usefixtures("fresh_git_check")
def test_find_git_refuses_an_old_git(monkeypatch: pytest.MonkeyPatch) -> None:
    def old_git(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, stdout="git version 2.20.1\n")

    monkeypatch.setattr(git_module.subprocess, "run", old_git)
    with pytest.raises(SampleError, match="too old"):
        find_git()


def test_environment_inherits_nothing_but_path(
    monkeypatch: pytest.MonkeyPatch, isolation: Isolation
) -> None:
    monkeypatch.setenv("GIT_DIR", "/elsewhere/.git")
    monkeypatch.setenv("GIT_INDEX_FILE", "/elsewhere/index")
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Someone Real")
    monkeypatch.delenv("SYSTEMROOT", raising=False)
    env = environment(isolation, {"user.signingKey": "key"})
    assert not {"GIT_DIR", "GIT_INDEX_FILE", "GIT_AUTHOR_NAME", "SYSTEMROOT"} & env.keys()
    assert env["HOME"] == str(isolation.home)
    settings = {
        env[f"GIT_CONFIG_KEY_{index}"]: env[f"GIT_CONFIG_VALUE_{index}"]
        for index in range(int(env["GIT_CONFIG_COUNT"]))
    }
    assert settings == {
        **FIXED_CONFIG,
        "core.hooksPath": str(isolation.empty),
        "user.signingKey": "key",
    }


def test_environment_keeps_systemroot_for_windows(
    monkeypatch: pytest.MonkeyPatch, isolation: Isolation
) -> None:
    monkeypatch.setenv("SYSTEMROOT", r"C:\Windows")
    assert environment(isolation, {})["SYSTEMROOT"] == r"C:\Windows"


def test_the_caller_s_config_never_reaches_git(
    monkeypatch: pytest.MonkeyPatch, isolation: Isolation, tmp_path: Path
) -> None:
    # `git -c` hands its settings to the commands it starts through GIT_CONFIG_PARAMETERS.
    monkeypatch.setenv("GIT_CONFIG_PARAMETERS", "'core.autocrlf'='true'")
    git = Git(tmp_path, isolation)
    assert git.output("config", "--get", "core.autocrlf") == "false"
    assert git.output("config", "--get", "init.defaultBranch") == "main"


def test_run_explains_a_failed_command(isolation: Isolation, tmp_path: Path) -> None:
    git = Git(tmp_path, isolation)
    with pytest.raises(SampleError, match="git rev-parse --verify nothing failed") as caught:
        git.run("rev-parse", "--verify", "nothing")
    assert "not a git repository" in caught.value.what


def test_run_returns_the_failure_when_told_not_to_check(
    isolation: Isolation, tmp_path: Path
) -> None:
    result = Git(tmp_path, isolation).run("rev-parse", "--verify", "nothing", check=False)
    assert result.returncode != 0


def test_skip_launcher_runs_git_for_windows_real_git(tmp_path: Path) -> None:
    # Git for Windows' layout: cmd\git.exe starts mingw64\bin\git.exe.
    real = tmp_path / "Git" / "mingw64" / "bin" / "git.exe"
    real.parent.mkdir(parents=True)
    real.write_bytes(b"")
    launcher = tmp_path / "Git" / "cmd" / "git.exe"
    assert Path(skip_launcher(str(launcher))) == real.resolve()


def test_skip_launcher_keeps_any_other_git(tmp_path: Path) -> None:
    assert skip_launcher(str(tmp_path / "bin" / "git")) == str(tmp_path / "bin" / "git")
