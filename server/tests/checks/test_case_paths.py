"""Paths typed on the command line match the repository's files the way the file system does.

macOS and Windows file systems ignore case by default, so there `Design` is design/, and git's
own spelling is used. On Linux, case matters, so `Design` is another path and matches nothing.
Each test asks the file system it runs on, so CI proves both answers on all three systems.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING

from typer.testing import CliRunner

from horkos.checks.files import git_spelling, list_files, repo_paths
from horkos.cli import app

if TYPE_CHECKING:
    from conftest import Repo

runner = CliRunner()
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'


def ignores_case(folder: Path) -> bool:
    """Whether the file system that holds `folder` finds a file under another case."""
    probe = folder / "case-probe"
    probe.write_bytes(b"")
    try:
        return (folder / "CASE-PROBE").exists()
    finally:
        probe.unlink()


def export(repo: Repo) -> None:
    repo.write("design/a/mark.svg", SVG)
    repo.write("design/SHA256SUMS", f"{hashlib.sha256(SVG).hexdigest()}  design/a/mark.svg\n")
    repo.commit()


def test_git_spelling_follows_the_file_system(repo: Repo) -> None:
    export(repo)
    known = ["README.md", "design/SHA256SUMS", "design/a/mark.svg"]
    insensitive = ignores_case(repo.root)
    assert git_spelling(repo.root, "Design", known) == ("design" if insensitive else "Design")
    file = git_spelling(repo.root, "DESIGN/A/Mark.svg", known)
    assert file == ("design/a/mark.svg" if insensitive else "DESIGN/A/Mark.svg")


def test_exact_missing_and_root_paths_are_kept(repo: Repo) -> None:
    export(repo)
    known = ["design/a/mark.svg"]
    assert git_spelling(repo.root, "design", known) == "design"
    assert git_spelling(repo.root, "nowhere/Else", known) == "nowhere/Else"
    assert git_spelling(repo.root, ".", known) == "."
    # Untracked and ignored: git doesn't know it, so it keeps the typed case.
    repo.write("Other.txt", "x\n")
    assert git_spelling(repo.root, "other.txt", known) == "other.txt"
    assert repo_paths(repo.root, ["design", "missing"]) == ["design", "missing"]


def test_two_paths_that_differ_only_in_case_each_keep_their_own(repo: Repo) -> None:
    if ignores_case(repo.root):
        return  # Such a file system can't hold both.
    repo.write("Notes.md", "a\n")
    repo.write("notes.md", "b\n")
    known = ["Notes.md", "notes.md"]
    assert git_spelling(repo.root, "Notes.md", known) == "Notes.md"
    assert git_spelling(repo.root, "notes.md", known) == "notes.md"


def test_check_hashes_complete_finds_design_under_another_case(repo: Repo) -> None:
    export(repo)
    repo.write("design/unlisted.svg", SVG)
    result = runner.invoke(app, ["check", "hashes", "DESIGN/sha256sums", "--complete", "Design"])
    if ignores_case(repo.root):
        assert result.exit_code == 1, result.stderr
        assert "design/unlisted.svg: not listed in design/SHA256SUMS" in result.stdout
        assert "1 file failed" in result.stderr
    else:
        assert result.exit_code == 2
        assert "no manifest at DESIGN/sha256sums" in result.stderr


def test_check_lines_reports_git_spelling(repo: Repo) -> None:
    repo.write("Docs/Long.md", repo.lines_of(3))
    repo.commit()
    files = list_files(repo.root, ["docs/long.md"])
    assert files == (["Docs/Long.md"] if ignores_case(repo.root) else [])


def test_the_same_file_under_another_name_takes_gits_spelling(repo: Repo) -> None:
    # A link stands in for a case-insensitive file system: `Alias` opens the file git calls
    # `alias`. A tracked file deleted from the working tree is skipped. A file system that
    # ignores case can't hold both names, and the tests above cover it for real.
    if ignores_case(repo.root):
        return
    repo.write("alias", "x\n")
    repo.symlink("Alias", "alias")
    known = ["ALIAS", "alias"]
    assert git_spelling(repo.root, "Alias", known) == "alias"
