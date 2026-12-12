"""`horkos check terms` in throwaway git repositories, with invented terms only.

Every test also checks that neither the list's path nor any of its entries is printed.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from horkos.checks import terms_sources
from horkos.cli import app

if TYPE_CHECKING:
    from conftest import Repo

runner = CliRunner()
X = "✗"
ENTRIES = ("acme-internal", r"re:\bZZ-\d+\b")
# What the regex entry matches: no output may hold one in full.
LEAK = re.compile(r"\bZZ-\d+\b", re.IGNORECASE)
NOTICE = "No private term list is set; skipping. See CONTRIBUTING.md.\n"


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No real list reaches a test: not by the variable, nor by any git config."""
    monkeypatch.delenv("HORKOS_PRIVATE_TERMS", raising=False)
    empty = tmp_path / "empty-gitconfig"
    empty.write_bytes(b"")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))


@pytest.fixture
def term_list(tmp_path: Path) -> Path:
    path = tmp_path / "secret-dir" / "my-terms.txt"
    path.parent.mkdir()
    path.write_text("# invented\n" + "\n".join(ENTRIES) + "\n")
    return path


def horkos(*args: str, stdin: str | None = None) -> tuple[int, str, str]:
    result = runner.invoke(app, ["check", "terms", *args], input=stdin)
    for text in (result.stdout, result.stderr):
        # The list's path and its entries never appear, in any mode.
        assert "secret-dir" not in text
        assert "my-terms" not in text
        for entry in ENTRIES:
            assert entry.removeprefix("re:") not in text
        assert "acme-internal" not in text.lower()
        assert not LEAK.search(text)
    return result.exit_code, result.stdout, result.stderr


def scan(term_list: Path, *args: str, stdin: str | None = None) -> tuple[int, str, str]:
    return horkos("--list", str(term_list), *args, stdin=stdin)


# No list.


def test_no_list_skips_with_one_notice(repo: Repo) -> None:
    repo.write("leak.txt", "acme-internal\n")
    assert horkos() == (0, NOTICE, "")
    assert horkos("--all-history") == (0, NOTICE, "")
    assert horkos("--stdin", stdin="acme-internal") == (0, NOTICE, "")


def test_no_list_with_json_says_it_skipped(repo: Repo) -> None:
    code, out, _ = horkos("--json")
    assert code == 0
    document = json.loads(out)
    assert document["ok"] is True
    assert document["skipped"] is True
    assert document["items"] == []


# The default mode: the working tree and the branch name.


def test_a_clean_tree_passes(repo: Repo, term_list: Path) -> None:
    repo.write("notes.txt", "acme internal, ZZ-x\n")
    code, out, err = scan(term_list)
    assert code == 0
    assert out == "No private term found (2 files, 2 file names, 1 branch name scanned).\n"
    assert err == ""


def test_matches_in_tracked_and_untracked_files_are_masked(repo: Repo, term_list: Path) -> None:
    repo.write("docs/a.md", "intro\nsee ACME-Internal here\n")
    repo.commit()
    repo.write("new.txt", "ticket zz-1042\n")
    code, out, err = scan(term_list)
    assert code == 1
    assert out.splitlines() == [
        f"{X} docs/a.md:2:5   A****",
        f"{X} new.txt:1:8     z****",
    ]
    assert err.splitlines()[0] == (
        "error: 2 private term matches in 2 places (3 files, 3 file names, 1 branch name scanned)."
    )
    assert err.splitlines()[1].startswith("fix: remove each term from the files above")


def test_ignored_and_binary_files_are_skipped(repo: Repo, term_list: Path) -> None:
    repo.write(".gitignore", "ignored.txt\n")
    repo.write("ignored.txt", "acme-internal\n")
    repo.write("image.bin", b"\0\x01acme-internal")
    code, out, _ = scan(term_list)
    assert code == 0
    assert "2 files, 3 file names" in out


def test_a_file_name_and_the_branch_name_are_scanned_and_masked(
    repo: Repo, term_list: Path
) -> None:
    repo.write("zz-12.txt", "note acme-internal\n")
    repo.git("switch", "--quiet", "-c", "feat/acme-internal-thing")
    code, out, _ = scan(term_list)
    assert code == 1
    # The file's name holds a term too, so it is masked where it shows the match's place.
    assert out.splitlines() == [
        f"{X} z****.txt:1:1     z****",
        f"{X} z****.txt:1:6     a****",
        f"{X} branch name:1:6   a****",
    ]
    document = json.loads(scan(term_list, "--json")[1])
    assert {item["path"] for item in document["items"] if "path" in item} == {"z****.txt"}
    assert [item["branch"] for item in document["items"] if "branch" in item] == [
        "feat/a****-thing"
    ]


def test_a_detached_head_has_no_branch_name(repo: Repo, term_list: Path) -> None:
    repo.git("switch", "--quiet", "--detach")
    code, out, _ = scan(term_list)
    assert code == 0
    assert "branch name" not in out


def test_json_masks_matches(repo: Repo, term_list: Path) -> None:
    repo.write("a.txt", "x acme-internal\n")
    code, out, _ = scan(term_list, "--json")
    assert code == 1
    document = json.loads(out)
    assert document["ok"] is False
    assert document["items"] == [
        {
            "tone": "danger",
            "kind": "file",
            "source": "a.txt",
            "line": 1,
            "column": 3,
            "match": "a****",
            "entry_line": 2,
            "path": "a.txt",
        }
    ]
    assert document["fix"][0].startswith("remove each term")


def test_names_are_scanned_in_every_mode(repo: Repo, term_list: Path) -> None:
    # A local and a remote branch with the same name are scanned once.
    code, out, err = scan(
        term_list, "--name", "refs/heads/zz-9", "--name", "fine", "--name", "refs/heads/zz-9"
    )
    assert code == 1
    assert out == f"{X} name:1:12   z****\n"
    assert "2 names" in err


def test_outside_a_repository_the_tree_modes_fail(tmp_path: Path, term_list: Path) -> None:
    os.chdir(tmp_path)
    code, _, err = scan(term_list)
    assert code == 1
    assert err.startswith("error: not inside a git repository")


def test_a_file_that_vanishes_is_an_error(
    repo: Repo, term_list: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def listed(root: Path) -> list[str]:
        return ["gone.txt"]

    monkeypatch.setattr(terms_sources, "list_files", listed)
    code, _, err = scan(term_list)
    assert code == 1
    assert err.startswith("error: could not read a file to scan")


# --range: what a push publishes.


def test_a_range_scans_messages_authors_and_new_blobs(repo: Repo, term_list: Path) -> None:
    base = repo.git("rev-parse", "HEAD").strip()
    repo.write("a.txt", "fine\n")
    repo.git("add", "--all")
    repo.git("commit", "--quiet", "--no-verify", "--message", "fix ZZ-77")
    repo.git("config", "user.email", "dev@acme-internal.example")
    repo.write("b.txt", "added acme-internal\n")
    repo.commit()
    repo.write("b.txt", "removed again\n")
    repo.commit()
    code, out, err = scan(term_list, "--range", f"{base}..HEAD")
    assert code == 1
    lines = out.splitlines()
    # The term added and removed inside the range is still in a blob the push publishes.
    assert any(re.fullmatch(rf"{X} b\.txt@[0-9a-f]{{9}}:1:7 +a\*{{4}}", line) for line in lines)
    assert any(re.fullmatch(rf"{X} commit \w{{9}} message:1:5 +Z\*{{4}}", line) for line in lines)
    assert sum(bool(re.search(r"author:1:16 +a\*{4}$", line)) for line in lines) == 2
    assert "3 commit messages" in err
    assert 'see "Private term scan" in CONTRIBUTING.md' in err


def test_a_range_leaves_out_what_the_remote_already_has(repo: Repo, term_list: Path) -> None:
    repo.write("old.txt", "acme-internal\n")
    repo.git("add", "--all")
    repo.git("commit", "--quiet", "--no-verify", "--message", "old ZZ-1")
    base = repo.git("rev-parse", "HEAD").strip()
    repo.write("new.txt", "fine\n")
    repo.commit()
    code, out, _ = scan(term_list, "--range", f"{base}..HEAD")
    assert code == 0
    assert out == (
        "No private term found (1 file name, 1 blob, 1 commit message, "
        "1 author or committer scanned).\n"
    )


def test_one_commit_alone_means_its_whole_history(repo: Repo, term_list: Path) -> None:
    repo.git("commit", "--quiet", "--no-verify", "--allow-empty", "--message", "zz-5 start")
    repo.git("commit", "--quiet", "--no-verify", "--allow-empty", "--message", "later")
    code, out, _ = scan(term_list, "--range", "HEAD")
    assert code == 1
    assert out.count(X) == 1


def test_a_committer_who_differs_from_the_author_is_scanned(repo: Repo, term_list: Path) -> None:
    repo.git(
        "-c",
        "user.name=ZZ-4 Bot",
        "commit",
        "--quiet",
        "--no-verify",
        "--allow-empty",
        "--author",
        "Someone <someone@example.com>",
        "--message",
        "x",
    )
    code, out, _ = scan(term_list, "--range", "HEAD~1..HEAD")
    assert code == 1
    assert "committer:1:1" in out


@pytest.mark.parametrize("spec", ["HEAD...HEAD", "..HEAD", "HEAD..", "-x", "a..b..c"])
def test_a_malformed_range_is_a_usage_error(repo: Repo, term_list: Path, spec: str) -> None:
    code, _, err = scan(term_list, f"--range={spec}")
    assert code == 2
    assert err.startswith("error: --range is not <from>..<to>")


def test_a_range_that_names_no_commit_is_a_usage_error(repo: Repo, term_list: Path) -> None:
    code, _, err = scan(term_list, "--range", "nope..HEAD")
    assert code == 2
    assert err.startswith("error: --range names something that isn't a commit: nope")


# --all-history: the sweep before a release.


def test_all_history_finds_a_term_only_in_an_old_commit(repo: Repo, term_list: Path) -> None:
    repo.write("old.txt", "an acme-internal leftover\n")
    repo.commit()
    repo.write("old.txt", "clean now\n")
    repo.commit()
    assert scan(term_list)[0] == 0
    code, out, err = scan(term_list, "--all-history")
    assert code == 1
    assert re.fullmatch(rf"{X} old\.txt@[0-9a-f]{{9}}:1:4   a\*{{4}}\n", out)
    assert "git log --all --find-object=<blob>" in err


def test_all_history_skips_binary_blobs(repo: Repo, term_list: Path) -> None:
    repo.write("image.bin", b"\0acme-internal")
    repo.commit()
    code, out, _ = scan(term_list, "--all-history")
    assert code == 0
    assert "1 blob," in out


def test_all_history_scans_ref_names(repo: Repo, term_list: Path) -> None:
    repo.git("tag", "zz-100")
    code, out, err = scan(term_list, "--all-history")
    assert code == 1
    assert out == f"{X} ref name:1:11   z****\n"
    assert "2 ref names" in err


def test_all_history_in_an_empty_repository_passes(
    tmp_path: Path, term_list: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "empty"
    root.mkdir()
    subprocess.run(["git", "init", "--quiet", str(root)], check=True, timeout=60)  # noqa: S603, S607
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.chdir(root)
    code, out, _ = scan(term_list, "--all-history")
    assert code == 0
    assert out == "No private term found (nothing to scan).\n"


# --stdin: PR titles and bodies, release notes.


def test_stdin_finds_terms_in_text(repo: Repo, term_list: Path) -> None:
    code, out, err = scan(term_list, "--stdin", stdin="feat: thing\n\nCloses ZZ-12.\n")
    assert code == 1
    assert out == f"{X} stdin:3:8   Z****\n"
    assert "fix: remove each term from the text before you post it" in err


def test_stdin_passes_clean_text_outside_a_repository(
    tmp_path: Path, term_list: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    code, out, _ = scan(term_list, "--stdin", stdin="nothing here é\n")
    assert code == 0
    assert out == "No private term found (1 text on standard input scanned).\n"


# Usage and config errors.


def test_only_one_mode_at_a_time(repo: Repo, term_list: Path) -> None:
    code, _, err = scan(term_list, "--stdin", "--all-history")
    assert code == 2
    assert err.startswith("error: give only one of --range, --all-history and --stdin")


def test_a_list_set_but_missing_exits_2(
    repo: Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HORKOS_PRIVATE_TERMS", str(tmp_path / "secret-dir" / "my-terms.txt"))
    code, out, err = horkos()
    assert (code, out) == (2, "")
    assert err.splitlines()[0] == (
        "error: the private term list set by the HORKOS_PRIVATE_TERMS environment variable "
        "doesn't exist or can't be read"
    )
    assert err.splitlines()[1].startswith("fix: point --list, the HORKOS_PRIVATE_TERMS")


def test_a_malformed_list_exits_3(repo: Repo, term_list: Path) -> None:
    term_list.write_text("acme-internal\nre:[ZZ-\n")
    code, out, err = scan(term_list)
    assert (code, out) == (3, "")
    assert err.startswith("error: line 2 of the private term list is not a valid regular")


def test_the_list_is_found_through_git_config(repo: Repo, term_list: Path) -> None:
    repo.git("config", "horkos.privateTerms", str(term_list))
    repo.write("a.txt", "zz-3\n")
    code, out, _ = horkos()
    assert code == 1
    assert f"{X} a.txt:1:1" in out


def test_the_variable_name_comes_from_terms_toml(
    repo: Repo, term_list: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo.write(
        ".horkos/terms.toml", '[list]\nenvironment-variable = "MY_LIST"\ngit-config-key = "a.b"\n'
    )
    monkeypatch.setenv("HORKOS_PRIVATE_TERMS", str(term_list))
    assert horkos() == (0, NOTICE, "")
    monkeypatch.setenv("MY_LIST", str(term_list))
    repo.write("a.txt", "zz-3\n")
    assert horkos()[0] == 1


def test_a_malformed_terms_toml_exits_3(repo: Repo) -> None:
    repo.write(".horkos/terms.toml", "[list\n")
    code, _, err = horkos()
    assert code == 3
    assert err.startswith("error: .horkos/terms.toml is not valid TOML")


def test_the_home_screen_lists_the_command() -> None:
    result = runner.invoke(app, ["--json"])
    commands = [
        entry["command"]
        for group in json.loads(result.stdout)["groups"]
        for entry in group["commands"]
    ]
    assert "horkos check terms" in commands
