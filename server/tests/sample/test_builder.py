"""SampleRepo: each step of the builder, on a new repo or a copy of the sample."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from horkos.output import ExitCode
from horkos.sample import SampleError, SampleRepo
from horkos.sample import builder as builder_module
from horkos.sample.clock import START, STEP, git_date
from horkos.sample.people import DANA, SAM
from tests.sample.fixtures import Sample


def log(repo: SampleRepo, revision: str, format: str) -> str:
    return repo.git.output("log", "-1", f"--format={format}", revision)


def test_create_refuses_a_folder_that_is_not_empty(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("mine\n")
    with pytest.raises(SampleError, match="not empty") as caught, SampleRepo.create(tmp_path):
        pass
    assert caught.value.exit_code == ExitCode.USAGE
    assert (tmp_path / "notes.txt").read_text() == "mine\n"


def test_create_refuses_a_file(tmp_path: Path) -> None:
    (tmp_path / "acme").write_text("")
    with pytest.raises(SampleError, match="is a file"), SampleRepo.create(tmp_path / "acme"):
        pass


def test_create_makes_nothing_when_git_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing() -> str:
        raise SampleError("git is not installed, or not on PATH")

    monkeypatch.setattr(builder_module, "find_git", missing)
    with pytest.raises(SampleError, match="git is not installed"), SampleRepo.create(tmp_path):
        pass
    assert not (tmp_path / "acme").exists()


def test_write_edit_delete_and_commit(tmp_path: Path) -> None:
    with SampleRepo.create(tmp_path / "acme") as repo:
        repo.write("bin/run", "#!/bin/sh\necho one\n", executable=True)
        repo.write("logo.bin", b"\0\1")
        repo.commit(DANA, "First")
        repo.edit("bin/run", "one", "two")
        repo.delete("logo.bin")
        repo.commit(SAM, "Second")
        tree = repo.git.output("ls-tree", "-r", "HEAD").splitlines()
        assert [(line.split()[0], line.split("\t")[1]) for line in tree] == [("100755", "bin/run")]
        assert (repo.folder / "bin/run").read_text() == "#!/bin/sh\necho two\n"
        assert log(repo, "HEAD", "%an %at") == f"Sam Okafor {int((START + STEP).timestamp())}"
        assert repo.git.output("config", "--get", "gpg.ssh.allowedSignersFile")


def test_edit_refuses_text_that_is_not_there_exactly_once(tmp_path: Path) -> None:
    with SampleRepo.create(tmp_path / "acme") as repo:
        repo.write("a.txt", "x x\n")
        with pytest.raises(SampleError, match=r"'x' is in a\.txt 2 times, not once"):
            repo.edit("a.txt", "x", "y")


def test_open_carries_the_clock_on_after_the_newest_date(sample_repo: Sample) -> None:
    repo = sample_repo.repo
    newest = int(repo.git.output("log", "--all", "-1", "--format=%ct"))
    assert repo.clock.next() == git_date(datetime.fromtimestamp(newest, UTC) + STEP)


def test_open_an_empty_repo_starts_the_clock_at_the_start(tmp_path: Path) -> None:
    with SampleRepo.create(tmp_path / "acme"):
        pass
    with SampleRepo.open(tmp_path / "acme") as repo:
        assert repo.clock.next() == git_date(START)


def test_cherry_pick_keeps_the_author_and_takes_a_new_committer(sample_repo: Sample) -> None:
    repo = sample_repo.repo
    repo.switch("main")
    repo.cherry_pick("feature/first", by=SAM)
    assert log(repo, "HEAD", "%an %at %s") == log(repo, "feature/first", "%an %at %s")
    assert log(repo, "HEAD", "%cn") == "Sam Okafor"
    assert repo.sha("HEAD~1") == sample_repo.manifest.sha("refs/heads/main")


def test_a_rebase_meant_to_conflict_must_conflict(sample_repo: Sample) -> None:
    repo = sample_repo.repo
    repo.switch("feature/clean")
    with pytest.raises(SampleError, match="meant to conflict, and applied cleanly"):
        repo.rebase_onto("main", by=SAM, resolve={"api/limits.py": ""})


def test_a_rebase_that_conflicts_without_a_resolution_fails(sample_repo: Sample) -> None:
    repo = sample_repo.repo
    repo.switch("feature/conflict")
    with pytest.raises(SampleError, match="git rebase --quiet main failed"):
        repo.rebase_onto("main", by=DANA)
