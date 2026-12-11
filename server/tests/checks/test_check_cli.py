from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from gatehouse.cli import app

if TYPE_CHECKING:
    from conftest import Repo

runner = CliRunner()


def gatehouse(*args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["check", *args])
    return result.exit_code, result.stdout, result.stderr


def test_check_group_help_states_the_rule() -> None:
    code, out, _ = gatehouse("--help")
    assert code == 0
    assert "500 lines or fewer" in out
    assert "lines" in out
    assert "generated" in out


def test_lines_passes(repo: Repo) -> None:
    repo.write("ok.py", repo.lines_of(500))
    code, out, _ = gatehouse("lines")
    assert code == 0
    assert out == "No file over the 500-line limit (2 files checked, 0 exempt as generated).\n"


def test_lines_reports_violations_sorted(repo: Repo) -> None:
    repo.write("z/big.py", repo.lines_of(700))
    repo.write("a/big.py", repo.lines_of(501))
    code, out, _ = gatehouse("lines")
    assert code == 1
    assert out.splitlines() == [
        "a/big.py: 501 lines (limit 500)",
        "z/big.py: 700 lines (limit 500)",
        "2 files over the 500-line limit (3 files checked, 0 exempt as generated).",
    ]


def test_lines_with_explicit_paths_checks_only_those(repo: Repo) -> None:
    repo.write("big.py", repo.lines_of(501))
    repo.write("small.py", "x\n")
    code, out, _ = gatehouse("lines", "small.py")
    assert code == 0
    assert "1 file checked" in out
    code, out, _ = gatehouse("lines", "big.py")
    assert code == 1
    assert "1 file over the 500-line limit (1 file checked" in out


def test_lines_resolves_paths_against_the_root_from_a_subdirectory(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    # pre-commit passes root-relative paths, and `uv --directory server` runs in server/.
    repo.write("server/big.py", repo.lines_of(501))
    repo.write("web/small.ts", "x\n")
    monkeypatch.chdir(repo.root / "server")
    code, out, _ = gatehouse("lines", "server/big.py", "web/small.ts")
    assert code == 1
    assert out.splitlines() == [
        "server/big.py: 501 lines (limit 500)",
        "1 file over the 500-line limit (2 files checked, 0 exempt as generated).",
    ]


def test_lines_format_github_prints_annotations_then_the_summary(repo: Repo) -> None:
    repo.write("z/big.py", repo.lines_of(700))
    repo.write("a/big.py", repo.lines_of(501))
    code, out, _ = gatehouse("lines", "--format", "github")
    assert code == 1
    assert out.splitlines() == [
        "::error file=a/big.py,line=501,title=File over 500 lines"
        "::a/big.py is 501 lines (limit 500)",
        "::error file=z/big.py,line=501,title=File over 500 lines"
        "::z/big.py is 700 lines (limit 500)",
        "2 files over the 500-line limit (3 files checked, 0 exempt as generated).",
    ]


def test_lines_format_github_passes_with_only_the_summary(repo: Repo) -> None:
    repo.write("ok.py", repo.lines_of(500))
    code, out, _ = gatehouse("lines", "--format", "github")
    assert code == 0
    assert out == "No file over the 500-line limit (2 files checked, 0 exempt as generated).\n"


def test_lines_format_text_is_the_default(repo: Repo) -> None:
    repo.write("big.py", repo.lines_of(501))
    assert gatehouse("lines", "--format", "text") == gatehouse("lines")


def test_lines_format_github_escapes_a_crafted_file_name(repo: Repo) -> None:
    repo.write("x\n::warning::y,z:w%.py", repo.lines_of(501))
    code, out, _ = gatehouse("lines", "--format", "github")
    assert code == 1
    assert out.splitlines() == [
        "::error file=x%0A%3A%3Awarning%3A%3Ay%2Cz%3Aw%25.py,line=501,title=File over 500 lines"
        "::x%0A::warning::y,z:w%25.py is 501 lines (limit 500)",
        "1 file over the 500-line limit (2 files checked, 0 exempt as generated).",
    ]


def test_lines_rejects_an_unknown_format(repo: Repo) -> None:
    code, _, err = gatehouse("lines", "--format", "json")
    assert code == 2
    assert "--format" in err


def test_listed_generated_file_is_exempt_and_unlisted_fails(repo: Repo) -> None:
    repo.write("gen/big.lock", repo.lines_of(600))
    code, out, _ = gatehouse("lines")
    assert code == 1
    assert "gen/big.lock: 600 lines (limit 500)" in out

    repo.write(".gatehouse/generated.txt", "gen/*.lock | make lock\n")
    code, out, _ = gatehouse("lines")
    assert code == 0
    assert "1 exempt as generated" in out


def test_symlink_to_a_long_file_is_not_counted(repo: Repo, tmp_path: Path) -> None:
    outside = tmp_path / "long.txt"
    outside.write_text(repo.lines_of(900))
    os.symlink(outside, repo.root / "link.txt")
    code, _, _ = gatehouse("lines")
    assert code == 0


def test_lines_with_a_malformed_list_exits_2(repo: Repo) -> None:
    repo.write(".gatehouse/generated.txt", "gen/*.lock make lock\n")
    code, _, err = gatehouse("lines")
    assert code == 2
    assert err.startswith("error: .gatehouse/generated.txt:1: expected")


def test_lines_outside_a_repository_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Repo
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.chdir(outside)
    code, _, err = gatehouse("lines")
    assert code == 2
    assert "not inside a git repository" in err


def test_generated_passes_and_warns(repo: Repo) -> None:
    repo.write("a.lock", "a\n")
    repo.write(".gatehouse/generated.txt", "# list\na.lock | printf 'a\\n' > a.lock\n")
    repo.commit()
    code, out, err = gatehouse("generated")
    assert code == 0
    assert err.startswith("warning: this reruns every command")
    assert out.splitlines() == [
        "ok: a.lock | printf 'a\\n' > a.lock",
        "1 of 1 entries ok, 0 failed.",
    ]
    assert repo.status() == ""


def test_generated_reports_failures_and_how_to_restore(repo: Repo) -> None:
    repo.write("a.lock", "a\n")
    repo.write("b.lock", "b\n")
    entries = [
        "a.lock | echo changed >> a.lock",
        "b.lock | true",
        "c.lock | true",
        "d.lock | true",
        "*.lock | touch new.txt",
    ]
    repo.write(".gatehouse/generated.txt", "\n".join(entries) + "\n")
    repo.commit()
    code, out, _ = gatehouse("generated")
    assert code == 1
    assert out.splitlines() == [
        "FAILED: a.lock | echo changed >> a.lock",
        "  line 1 of .gatehouse/generated.txt: the command changed files: they differ from what "
        "is committed",
        "  changed: a.lock",
        "ok: b.lock | true",
        "FAILED: c.lock | true",
        "  line 3 of .gatehouse/generated.txt: stale entry: the glob matches no tracked file",
        "FAILED: d.lock | true",
        "  line 4 of .gatehouse/generated.txt: stale entry: the glob matches no tracked file",
        "FAILED: *.lock | touch new.txt",
        "  line 5 of .gatehouse/generated.txt: uncommitted changes in a.lock; commit or restore "
        "them first",
        "1 of 5 entries ok, 4 failed.",
        "The working tree was changed. Nothing was reverted. To restore it:",
        "  git restore -- a.lock",
    ]


def test_generated_shows_new_files_and_command_output(repo: Repo) -> None:
    repo.write("a.lock", "a\n")
    repo.write(".gatehouse/generated.txt", "a.lock | touch new.txt; echo oops; exit 1\n")
    repo.commit()
    code, out, _ = gatehouse("generated")
    assert code == 1
    assert out.splitlines()[1:] == [
        "  line 1 of .gatehouse/generated.txt: exited with code 1",
        "  new file: new.txt",
        "  command output (last lines):",
        "    oops",
        "0 of 1 entries ok, 1 failed.",
        "The working tree was changed. Nothing was reverted. To restore it:",
        "  then delete the new files: new.txt",
    ]


def test_generated_with_no_list(repo: Repo) -> None:
    code, out, _ = gatehouse("generated")
    assert code == 0
    assert out == "No entries in .gatehouse/generated.txt.\n"


def test_generated_with_a_malformed_list_exits_2(repo: Repo) -> None:
    repo.write(".gatehouse/generated.txt", "a.lock | one\na.lock | two\n")
    code, _, err = gatehouse("generated")
    assert code == 2
    assert "error: .gatehouse/generated.txt:2: the glob a.lock is already listed on line 1" in err


def test_generated_rejects_a_timeout_below_one_second(repo: Repo) -> None:
    code, _, _ = gatehouse("generated", "--timeout", "0")
    assert code == 2
