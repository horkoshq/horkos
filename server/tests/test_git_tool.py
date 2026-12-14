"""find_git, shared by the sample repo and horkos.repos: the version check, a missing git, and
Git for Windows' launcher."""

import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from horkos import git_tool as git_module
from horkos.git_tool import (
    INSTALL_GIT,
    GitToolError,
    check_version,
    find_git,
    parse_version,
    skip_launcher,
)


def nowhere(*_args: object, **_kwargs: object) -> None:
    """shutil.which on a machine without the program."""


@pytest.fixture
def fresh_git_check() -> Iterator[None]:
    """find_git checks once per process: forget it before and after the test."""
    find_git.cache_clear()
    yield
    find_git.cache_clear()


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
    with pytest.raises(GitToolError, match="can't read the git version") as caught:
        parse_version("bash: git: command not found")
    assert caught.value.fix == INSTALL_GIT


def test_check_version_accepts_the_minimum() -> None:
    check_version("git version 2.34.0")


def test_check_version_refuses_an_older_git() -> None:
    with pytest.raises(
        GitToolError, match=r"git 2\.33\.9 is too old: Horkos needs git 2\.34 or later"
    ) as caught:
        check_version("git version 2.33.9")
    assert caught.value.fix == INSTALL_GIT


@pytest.mark.usefixtures("fresh_git_check")
def test_find_git_explains_a_missing_git(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(git_module.shutil, "which", nowhere)
    with pytest.raises(GitToolError, match="git is not installed") as caught:
        find_git()
    assert any(line.startswith("Windows: winget") for line in caught.value.fix)


@pytest.mark.usefixtures("fresh_git_check")
def test_find_git_refuses_an_old_git(monkeypatch: pytest.MonkeyPatch) -> None:
    def old_git(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, stdout="git version 2.20.1\n")

    monkeypatch.setattr(git_module.subprocess, "run", old_git)
    with pytest.raises(GitToolError, match="too old"):
        find_git()


def test_skip_launcher_runs_git_for_windows_real_git(tmp_path: Path) -> None:
    # Git for Windows' layout: cmd\git.exe starts mingw64\bin\git.exe.
    real = tmp_path / "Git" / "mingw64" / "bin" / "git.exe"
    real.parent.mkdir(parents=True)
    real.write_bytes(b"")
    launcher = tmp_path / "Git" / "cmd" / "git.exe"
    assert Path(skip_launcher(str(launcher))) == real.resolve()


def test_skip_launcher_keeps_any_other_git(tmp_path: Path) -> None:
    assert skip_launcher(str(tmp_path / "bin" / "git")) == str(tmp_path / "bin" / "git")
