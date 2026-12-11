from __future__ import annotations

import time
from typing import TYPE_CHECKING

import pytest

from gatehouse.checks.generated import Entry, EntryResult, check_entries, check_entry

if TYPE_CHECKING:
    from conftest import Repo

TIMEOUT = 30.0


def run(repo: Repo, glob: str, command: str, timeout: float = TIMEOUT) -> EntryResult:
    [result] = check_entries(repo.root, [Entry(1, glob, command)], timeout)
    return result


def committed_lockfile(repo: Repo) -> None:
    repo.write("gen/data.lock", "one\ntwo\n")
    repo.commit()


def test_identical_rewrite_passes(repo: Repo) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/*.lock", "printf 'one\\ntwo\\n' > gen/data.lock")
    assert result == EntryResult(Entry(1, "gen/*.lock", "printf 'one\\ntwo\\n' > gen/data.lock"))
    assert repo.status() == ""


def test_command_runs_from_the_repository_root(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    committed_lockfile(repo)
    monkeypatch.chdir(repo.root / "gen")
    result = run(repo, "gen/data.lock", "test -f gen/data.lock")
    assert result.problem is None


def test_changed_output_fails_and_is_left_in_place(repo: Repo) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", "echo changed >> gen/data.lock")
    assert result.problem is not None
    assert "differ from what is committed" in result.problem
    assert result.changed == ("gen/data.lock",)
    assert result.new == ()
    assert repo.status() == " M gen/data.lock\n"


def test_extra_file_fails(repo: Repo) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", "echo x > gen/extra.txt")
    assert result.problem is not None
    assert result.changed == ()
    assert result.new == ("gen/extra.txt",)


def test_existing_untracked_files_are_not_blamed(repo: Repo) -> None:
    committed_lockfile(repo)
    repo.write("scratch.txt", "mine\n")
    result = run(repo, "gen/data.lock", "true")
    assert result.problem is None


def test_deleted_file_fails(repo: Repo) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", "rm gen/data.lock")
    assert result.problem is not None
    assert result.changed == ("gen/data.lock",)


def test_renamed_staged_file_in_status_is_parsed(repo: Repo) -> None:
    committed_lockfile(repo)
    repo.git("mv", "README.md", "README.txt")
    result = run(repo, "gen/data.lock", "true")
    assert result.problem is None


def test_stale_glob_fails_without_running_the_command(repo: Repo) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/missing.lock", "touch ran.txt")
    assert result.problem == "stale entry: the glob matches no tracked file"
    assert not (repo.root / "ran.txt").exists()


def test_untracked_match_is_still_stale(repo: Repo) -> None:
    repo.write("gen/new.lock", "x\n")
    result = run(repo, "gen/new.lock", "true")
    assert result.problem == "stale entry: the glob matches no tracked file"


def test_uncommitted_changes_fail_without_running_the_command(repo: Repo) -> None:
    committed_lockfile(repo)
    repo.write("gen/data.lock", "edited\n")
    result = run(repo, "gen/data.lock", "touch ran.txt")
    assert result.problem is not None
    assert "uncommitted changes" in result.problem
    assert not (repo.root / "ran.txt").exists()


def test_failing_command_fails_with_its_output(repo: Repo) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", "echo boom >&2; exit 3")
    assert result.problem == "exited with code 3"
    assert result.output == "boom"


def test_output_is_cut_to_the_last_lines(repo: Repo) -> None:
    committed_lockfile(repo)
    result = run(repo, "gen/data.lock", "seq 1 100; exit 1")
    assert result.output.splitlines() == [str(number) for number in range(81, 101)]


def test_timeout_fails_and_stops_child_processes(repo: Repo) -> None:
    committed_lockfile(repo)
    started = time.monotonic()
    result = run(repo, "gen/data.lock", "sleep 30 & sleep 30; wait", timeout=1)
    assert result.problem == "timed out after 1s"
    assert time.monotonic() - started < 10


def test_entries_run_in_order(repo: Repo) -> None:
    repo.write("a.lock", "a\n")
    repo.write("b.lock", "b\n")
    repo.commit()
    entries = [Entry(1, "a.lock", "true"), Entry(2, "b.lock", "echo x >> b.lock")]
    results = check_entries(repo.root, entries, TIMEOUT)
    assert [result.problem is None for result in results] == [True, False]


def test_check_entry_uses_the_given_tracked_list(repo: Repo) -> None:
    result = check_entry(repo.root, Entry(1, "*.md", "true"), [], TIMEOUT)
    assert result.problem == "stale entry: the glob matches no tracked file"
