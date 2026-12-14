"""Real git repositories for the repos tests, built in each test's own folder, never the network.

A Scene holds a bare remote with main and dev, a clone of it with origin/HEAD recorded, a
worktree of that clone, a fork (a second bare repo cloned from the first) and its clone, which
share history with the first, and a clone with no origin/HEAD. Tests set up their repositories
with git here; the code under test only reads them, through horkos.repos.git.
"""

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from horkos.config import LoadedConfig, load_config
from horkos.repos import RepoRegistry
from horkos.secrets import child_environment

IDENTITY = {
    "GIT_AUTHOR_NAME": "Dana Ortiz",
    "GIT_AUTHOR_EMAIL": "dana@example.org",
    "GIT_COMMITTER_NAME": "Dana Ortiz",
    "GIT_COMMITTER_EMAIL": "dana@example.org",
}


def git(folder: Path, *args: str) -> str:
    """Run git in `folder` to set a test up, and return its output without the line break."""
    result = subprocess.run(  # noqa: S603  A list of arguments, no shell.
        ["git", "-c", "init.defaultBranch=main", "-c", "commit.gpgSign=false", *args],  # noqa: S607
        cwd=folder,
        env=child_environment(IDENTITY),
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


@dataclass(frozen=True)
class Scene:
    root: Path
    remote: Path
    clone: Path
    worktree: Path
    fork_remote: Path
    fork: Path
    headless: Path
    """A clone whose origin has no recorded default branch: no refs/remotes/origin/HEAD."""
    first: str
    """The SHA of the commit every repo here holds."""
    only_clone: str
    """A commit only the clone holds: made there, never pushed."""


def make_scene(root: Path) -> Scene:
    """Build every repository a Scene holds, under `root`."""
    root.mkdir(parents=True, exist_ok=True)
    remote = root / "remote.git"
    git(root, "init", "--bare", "--quiet", str(remote))
    seed = root / "seed"
    git(root, "init", "--quiet", str(seed))
    git(seed, "commit", "--quiet", "--allow-empty", "-m", "First")
    git(seed, "branch", "dev")
    git(seed, "remote", "add", "origin", str(remote))
    git(seed, "push", "--quiet", "origin", "main", "dev")
    first = git(seed, "rev-parse", "HEAD")
    clone = root / "acme-commerce"
    git(root, "clone", "--quiet", str(remote), str(clone))
    git(clone, "remote", "set-url", "origin", "https://github.com/acme/commerce.git")
    git(clone, "commit", "--quiet", "--allow-empty", "-m", "Local")
    only_clone = git(clone, "rev-parse", "HEAD")
    worktree = root / "wt" / "feature"
    git(clone, "worktree", "add", "--quiet", "-b", "feature", str(worktree))
    fork_remote = root / "fork.git"
    git(root, "clone", "--quiet", "--bare", str(remote), str(fork_remote))
    fork = root / "fork"
    git(root, "clone", "--quiet", str(fork_remote), str(fork))
    git(fork, "remote", "set-url", "origin", "git@github.com:someone/commerce.git")
    headless = root / "headless"
    git(root, "clone", "--quiet", str(remote), str(headless))
    git(headless, "remote", "set-head", "origin", "--delete")
    return Scene(root, remote, clone, worktree, fork_remote, fork, headless, first, only_clone)


ROLE = "roles/reviewer.md"


def write_config(folder: Path, repos: list[dict[str, Any]]) -> Path:
    """horkos.yaml in `folder` with `repos`, and its one role file."""
    data = {
        "version": 2,
        "project": {"name": "Acme"},
        "operator": {"name": "Dana Ortiz", "handle": "dana"},
        "repos": repos,
        "agents": [{"id": "reviewer", "role": ROLE}],
    }
    (folder / "roles").mkdir(parents=True, exist_ok=True)
    (folder / ROLE).write_text("You review.\n", encoding="utf-8")
    file = folder / "horkos.yaml"
    file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return file


def loaded(folder: Path, repos: list[dict[str, Any]]) -> LoadedConfig:
    return load_config(write_config(folder, repos), environ={}, cwd=folder)


def registry(folder: Path, repos: list[dict[str, Any]], home: Path | None = None) -> RepoRegistry:
    """The registry of a horkos.yaml in `folder` holding `repos`. Paths are as written there:
    relative ones are read from `folder`."""
    return RepoRegistry.from_config(loaded(folder, repos), home=home or folder / "home")


def entry(repo_id: str, path: Path | str, **extra: Any) -> dict[str, Any]:
    return {"id": repo_id, "path": os.fspath(path), **extra}
