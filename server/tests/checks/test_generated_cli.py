"""`horkos check generated` from the command line. The commands are gen_tool.py, not shell
commands, so these tests run the same on Linux, macOS and Windows."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from typer.testing import CliRunner

from horkos.cli import app

if TYPE_CHECKING:
    from conftest import Repo

runner = CliRunner()

X = "✗"
OK = "✓"


def horkos(*args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["check", *args])
    return result.exit_code, result.stdout, result.stderr


def test_generated_passes_and_warns(repo: Repo, gen_tool: str) -> None:
    repo.write("a.lock", "a\n")
    command = f"{gen_tool} write a.lock a"
    repo.write(".horkos/generated.txt", f"# list\na.lock | {command}\n")
    repo.commit()
    code, out, err = horkos("generated")
    assert code == 0
    assert err == (
        "! This reruns every command in .horkos/generated.txt and may change the working tree.\n"
    )
    assert out.splitlines() == [f"{OK} a.lock   {command}", "", "1 of 1 entries ok, 0 failed."]
    assert repo.status() == ""


def test_generated_reports_failures_and_how_to_restore(repo: Repo, gen_tool: str) -> None:
    repo.write("a.lock", "a\n")
    repo.write("b.lock", "b\n")
    entries = [
        f"a.lock | {gen_tool} append a.lock changed",
        f"b.lock | {gen_tool} exists b.lock",
        f"c.lock | {gen_tool} exists c.lock",
        f"d.lock | {gen_tool} exists d.lock",
        f"*.lock | {gen_tool} write new.txt x",
    ]
    repo.write(".horkos/generated.txt", "\n".join(entries) + "\n")
    repo.commit()
    code, out, err = horkos("generated")
    assert code == 1
    assert out.splitlines() == [
        f"{X} a.lock   {gen_tool} append a.lock changed",
        "    line 1 of .horkos/generated.txt: the command changed files: they differ from what "
        "is committed",
        "    changed: a.lock",
        f"{OK} b.lock   {gen_tool} exists b.lock",
        f"{X} c.lock   {gen_tool} exists c.lock",
        "    line 3 of .horkos/generated.txt: stale entry: the glob matches no tracked file",
        f"{X} d.lock   {gen_tool} exists d.lock",
        "    line 4 of .horkos/generated.txt: stale entry: the glob matches no tracked file",
        f"{X} *.lock   {gen_tool} write new.txt x",
        "    line 5 of .horkos/generated.txt: uncommitted changes in a.lock; commit or restore "
        "them first",
    ]
    assert err.splitlines()[1:] == [
        "error: 1 of 5 entries ok, 4 failed.",
        "fix: nothing was reverted. Restore the changed files: git restore -- a.lock",
        "fix: commit what each command writes, or correct its entry in .horkos/generated.txt, "
        "then run the check again.",
    ]


def test_generated_shows_the_output_of_a_failed_command(repo: Repo, gen_tool: str) -> None:
    repo.write("a.lock", "a\n")
    repo.write(".horkos/generated.txt", f"a.lock | {gen_tool} fail 1 oops\n")
    repo.commit()
    code, out, err = horkos("generated")
    assert code == 1
    assert out.splitlines()[1:] == [
        "    line 1 of .horkos/generated.txt: exited with code 1",
        "    command output (last lines):",
        "      oops",
    ]
    assert err.splitlines()[-1].startswith("fix: commit what each command writes")


def test_generated_names_new_files(repo: Repo, gen_tool: str) -> None:
    repo.write("a.lock", "a\n")
    repo.write(".horkos/generated.txt", f"a.lock | {gen_tool} write new.txt x\n")
    repo.commit()
    code, out, err = horkos("generated")
    assert code == 1
    assert "    new file: new.txt" in out.splitlines()
    assert "fix: nothing was reverted. Delete the new files: new.txt" in err.splitlines()


def test_generated_with_no_list(repo: Repo) -> None:
    code, out, _ = horkos("generated")
    assert code == 0
    assert out == "No entries in .horkos/generated.txt.\n"


def test_generated_json_has_every_entry(repo: Repo, gen_tool: str) -> None:
    repo.write("a.lock", "a\n")
    command = f"{gen_tool} exists a.lock"
    repo.write(".horkos/generated.txt", f"a.lock | {command}\n")
    repo.commit()
    code, out, err = horkos("generated", "--json")
    assert code == 0
    assert err.startswith("! This reruns every command")
    assert json.loads(out)["items"] == [
        {"tone": "go", "glob": "a.lock", "command": command, "line": 1}
    ]


def test_generated_with_a_malformed_list_exits_3(repo: Repo) -> None:
    repo.write(".horkos/generated.txt", "a.lock | one\na.lock | two\n")
    code, _, err = horkos("generated")
    assert code == 3
    assert "error: .horkos/generated.txt:2: the glob a.lock is already listed on line 1" in err


def test_generated_with_shell_operators_exits_3_and_runs_nothing(repo: Repo) -> None:
    repo.write("a.lock", "a\n")
    repo.write(".horkos/generated.txt", "a.lock | gen a\nb.lock | cd b && gen b\n")
    repo.commit()
    code, out, err = horkos("generated")
    assert code == 3
    assert out == ""
    assert (
        "error: .horkos/generated.txt:2: shell operators are not allowed: & (commands run "
        "without a shell); to run from a directory, start the command with 'in <directory>:'"
    ) in err


def test_generated_rejects_a_timeout_below_one_second(repo: Repo) -> None:
    code, _, _ = horkos("generated", "--timeout", "0")
    assert code == 2
