"""Where a folder's repository is: its git dir and common dir, and whether it's bare.

A linked worktree's .git file points at its own git dir, <main>/.git/worktrees/<id>, and that
names the main clone's .git as the common dir, which holds the refs, objects and config every
worktree shares (git-worktree(1), DETAILS, https://git-scm.com/docs/git-worktree). So two paths
are in the same repository when their common dirs are the same folder: through a link, another
spelling, another case on macOS and Windows, or a worktree. The folders are compared by what the
system says they are (os.path.samefile), never by their text.

Common dirs are cached per process, keyed by the path asked about: refresh() forgets them.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from horkos.repos.git import run_git


@dataclass(frozen=True, slots=True)
class Location:
    """What git rev-parse says about a folder."""

    common_dir: Path
    """The repository's shared .git folder: the main clone's .git for a worktree."""
    git_dir: Path
    """This working tree's own git dir: <common>/worktrees/<id> for a linked worktree."""
    bare: bool
    inside_work_tree: bool

    @property
    def is_worktree(self) -> bool:
        """Whether this is a linked worktree of another clone."""
        return not same_folder(self.common_dir, self.git_dir)

    @property
    def main_clone(self) -> Path:
        """The folder of the clone that owns the common dir."""
        return self.common_dir.parent if self.common_dir.name == ".git" else self.common_dir


_CACHE: dict[Path, Path | None] = {}


def read_location(folder: Path, shown: str) -> Location | None:
    """Where the repository holding `folder` is, or None when `folder` isn't in one."""
    result = run_git(
        folder,
        "rev-parse",
        "--path-format=absolute",
        "--git-common-dir",
        "--git-dir",
        "--is-bare-repository",
        "--is-inside-work-tree",
        shown=shown,
    )
    lines = result.stdout.splitlines()
    if not result.ok or len(lines) != 4:
        return None
    common, git_dir, bare, inside = lines
    found = Location(Path(common), Path(git_dir), bare == "true", inside == "true")
    _CACHE[folder] = found.common_dir
    return found


def common_dir(folder: Path, shown: str) -> Path | None:
    """The common dir of the repository holding `folder`, cached; None outside one."""
    if folder not in _CACHE:
        read_location(folder, shown)
        _CACHE.setdefault(folder, None)
    return _CACHE[folder]


def refresh() -> None:
    """Forget every cached common dir, after a clone moves or a worktree is made."""
    _CACHE.clear()


def same_folder(first: Path, second: Path) -> bool:
    """Whether two paths are one folder on disk. Paths that aren't there compare as text."""
    try:
        return os.path.samefile(first, second)
    except OSError:
        return os.path.normcase(os.path.abspath(first)) == os.path.normcase(os.path.abspath(second))
