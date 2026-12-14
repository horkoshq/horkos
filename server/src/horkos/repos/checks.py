"""Each check inspect runs on one repo, in order, read-only and offline.

Every check adds a Finding: ok, a warning or a problem, with a message and a fix when it isn't
ok. A check that can't go on, such as a path that doesn't exist, returns False, and the checks
after it, which need what it found, don't run. Nothing here runs fetch, ls-remote or any
command that touches the network: whether the push branch is live on the remote is checked at
the GO (P3.3).
"""

from pathlib import Path

from horkos.repos.findings import BranchSource, Collected, Finding, Status
from horkos.repos.location import read_location, same_folder
from horkos.repos.remote_checks import (
    check_fetched,
    check_github,
    check_push_branch,
    check_remote,
)

__all__ = ["CHECKS", "BranchSource", "Collected", "Finding", "Status"]


def check_folder(found: Collected) -> bool:
    path, shown = found.repo.path, found.repo.shown
    if not path.exists():
        return found.stop(
            "path", "not found", f"{shown} doesn't exist.", "clone it there, or correct the path."
        )
    if not path.is_dir():
        return found.stop(
            "path", "not a folder", f"{shown} isn't a folder.", "point path at your clone's folder."
        )
    return found.ok("path")


def check_repository(found: Collected) -> bool:
    shown = found.repo.shown
    found.location = location = read_location(found.repo.path, shown)
    if location is None:
        return found.stop(
            "repository",
            "not a repository",
            f"{shown} isn't a git repository.",
            "clone it there, or correct the path.",
        )
    if location.bare:
        return found.stop(
            "repository",
            "bare",
            f"{shown} is a bare repository.",
            "point path at a clone with files.",
        )
    if not location.inside_work_tree:
        return found.stop(
            "repository",
            "a .git folder",
            f"{shown} is inside a repository's .git folder.",
            "set path to the folder that holds .git.",
        )
    return found.ok("repository")


def check_top(found: Collected) -> bool:
    _, top = found.git("rev-parse", "--show-toplevel")
    found.top = Path(top)
    if not same_folder(found.top, found.repo.path):
        outer = found.registry.shown(found.top)
        return found.stop(
            "top",
            "not the top folder",
            f"{found.repo.shown} is inside the repository {outer}.",
            f"set path to its top folder, {outer}.",
        )
    return found.ok("top")


def check_worktree(found: Collected) -> bool:
    if found.location is not None and found.location.is_worktree:
        main = found.registry.shown(found.location.main_clone)
        return found.warn(
            "worktree",
            "a worktree",
            f"{found.repo.shown} is a worktree of {main}.",
            "point path at the main clone, so Launch's worktrees share it.",
        )
    return found.ok("worktree")


CHECKS = (
    check_folder,
    check_repository,
    check_top,
    check_worktree,
    check_remote,
    check_github,
    check_push_branch,
    check_fetched,
)
"""In order: each needs what the ones before it found."""
