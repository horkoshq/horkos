"""The guarantee: the sample repo is the same, byte for byte, on every build and every system.

Two builds run, one in this process and one through the CLI in another process, from
another current folder, into another absolute path, and on Linux and macOS with another umask.
Their refs, their objects and their manifests must be identical, and the manifest must equal the
golden file, which CI checks on Linux, macOS and Windows: so all three build the same SHAs.

When a SHA differs, the message names the first ref that differs and prints `git cat-file -p` of
the first commit on it that differs in each build, so the field that moved is plain to see.
"""

import json
import os
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path

import pytest

from horkos.sample import Manifest, SampleRepo, build_sample_repo
from horkos.sample.commands import manifest_text

GOLDEN = Path(__file__).resolve().parents[1] / "data" / "sample_repo_manifest.json"
REGENERATE = "if the story changed on purpose, run `just sample-manifest` and review the diff"


def build_in_another_process(folder: Path, cwd: Path) -> "subprocess.Popen[str]":
    """`horkos sample create <folder> --json` from `cwd`, with umask 077 off Windows."""
    cwd.mkdir()
    return subprocess.Popen(  # noqa: S603  A list of arguments, no shell.
        [sys.executable, "-m", "horkos", "sample", "create", str(folder), "--json"],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        umask=-1 if os.name == "nt" else 0o077,
    )


def first_differing_ref(ours: Mapping[str, str], theirs: Mapping[str, str]) -> str | None:
    """The first ref, by name, whose SHA differs between two ref maps."""
    names = sorted(ours.keys() | theirs.keys())
    return next((ref for ref in names if ours.get(ref) != theirs.get(ref)), None)


def explain_builds(
    first: SampleRepo, second: SampleRepo, refs: tuple[Mapping[str, str], Mapping[str, str]]
) -> str:
    """Name the first ref that differs between two builds, and show the first commit on it that
    differs in each, as `git cat-file -p` prints it."""
    ref = first_differing_ref(*refs)
    if ref is None:
        return "every ref has the same SHA, yet the manifests differ"
    shas = [each.get(ref) for each in refs]
    lines = [f"{ref} is {shas[0]} in the first build and {shas[1]} in the second."]
    if None in shas:
        return lines[0]
    histories = [repo.git.output("rev-list", "--reverse", ref).split() for repo in (first, second)]
    commits = next(pair for pair in zip(*histories, strict=False) if pair[0] != pair[1])
    for name, repo, commit in zip(("first", "second"), (first, second), commits, strict=True):
        shown = repo.git.output("cat-file", "-p", commit)
        lines += [f"--- {name} build: git cat-file -p {commit}", shown]
    return "\n".join(lines)


def explain_golden(repo: SampleRepo, refs: Mapping[str, str], golden: Mapping[str, str]) -> str:
    """Name the first ref whose SHA differs from the golden file, and show what was built."""
    ref = first_differing_ref(refs, golden)
    if ref is None:
        return f"every ref has the golden SHA, yet the manifest differs; {REGENERATE}"
    lines = [f"{ref} is {refs.get(ref)} here and {golden.get(ref)} in the golden file.", REGENERATE]
    if ref in refs:
        lines += [f"--- this build: git cat-file -p {ref}", repo.git.output("cat-file", "-p", ref)]
    return "\n".join(lines)


def objects(repo: SampleRepo) -> str:
    return repo.git.output("cat-file", "--batch-all-objects", "--batch-check")


def test_two_builds_and_the_golden_file_are_identical(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # One build after the other, not side by side: the first one's time is the build alone,
    # the number the 2 s budget is checked against in every CI log. Side by side, the two
    # builds' git processes contend for the runner, and the time no longer measures one build.
    started = time.perf_counter()
    manifest: Manifest = build_sample_repo(tmp_path / "first" / "acme")
    seconds = time.perf_counter() - started
    with capsys.disabled():
        print(f"\nsample repo built in {seconds:.2f} s")
    other = build_in_another_process(tmp_path / "second" / "acme", tmp_path / "elsewhere")
    stdout, stderr = other.communicate(timeout=120)
    assert other.returncode == 0, stderr
    with (
        SampleRepo.open(tmp_path / "first" / "acme") as first,
        SampleRepo.open(tmp_path / "second" / "acme") as second,
    ):
        other_manifest = json.loads(stdout)
        refs = (manifest.refs, other_manifest["refs"])
        assert refs[0] == refs[1], explain_builds(first, second, refs)
        assert objects(first) == objects(second), "the objects differ: compare git fsck output"
        assert first.git.output("for-each-ref") == second.git.output("for-each-ref")
        assert manifest.to_json() == other_manifest

        golden = json.loads(GOLDEN.read_bytes())
        assert manifest.refs == golden["refs"], explain_golden(first, manifest.refs, golden["refs"])
        assert manifest_text(manifest) == GOLDEN.read_text(encoding="utf-8"), REGENERATE

        for repo in (first, second):
            repo.git.run("fsck", "--strict", "--no-dangling")
            signed = manifest.situation("signed").after
            for commit in (signed, f"{signed}~1"):
                repo.git.run("verify-commit", commit)
