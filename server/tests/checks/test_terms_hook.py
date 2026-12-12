"""scripts/hooks/check-terms.sh turns the refs pre-commit sets on a push into `--range`.

A fake `uv` on PATH prints the arguments it gets, so these tests check the script's logic alone.
The scratch-repository demo in the pull request runs it through pre-commit and real pushes.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "hooks" / "check-terms.sh"
BASH = shutil.which("bash")

# On Windows, pre-commit runs the script with Git Bash; a `bash` on PATH there may be WSL's, which
# can't see this file system the same way. The logic is the same on every platform.
pytestmark = pytest.mark.skipif(
    BASH is None or os.name == "nt", reason="needs a POSIX bash to run the hook script"
)


def run_hook(tmp_path: Path, **refs: str) -> list[str]:
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    uv = fake / "uv"
    uv.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@"\n')
    uv.chmod(0o755)
    environ = {k: v for k, v in os.environ.items() if not k.startswith("PRE_COMMIT_")}
    environ["PATH"] = f"{fake}{os.pathsep}{environ['PATH']}"
    environ.update({f"PRE_COMMIT_{name.upper()}": value for name, value in refs.items()})
    completed = subprocess.run(  # noqa: S603
        [str(BASH), str(SCRIPT)],
        cwd=tmp_path,
        env=environ,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return completed.stdout.splitlines()


PREFIX = ["--directory", "server", "run", "--locked", "horkos", "check", "terms"]


def test_an_update_or_a_new_branch_scans_from_ref_to_ref(tmp_path: Path) -> None:
    # A new branch looks the same: pre-commit sets FROM_REF to the parent of the first new commit.
    args = run_hook(
        tmp_path,
        from_ref="aaa111",
        to_ref="bbb222",
        local_branch="refs/heads/feat/x",
        remote_branch="refs/heads/feat/x",
    )
    assert args == [
        *PREFIX,
        "--range",
        "aaa111..bbb222",
        "--name",
        "refs/heads/feat/x",
        "--name",
        "refs/heads/feat/x",
    ]


def test_a_first_push_scans_the_whole_history_of_the_local_branch(tmp_path: Path) -> None:
    args = run_hook(tmp_path, local_branch="refs/heads/main", remote_branch="refs/heads/release")
    assert args == [
        *PREFIX,
        "--range",
        "refs/heads/main",
        "--name",
        "refs/heads/main",
        "--name",
        "refs/heads/release",
    ]


def test_with_no_refs_it_scans_the_working_tree(tmp_path: Path) -> None:
    assert run_hook(tmp_path) == PREFIX


def test_the_hook_is_installed_at_pre_push() -> None:
    config = (SCRIPT.parents[2] / ".pre-commit-config.yaml").read_text()
    assert "default_install_hook_types: [pre-commit, commit-msg, pre-push]" in config
    block = config[config.index("- id: check-terms") :]
    for line in (
        "entry: scripts/hooks/check-terms.sh",
        "stages: [pre-push]",
        "always_run: true",
        "pass_filenames: false",
        "verbose: true",
    ):
        assert line in block
