from __future__ import annotations

import sys
import time
from typing import TYPE_CHECKING

import pytest

from horkos.checks.generated import Entry, EntryResult, check_entries, check_entry

if TYPE_CHECKING:
    from conftest import Repo

TIMEOUT = 30.0


def run(repo: Repo, glob: str, command: str, timeout: float = TIMEOUT) -> EntryResult:
    [result] = check_entries(repo.root, [Entry(1, glob, command)], timeout)
    return result


def committed_lockfile(repo: Repo) -> None:
    repo.write("gen/data.lock", "one\ntwo\n")
    repo.commit()


def test_identical_rewrite_passes(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    command = f"{gen_tool} write gen/data.lock one two"
    assert run(repo, "gen/*.lock", command) == EntryResult(Entry(1, "gen/*.lock", command))
    assert repo.status() == ""


def test_command_runs_from_the_repository_root(
    repo: Repo, gen_tool: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    committed_lockfile(repo)
    monkeypatch.chdir(repo.root / "gen")
    assert run(repo, "gen/data.lock", f"{gen_tool} exists gen/data.lock").problem is None


def test_in_runs_the_command_from_that_directory(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    assert run(repo, "gen/data.lock", f"in gen: {gen_tool} exists data.lock").problem is None
    assert run(repo, "gen/data.lock", f"in gen: {gen_tool} exists gen/data.lock").problem == (
        "exited with code 1"
    )


def test_a_missing_directory_fails_without_running(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", f"in nowhere: {gen_tool} write ran.txt x")
    assert result.problem == "the directory nowhere does not exist"
    assert not (repo.root / "ran.txt").exists()


def test_a_missing_program_fails(repo: Repo) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", "horkos-test-no-such-program --flag")
    assert result.problem == "horkos-test-no-such-program is not installed or not on PATH"


def test_a_program_named_by_path_is_looked_up_from_its_directory(repo: Repo) -> None:
    committed_lockfile(repo)
    # gen/ exists, but it is a directory, not a program.
    result = run(repo, "gen/data.lock", "./gen")
    assert result.problem == "./gen is not installed or not on PATH"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows finds programs by extension")
def test_a_program_that_cannot_start_fails(repo: Repo) -> None:
    committed_lockfile(repo)
    program = repo.write("gen/not-a-program", "neither a binary nor a script\n")
    program.chmod(0o755)
    result = run(repo, "gen/data.lock", "gen/not-a-program")
    assert result.problem == "gen/not-a-program could not start: Exec format error"


def test_an_entry_with_shell_operators_fails_without_running(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", f"{gen_tool} write ran.txt x; true")
    assert result.problem is not None
    assert result.problem.startswith("shell operators are not allowed: ;")
    assert not (repo.root / "ran.txt").exists()


def test_changed_output_fails_and_is_left_in_place(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", f"{gen_tool} append gen/data.lock changed")
    assert result.problem is not None
    assert "differ from what is committed" in result.problem
    assert result.changed == ("gen/data.lock",)
    assert result.new == ()
    assert repo.status() == " M gen/data.lock\n"


def test_extra_file_fails(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", f"{gen_tool} write gen/extra.txt x")
    assert result.problem is not None
    assert result.changed == ()
    assert result.new == ("gen/extra.txt",)


def test_existing_untracked_files_are_not_blamed(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    repo.write("scratch.txt", "mine\n")
    assert run(repo, "gen/data.lock", f"{gen_tool} exists gen/data.lock").problem is None


def test_deleted_file_fails(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", f"{gen_tool} delete gen/data.lock")
    assert result.problem is not None
    assert result.changed == ("gen/data.lock",)


def test_renamed_staged_file_in_status_is_parsed(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    repo.git("mv", "README.md", "README.txt")
    assert run(repo, "gen/data.lock", f"{gen_tool} exists gen/data.lock").problem is None


def test_stale_glob_fails_without_running_the_command(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/missing.lock", f"{gen_tool} write ran.txt x")
    assert result.problem == "stale entry: the glob matches no tracked file"
    assert not (repo.root / "ran.txt").exists()


def test_untracked_match_is_still_stale(repo: Repo, gen_tool: str) -> None:
    repo.write("gen/new.lock", "x\n")
    result = run(repo, "gen/new.lock", f"{gen_tool} exists gen/new.lock")
    assert result.problem == "stale entry: the glob matches no tracked file"


def test_uncommitted_changes_fail_without_running_the_command(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    repo.write("gen/data.lock", "edited\n")
    result = run(repo, "gen/data.lock", f"{gen_tool} write ran.txt x")
    assert result.problem is not None
    assert "uncommitted changes" in result.problem
    assert not (repo.root / "ran.txt").exists()


def test_failing_command_fails_with_its_output(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", f"{gen_tool} fail 3 boom")
    assert result.problem == "exited with code 3"
    assert result.output == "boom"


def test_output_is_cut_to_the_last_lines(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", f"{gen_tool} count 100")
    assert result.output.splitlines() == [str(number) for number in range(81, 101)]


def test_timeout_fails_and_stops_the_whole_process_tree(repo: Repo, gen_tool: str) -> None:
    committed_lockfile(repo)
    beat = repo.root.parent / "beat.txt"
    started = time.monotonic()
    result = run(repo, "gen/data.lock", f"{gen_tool} tree {beat.as_posix()}", timeout=2)
    assert result.problem == "timed out after 2s"
    assert time.monotonic() - started < 15
    assert beat.exists(), "the grandchild never started, so the test proves nothing"
    # The grandchild adds to the file every 50 ms while it lives.
    time.sleep(0.5)
    size = beat.stat().st_size
    time.sleep(1)
    assert beat.stat().st_size == size, "a child of the command outlived the timeout"


def test_entries_run_in_order(repo: Repo, gen_tool: str) -> None:
    repo.write("a.lock", "a\n")
    repo.write("b.lock", "b\n")
    repo.commit()
    entries = [
        Entry(1, "a.lock", f"{gen_tool} exists a.lock"),
        Entry(2, "b.lock", f"{gen_tool} append b.lock x"),
    ]
    results = check_entries(repo.root, entries, TIMEOUT)
    assert [result.problem is None for result in results] == [True, False]


def test_check_entry_uses_the_given_tracked_list(repo: Repo) -> None:
    result = check_entry(repo.root, Entry(1, "*.md", "true"), [], TIMEOUT)
    assert result.problem == "stale entry: the glob matches no tracked file"
