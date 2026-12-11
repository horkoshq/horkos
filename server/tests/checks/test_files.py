from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from gatehouse.checks.files import (
    CheckError,
    is_ignored,
    list_files,
    repo_root,
    run_git,
    tracked_files,
)

if TYPE_CHECKING:
    from conftest import Repo


def test_repo_root_from_a_subdirectory(repo: Repo) -> None:
    sub = repo.write("a/b/file.txt", "x\n").parent
    assert repo_root(sub) == repo.root.resolve()


def test_repo_root_defaults_to_the_current_directory(repo: Repo) -> None:
    assert repo_root() == repo.root.resolve()


def test_repo_root_outside_a_repository(repo: Repo, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    with pytest.raises(CheckError, match="not inside a git repository"):
        repo_root(outside)


def test_run_git_without_git_on_path(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(repo.root / "no-such-dir"))
    with pytest.raises(CheckError, match="git is not installed"):
        run_git(repo.root, "status")


def test_lists_tracked_and_untracked_but_not_ignored_files(repo: Repo) -> None:
    repo.write(".gitignore", "*.log\nbuild/\n")
    repo.write("tracked.py", "x\n")
    repo.commit()
    repo.write("new.py", "x\n")
    repo.write("staged.py", "x\n")
    repo.git("add", "staged.py")
    repo.write("debug.log", "x\n")
    repo.write("build/out.py", "x\n")
    assert list_files(repo.root) == [".gitignore", "README.md", "new.py", "staged.py", "tracked.py"]


def test_skips_symlinks_and_deleted_files(repo: Repo) -> None:
    repo.write("real.txt", "x\n")
    os.symlink("real.txt", repo.root / "link.txt")
    repo.write("gone.txt", "x\n")
    repo.commit()
    (repo.root / "gone.txt").unlink()
    assert list_files(repo.root) == ["README.md", "real.txt"]


def test_explicit_paths_are_resolved_against_the_root(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo.write("a/one.txt", "x\n")
    repo.write("a/two.txt", "x\n")
    repo.write("ignored.log", "x\n")
    repo.write(".gitignore", "*.log\n")
    monkeypatch.chdir(repo.root / "a")
    paths = ["a/one.txt", "./a/../ignored.log", "missing.txt", "a", str(repo.root / "README.md")]
    assert list_files(repo.root, paths) == ["README.md", "a/one.txt", "ignored.log"]


def test_explicit_symlink_is_skipped(repo: Repo) -> None:
    repo.write("real.txt", "x\n")
    os.symlink("real.txt", repo.root / "link.txt")
    assert list_files(repo.root, ["link.txt"]) == []


def test_explicit_path_outside_the_repository(repo: Repo) -> None:
    with pytest.raises(CheckError, match="outside the repository"):
        list_files(repo.root, ["../elsewhere.txt"])


def test_tracked_files_lists_only_the_index(repo: Repo) -> None:
    repo.write("untracked.txt", "x\n")
    repo.write("dir/tracked.txt", "x\n")
    repo.git("add", "dir/tracked.txt")
    assert tracked_files(repo.root) == ["README.md", "dir/tracked.txt"]


def test_is_ignored_follows_the_ignore_rules(repo: Repo) -> None:
    repo.write(".gitignore", "build/\n")
    assert is_ignored(repo.root, "build/new/out.txt")
    assert not is_ignored(repo.root, "src/new.py")


def test_is_ignored_reports_a_git_error(repo: Repo) -> None:
    with pytest.raises(CheckError, match=r"git check-ignore --quiet -- \.\./out\.txt failed"):
        is_ignored(repo.root, "../out.txt")
