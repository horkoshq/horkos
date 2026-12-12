from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from horkos.cli import app

if TYPE_CHECKING:
    from conftest import Repo

runner = CliRunner()

X = "\u2717"
OK = "\u2713"
LINES_FIX = (
    "fix: split each file along a responsibility boundary. Only files listed in "
    ".horkos/generated.txt with the command that writes them are exempt."
)


def horkos(*args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["check", *args])
    return result.exit_code, result.stdout, result.stderr


def test_check_group_help_states_the_rule() -> None:
    code, out, _ = horkos("--help")
    assert code == 0
    assert "500 lines or fewer" in out
    assert "lines" in out
    assert "generated" in out


def test_lines_passes(repo: Repo) -> None:
    repo.write("ok.py", repo.lines_of(500))
    code, out, _ = horkos("lines")
    assert code == 0
    assert out == "No file over the 500-line limit (2 files checked, 0 exempt as generated).\n"


def test_lines_reports_violations_sorted(repo: Repo) -> None:
    repo.write("z/big.py", repo.lines_of(700))
    repo.write("a/big.py", repo.lines_of(501))
    code, out, err = horkos("lines")
    assert code == 1
    assert out.splitlines() == [
        f"{X} a/big.py   501 lines (limit 500)",
        f"{X} z/big.py   700 lines (limit 500)",
    ]
    assert err.splitlines() == [
        "error: 2 files over the 500-line limit (3 files checked, 0 exempt as generated).",
        LINES_FIX,
    ]


def test_lines_with_explicit_paths_checks_only_those(repo: Repo) -> None:
    repo.write("big.py", repo.lines_of(501))
    repo.write("small.py", "x\n")
    code, out, _ = horkos("lines", "small.py")
    assert code == 0
    assert "1 file checked" in out
    code, _, err = horkos("lines", "big.py")
    assert code == 1
    assert "1 file over the 500-line limit (1 file checked" in err


def test_lines_resolves_paths_against_the_root_from_a_subdirectory(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    # pre-commit passes root-relative paths, and `uv --directory server` runs in server/.
    repo.write("server/big.py", repo.lines_of(501))
    repo.write("web/small.ts", "x\n")
    monkeypatch.chdir(repo.root / "server")
    code, out, err = horkos("lines", "server/big.py", "web/small.ts")
    assert code == 1
    assert out.splitlines() == [f"{X} server/big.py   501 lines (limit 500)"]
    assert "1 file over the 500-line limit (2 files checked, 0 exempt as generated)." in err


def test_lines_format_github_prints_annotations_then_the_summary(repo: Repo) -> None:
    repo.write("z/big.py", repo.lines_of(700))
    repo.write("a/big.py", repo.lines_of(501))
    code, out, _ = horkos("lines", "--format", "github")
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
    code, out, _ = horkos("lines", "--format", "github")
    assert code == 0
    assert out == "No file over the 500-line limit (2 files checked, 0 exempt as generated).\n"


def test_lines_format_text_is_the_default(repo: Repo) -> None:
    repo.write("big.py", repo.lines_of(501))
    assert horkos("lines", "--format", "text") == horkos("lines")


def test_lines_format_github_escapes_a_crafted_file_name(repo: Repo) -> None:
    repo.write("x\n::warning::y,z:w%.py", repo.lines_of(501))
    code, out, _ = horkos("lines", "--format", "github")
    assert code == 1
    assert out.splitlines() == [
        "::error file=x%0A%3A%3Awarning%3A%3Ay%2Cz%3Aw%25.py,line=501,title=File over 500 lines"
        "::x%0A::warning::y,z:w%25.py is 501 lines (limit 500)",
        "1 file over the 500-line limit (2 files checked, 0 exempt as generated).",
    ]


def test_lines_rejects_an_unknown_format(repo: Repo) -> None:
    code, _, err = horkos("lines", "--format", "json")
    assert code == 2
    assert "--format" in err


def test_listed_generated_file_is_exempt_and_unlisted_fails(repo: Repo) -> None:
    repo.write("gen/big.lock", repo.lines_of(600))
    code, out, _ = horkos("lines")
    assert code == 1
    assert out == f"{X} gen/big.lock   600 lines (limit 500)\n"

    repo.write(".horkos/generated.txt", "gen/*.lock | make lock\n")
    code, out, _ = horkos("lines")
    assert code == 0
    assert "1 exempt as generated" in out


def test_symlink_to_a_long_file_is_not_counted(repo: Repo, tmp_path: Path) -> None:
    outside = tmp_path / "long.txt"
    outside.write_text(repo.lines_of(900))
    os.symlink(outside, repo.root / "link.txt")
    code, _, _ = horkos("lines")
    assert code == 0


def test_lines_with_a_malformed_list_exits_3(repo: Repo) -> None:
    repo.write(".horkos/generated.txt", "gen/*.lock make lock\n")
    code, _, err = horkos("lines")
    assert code == 3
    assert err.splitlines() == [
        "error: .horkos/generated.txt:1: expected '<glob> | <command>'",
        "fix: correct that line of .horkos/generated.txt: each entry is '<glob> | <command>', "
        "one glob per line.",
    ]


def test_lines_outside_a_repository_exits_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Repo
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.chdir(outside)
    code, _, err = horkos("lines")
    assert code == 1
    assert err.splitlines() == [
        f"error: not inside a git repository: {outside}",
        "fix: run the check from inside a git checkout of the project.",
    ]


def test_lines_with_a_path_outside_the_repository_exits_2(repo: Repo) -> None:
    code, _, err = horkos("lines", "../elsewhere.py")
    assert code == 2
    assert err.startswith("error: path is outside the repository: ../elsewhere.py\nfix: ")


def test_lines_strips_control_characters_from_file_names(repo: Repo) -> None:
    repo.write("x\x1b[31m\nforged.py", repo.lines_of(501))
    code, out, _ = horkos("lines")
    assert code == 1
    assert out == f"{X} x[31mforged.py   501 lines (limit 500)\n"


def test_lines_json_lists_each_file(repo: Repo) -> None:
    repo.write("big.py", repo.lines_of(501))
    code, out, err = horkos("lines", "--json")
    assert code == 1
    assert err == ""
    assert json.loads(out) == {
        "command": "check lines",
        "ok": False,
        "items": [{"tone": "danger", "path": "big.py", "lines": 501, "limit": 500}],
        "summary": "1 file over the 500-line limit (2 files checked, 0 exempt as generated).",
        "fix": [LINES_FIX.removeprefix("fix: ")],
    }


def test_lines_options_work_on_the_root_and_the_command(repo: Repo) -> None:
    repo.write("big.py", repo.lines_of(501))
    by_root = runner.invoke(app, ["--json", "check", "lines"])
    by_command = runner.invoke(app, ["check", "lines", "--json"])
    assert by_root.exit_code == by_command.exit_code == 1
    assert by_root.stdout == by_command.stdout
    assert json.loads(by_root.stdout)["ok"] is False
    ascii_run = runner.invoke(app, ["check", "lines", "--ascii", "--color", "never"])
    assert ascii_run.stdout == "[x] big.py   501 lines (limit 500)\n"


def test_lines_quiet_prints_nothing_when_it_passes(repo: Repo) -> None:
    code, out, err = horkos("lines", "--quiet")
    assert (code, out, err) == (0, "", "")


def test_lines_color_always_colours_the_symbol_and_the_path(repo: Repo) -> None:
    repo.write("big.py", repo.lines_of(501))
    _, out, _ = horkos("lines", "--color", "always")
    assert out == "\x1b[31m\u2717\x1b[0m \x1b[31mbig.py\x1b[0m   501 lines (limit 500)\n"


def test_generated_passes_and_warns(repo: Repo) -> None:
    repo.write("a.lock", "a\n")
    repo.write(".horkos/generated.txt", "# list\na.lock | printf 'a\\n' > a.lock\n")
    repo.commit()
    code, out, err = horkos("generated")
    assert code == 0
    assert err == (
        "! This reruns every command in .horkos/generated.txt and may change the working tree.\n"
    )
    assert out.splitlines() == [
        f"{OK} a.lock   printf 'a\\n' > a.lock",
        "",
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
    repo.write(".horkos/generated.txt", "\n".join(entries) + "\n")
    repo.commit()
    code, out, err = horkos("generated")
    assert code == 1
    assert out.splitlines() == [
        f"{X} a.lock   echo changed >> a.lock",
        "    line 1 of .horkos/generated.txt: the command changed files: they differ from what "
        "is committed",
        "    changed: a.lock",
        f"{OK} b.lock   true",
        f"{X} c.lock   true",
        "    line 3 of .horkos/generated.txt: stale entry: the glob matches no tracked file",
        f"{X} d.lock   true",
        "    line 4 of .horkos/generated.txt: stale entry: the glob matches no tracked file",
        f"{X} *.lock   touch new.txt",
        "    line 5 of .horkos/generated.txt: uncommitted changes in a.lock; commit or restore "
        "them first",
    ]
    assert err.splitlines()[1:] == [
        "error: 1 of 5 entries ok, 4 failed.",
        "fix: nothing was reverted. Restore the changed files: git restore -- a.lock",
        "fix: commit what each command writes, or correct its entry in .horkos/generated.txt, "
        "then run the check again.",
    ]


def test_generated_shows_new_files_and_command_output(repo: Repo) -> None:
    repo.write("a.lock", "a\n")
    repo.write(".horkos/generated.txt", "a.lock | touch new.txt; echo oops; exit 1\n")
    repo.commit()
    code, out, err = horkos("generated")
    assert code == 1
    assert out.splitlines()[1:] == [
        "    line 1 of .horkos/generated.txt: exited with code 1",
        "    new file: new.txt",
        "    command output (last lines):",
        "      oops",
    ]
    assert "fix: nothing was reverted. Delete the new files: new.txt" in err.splitlines()


def test_generated_with_no_list(repo: Repo) -> None:
    code, out, _ = horkos("generated")
    assert code == 0
    assert out == "No entries in .horkos/generated.txt.\n"


def test_generated_json_has_every_entry(repo: Repo) -> None:
    repo.write("a.lock", "a\n")
    repo.write(".horkos/generated.txt", "a.lock | true\n")
    repo.commit()
    code, out, err = horkos("generated", "--json")
    assert code == 0
    assert err.startswith("! This reruns every command")
    assert json.loads(out)["items"] == [
        {"tone": "go", "glob": "a.lock", "command": "true", "line": 1}
    ]


def test_generated_with_a_malformed_list_exits_3(repo: Repo) -> None:
    repo.write(".horkos/generated.txt", "a.lock | one\na.lock | two\n")
    code, _, err = horkos("generated")
    assert code == 3
    assert "error: .horkos/generated.txt:2: the glob a.lock is already listed on line 1" in err


def test_generated_rejects_a_timeout_below_one_second(repo: Repo) -> None:
    code, _, _ = horkos("generated", "--timeout", "0")
    assert code == 2
