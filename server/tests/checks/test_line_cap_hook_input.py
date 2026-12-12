"""The line-cap hook's handling of bad input, its literal replacement and its CLI wiring."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from horkos.checks.line_cap_hook import Decision, apply_edit, decide
from horkos.cli import app

if TYPE_CHECKING:
    from conftest import Repo

# An absolute path on every system: "/r/a.py" alone has no drive, so Windows calls it relative.
ABSOLUTE = str(Path("/r/a.py").resolve())
GATE = "The call passes unchecked; the pre-commit hook and CI remain the gate."


def assert_passes_with_note(decision: Decision, problem: str) -> None:
    assert decision.exit_code == 0
    assert decision.stdout == ""
    assert decision.stderr.startswith("line-cap hook: ")
    assert problem in decision.stderr
    assert decision.stderr.endswith(GATE)
    assert decision.stderr.count("\n") == 0


def payload(tool: object, fields: object) -> str:
    return json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": fields})


# Bad input


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("", "the payload is not valid JSON"),
        ("{not json", "the payload is not valid JSON"),
        ("[1, 2]", "the payload is not a JSON object"),
        ('{"tool_name": "Write"}', "tool_input is not a JSON object"),
        (payload("Write", {"content": "x"}), "tool_input.file_path is missing or not a string"),
        (payload("Write", {"file_path": 7, "content": "x"}), "tool_input.file_path is missing"),
        (payload("Write", {"file_path": ABSOLUTE}), "tool_input.content is missing"),
        (payload("Edit", {"file_path": ABSOLUTE, "new_string": ""}), "tool_input.old_string"),
        (payload("Edit", {"file_path": ABSOLUTE, "old_string": ""}), "tool_input.new_string"),
        (
            payload(
                "Edit",
                {"file_path": ABSOLUTE, "old_string": "", "new_string": "", "replace_all": "y"},
            ),
            "tool_input.replace_all is not a boolean",
        ),
    ],
)
def test_malformed_payload_passes_with_a_note(repo: Repo, text: str, problem: str) -> None:
    assert_passes_with_note(decide(text, repo.root), problem)


def test_relative_file_path_passes_with_a_note(repo: Repo) -> None:
    text = payload("Write", {"file_path": "src/a.py", "content": "x\n" * 600})
    assert_passes_with_note(decide(text, repo.root), "tool_input.file_path is not absolute")


@pytest.mark.parametrize("tool", ["Bash", "MultiEdit", "NotebookEdit", None])
def test_unknown_tool_passes_with_a_note(repo: Repo, tool: str | None) -> None:
    text = payload(tool, {"file_path": str(repo.root / "a.py"), "content": "x\n" * 600})
    assert_passes_with_note(decide(text, repo.root), f"unexpected tool_name {tool!r}")


def test_a_note_never_carries_control_characters_from_the_payload(repo: Repo) -> None:
    text = payload("Write", {"file_path": "a\x1b[2J\n::warning::x.py", "content": "x\n"})
    decision = decide(text, repo.root)
    assert_passes_with_note(decision, "tool_input.file_path is not absolute: a[2J::warning::x.py")
    assert "\x1b" not in decision.stderr


def test_malformed_generated_list_passes_with_a_note(repo: Repo) -> None:
    repo.write(".horkos/generated.txt", "no separator here\n")
    text = payload("Write", {"file_path": str(repo.root / "a.py"), "content": "x\n" * 600})
    assert_passes_with_note(decide(text, repo.root), ".horkos/generated.txt:1: expected")


def test_project_outside_a_repository_passes_with_a_note(repo: Repo, tmp_path: Path) -> None:
    text = payload("Write", {"file_path": str(repo.root / "a.py"), "content": "x\n" * 600})
    assert_passes_with_note(decide(text, tmp_path), "not inside a git repository")


def test_git_error_passes_with_a_note(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(repo.root / "no-git-here"))
    text = payload("Write", {"file_path": str(repo.root / "a.py"), "content": "x\n" * 600})
    assert_passes_with_note(decide(text, repo.root), "git is not installed or not on PATH")


def test_git_timeout_passes_with_a_note(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    def time_out(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired("git", 60)

    monkeypatch.setattr(subprocess, "run", time_out)
    text = payload("Write", {"file_path": str(repo.root / "a.py"), "content": "x\n" * 600})
    assert_passes_with_note(decide(text, repo.root), "git timed out")


def test_unreadable_file_passes_with_a_note(repo: Repo) -> None:
    (repo.root / "folder").mkdir()
    text = payload(
        "Edit", {"file_path": str(repo.root / "folder"), "old_string": "a", "new_string": "b"}
    )
    assert_passes_with_note(decide(text, repo.root), "cannot read the file")


def test_edit_of_a_file_that_is_not_utf8_passes_with_a_note(repo: Repo) -> None:
    target = repo.write("latin1.txt", "caf\xe9\n".encode("latin-1"))
    text = payload("Edit", {"file_path": str(target), "old_string": "caf", "new_string": "x"})
    assert_passes_with_note(decide(text, repo.root), "is not valid UTF-8")


# Literal replacement


@pytest.mark.parametrize("new", ["$1", "\\1", "\\g<0>", "$&", "\\n"])
def test_replacement_is_inserted_literally(new: str) -> None:
    assert apply_edit("a (b) c", "(b)", new, replace_all=False) == f"a {new} c"
    assert apply_edit("(b)(b)", "(b)", new, replace_all=True) == new + new


def test_old_string_is_matched_literally() -> None:
    assert apply_edit("abc", "a.c", "x", replace_all=False) is None
    assert apply_edit("a.c abc", "a.c", "x", replace_all=False) == "x abc"


def test_edit_that_does_not_apply_returns_none() -> None:
    assert apply_edit("abc", "z", "x", replace_all=True) is None
    assert apply_edit("aa", "a", "x", replace_all=False) is None
    assert apply_edit("abc", "", "x", replace_all=False) is None
    assert apply_edit("", "", "x", replace_all=False) == "x"


# CLI wiring

runner = CliRunner()


def test_cli_refuses_an_oversized_write(repo: Repo) -> None:
    text = payload("Write", {"file_path": str(repo.root / "big.py"), "content": "x\n" * 501})
    result = runner.invoke(app, ["hooks", "line-cap"], input=text)
    assert result.exit_code == 0
    assert result.stderr == ""
    specific = json.loads(result.stdout)["hookSpecificOutput"]
    assert specific["permissionDecision"] == "deny"
    assert specific["permissionDecisionReason"].startswith("big.py would be 501 lines")


def test_cli_passes_a_small_write_silently(repo: Repo) -> None:
    text = payload("Write", {"file_path": str(repo.root / "ok.py"), "content": "x\n" * 400})
    result = runner.invoke(app, ["hooks", "line-cap"], input=text)
    assert (result.exit_code, result.stdout, result.stderr) == (0, "", "")


def test_cli_passes_a_malformed_payload_with_a_note(repo: Repo) -> None:
    result = runner.invoke(app, ["hooks", "line-cap"], input=b"\xff{oops")
    assert result.exit_code == 0
    assert result.stdout == ""
    assert result.stderr.startswith("line-cap hook: the payload is not valid JSON")


def help_text(*args: str) -> str:
    result = runner.invoke(app, [*args, "--help"])
    assert result.exit_code == 0
    # Rich wraps the help in a box: keep only the words.
    return " ".join(result.stdout.replace("\u2502", " ").split())


def test_cli_help_says_claude_code_runs_it() -> None:
    assert "Claude Code runs them" in help_text("hooks")
    assert "not meant to be run by hand" in help_text("hooks")
    assert "run by Claude Code as a PreToolUse hook, not by hand" in help_text("hooks", "line-cap")
