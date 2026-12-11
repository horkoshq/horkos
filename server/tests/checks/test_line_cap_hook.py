"""The line-cap hook's decisions on Write and Edit calls in a real git repository."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from gatehouse.checks.line_cap_hook import Decision, decide

if TYPE_CHECKING:
    from conftest import Repo

SPLIT = "Split it along a responsibility boundary"


def write(path: Path, content: str) -> str:
    return json.dumps(
        {
            "hook_event_name": "PreToolUse",
            "tool_name": "Write",
            "tool_input": {"file_path": str(path), "content": content},
        }
    )


def edit(path: Path, old: str, new: str, *, replace_all: bool | None = None) -> str:
    fields: dict[str, object] = {"file_path": str(path), "old_string": old, "new_string": new}
    if replace_all is not None:
        fields["replace_all"] = replace_all
    return json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Edit", "tool_input": fields})


def output(decision: Decision) -> dict[str, str]:
    assert decision.exit_code == 0
    assert decision.stderr == ""
    parsed = json.loads(decision.stdout)
    specific: dict[str, str] = parsed["hookSpecificOutput"]
    assert specific["hookEventName"] == "PreToolUse"
    return specific


def assert_denied(decision: Decision, path: str, lines: int) -> None:
    specific = output(decision)
    assert specific["permissionDecision"] == "deny"
    reason = specific["permissionDecisionReason"]
    assert reason.startswith(f"{path} would be {lines} lines, over the 500-line limit. {SPLIT}")
    assert "never a part1/part2 cut" in reason
    assert "`.gatehouse/generated.txt` with the command that writes them" in reason


def assert_noted(decision: Decision, path: str, lines: int) -> None:
    specific = output(decision)
    assert "permissionDecision" not in specific
    context = specific["additionalContext"]
    assert context.startswith(f"{path} is {lines} lines, still over the 500-line limit.")
    assert "should be split" in context


def assert_silent(decision: Decision) -> None:
    assert decision == Decision()


# Write


def test_write_of_a_new_file_at_the_limit_passes(repo: Repo) -> None:
    assert_silent(decide(write(repo.root / "new.py", repo.lines_of(500)), repo.root))


def test_write_of_a_new_file_over_the_limit_is_refused(repo: Repo) -> None:
    decision = decide(write(repo.root / "new.py", repo.lines_of(501)), repo.root)
    assert_denied(decision, "new.py", 501)


def test_write_in_a_directory_that_does_not_exist_yet_is_checked(repo: Repo) -> None:
    decision = decide(write(repo.root / "a" / "b" / "new.py", repo.lines_of(501)), repo.root)
    assert_denied(decision, "a/b/new.py", 501)


def test_write_without_a_final_newline_counts_the_last_line(repo: Repo) -> None:
    decision = decide(write(repo.root / "new.py", repo.lines_of(500) + "tail"), repo.root)
    assert_denied(decision, "new.py", 501)


def test_write_that_shrinks_an_oversized_file_passes_with_a_note(repo: Repo) -> None:
    target = repo.write("big.py", repo.lines_of(700))
    assert_noted(decide(write(target, repo.lines_of(600)), repo.root), "big.py", 600)


def test_write_that_grows_an_oversized_file_is_refused(repo: Repo) -> None:
    target = repo.write("big.py", repo.lines_of(600))
    assert_denied(decide(write(target, repo.lines_of(601)), repo.root), "big.py", 601)


def test_hook_runs_from_a_subdirectory_of_the_project(repo: Repo) -> None:
    # Claude Code runs the hook through `uv --directory server`, so the hook runs in server/.
    (repo.root / "server").mkdir()
    decision = decide(write(repo.root / "new.py", repo.lines_of(501)), repo.root / "server")
    assert_denied(decision, "new.py", 501)


# Edit


def test_edit_that_grows_a_file_past_the_limit_is_refused(repo: Repo) -> None:
    target = repo.write("file.py", repo.lines_of(500))
    decision = decide(edit(target, "line 7\n", "line 7\nextra\n"), repo.root)
    assert_denied(decision, "file.py", 501)


def test_edit_within_the_limit_passes(repo: Repo) -> None:
    target = repo.write("file.py", repo.lines_of(499))
    assert_silent(decide(edit(target, "line 7\n", "line 7\nextra\n"), repo.root))


def test_edit_that_shrinks_an_oversized_file_passes_with_a_note(repo: Repo) -> None:
    target = repo.write("big.py", repo.lines_of(600))
    assert_noted(decide(edit(target, "line 7\n", ""), repo.root), "big.py", 599)


def test_edit_that_keeps_an_oversized_file_the_same_length_passes_with_a_note(
    repo: Repo,
) -> None:
    target = repo.write("big.py", repo.lines_of(600))
    assert_noted(decide(edit(target, "line 7\n", "seven\n"), repo.root), "big.py", 600)


def test_edit_that_shrinks_an_oversized_file_under_the_limit_passes_silently(repo: Repo) -> None:
    target = repo.write("big.py", repo.lines_of(501))
    assert_silent(decide(edit(target, "line 7\n", ""), repo.root))


def test_edit_that_grows_an_oversized_file_is_refused(repo: Repo) -> None:
    target = repo.write("big.py", repo.lines_of(600))
    decision = decide(edit(target, "line 7\n", "line 7\nextra\n"), repo.root)
    assert_denied(decision, "big.py", 601)


def test_edit_with_replace_all_replaces_every_occurrence(repo: Repo) -> None:
    target = repo.write("file.py", "x = 1\n" * 300)
    decision = decide(edit(target, "x = 1\n", "x = 1\ny = 2\n", replace_all=True), repo.root)
    assert_denied(decision, "file.py", 600)


@pytest.mark.parametrize("replace_all", [None, False])
def test_edit_with_an_old_string_that_is_not_unique_passes(
    repo: Repo, replace_all: bool | None
) -> None:
    # The Edit tool refuses this call itself, so the hook lets it through to that refusal.
    target = repo.write("file.py", "x = 1\n" * 300)
    payload = edit(target, "x = 1\n", "x = 1\ny = 2\n", replace_all=replace_all)
    assert_silent(decide(payload, repo.root))


def test_edit_with_a_missing_old_string_passes(repo: Repo) -> None:
    target = repo.write("file.py", repo.lines_of(500))
    assert_silent(decide(edit(target, "absent", repo.lines_of(100)), repo.root))


def test_edit_of_a_file_that_does_not_exist_passes(repo: Repo) -> None:
    assert_silent(decide(edit(repo.root / "gone.py", "a", repo.lines_of(600)), repo.root))


def test_edit_with_an_empty_old_string_creates_a_new_file(repo: Repo) -> None:
    decision = decide(edit(repo.root / "new.py", "", repo.lines_of(501)), repo.root)
    assert_denied(decision, "new.py", 501)


def test_edit_with_an_empty_old_string_on_a_file_with_content_passes(repo: Repo) -> None:
    target = repo.write("file.py", "x\n")
    assert_silent(decide(edit(target, "", repo.lines_of(600)), repo.root))


# Exempt and out of scope


def test_file_listed_as_generated_passes(repo: Repo) -> None:
    repo.write(".gatehouse/generated.txt", "gen/*.txt | ./generate.sh\n")
    assert_silent(decide(write(repo.root / "gen" / "big.txt", repo.lines_of(600)), repo.root))


def test_ignored_file_passes(repo: Repo) -> None:
    repo.write(".gitignore", "build/\n")
    assert_silent(decide(write(repo.root / "build" / "out.txt", repo.lines_of(600)), repo.root))


def test_tracked_file_matching_an_ignore_rule_is_checked(repo: Repo) -> None:
    repo.write("build/kept.txt", "x\n")
    repo.commit()
    repo.write(".gitignore", "build/\n")
    decision = decide(write(repo.root / "build" / "kept.txt", repo.lines_of(501)), repo.root)
    assert_denied(decision, "build/kept.txt", 501)


def test_file_outside_any_repository_passes(repo: Repo, tmp_path: Path) -> None:
    outside = tmp_path / "elsewhere" / "big.py"
    assert_silent(decide(write(outside, repo.lines_of(600)), repo.root))


def test_file_in_another_repository_passes(repo: Repo, tmp_path: Path) -> None:
    other = tmp_path / "other"
    other.mkdir()
    repo.git("init", "--quiet", str(other))
    assert_silent(decide(write(other / "big.py", repo.lines_of(600)), repo.root))


def test_file_in_a_worktree_of_the_project_is_checked(repo: Repo, tmp_path: Path) -> None:
    worktree = tmp_path / "worktree"
    repo.git("worktree", "add", "--quiet", "--detach", str(worktree))
    decision = decide(write(worktree / "new.py", repo.lines_of(501)), repo.root)
    assert_denied(decision, "new.py", 501)


def test_symlink_that_leads_out_of_the_repository_passes(repo: Repo, tmp_path: Path) -> None:
    outside = tmp_path / "outside.py"
    outside.write_text("x\n")
    (repo.root / "link.py").symlink_to(outside)
    assert_silent(decide(write(repo.root / "link.py", repo.lines_of(600)), repo.root))


def test_binary_content_passes(repo: Repo) -> None:
    content = "\0" + repo.lines_of(600)
    assert_silent(decide(write(repo.root / "blob.bin", content), repo.root))
