"""The evidence of a piece of work's repo, each kind on its own: a prompt's Repo: line, a path in
a clone or a worktree, and a commit. resolve weighs them together.

A prompt counts only through a line of its own that reads Repo: <value>, in any case, with an
optional leading -, * or >, and the value optionally in backticks. Only the first such line
counts. Any other mention of a repo in the text never does: a prompt may talk about another repo.
"""

import re
from pathlib import Path

from horkos.repos.errors import AmbiguousRepo, UnknownRepo
from horkos.repos.git import check_sha, run_git
from horkos.repos.location import common_dir, same_folder
from horkos.repos.registry import Repo, RepoRegistry

REPO_LINE = re.compile(
    r"^[ \t]*(?:[-*>][ \t]*)?repo:[ \t]*(?P<tick>`?)(?P<value>[^`\s](?:[^`\n]*[^`\s])?)(?P=tick)"
    r"[ \t]*\r?$",
    re.IGNORECASE | re.MULTILINE,
)


def named_in(registry: RepoRegistry, text: str) -> Repo | None:
    """The repo the first Repo: line of `text` names, or None when it has none. The value is a
    repo's id, its path (as written, with ~ for home, or the same folder), or its GitHub
    owner/name. Raises UnknownRepo for a value that names no repo, and AmbiguousRepo for one
    that names two, such as one's id and another's path."""
    found = REPO_LINE.search(text)
    if found is None:
        return None
    value = found["value"]
    matches = [repo for repo in registry if _names(repo, value, registry.home)]
    if not matches:
        raise UnknownRepo(
            f"The prompt's Repo: line says {value}, which is no repo's id, path or GitHub "
            f"name. The repos are: {', '.join(registry.ids())}.",
            "correct the Repo: line, or add the repository with horkos repos add",
        )
    if len(matches) > 1:
        raise AmbiguousRepo(
            f"The prompt's Repo: line says {value}, which names "
            f"{' and '.join(repo.id for repo in matches)}.",
            f"write the repo's id instead, such as Repo: {matches[0].id}",
        )
    return matches[0]


def _names(repo: Repo, value: str, home: Path) -> bool:
    if value.lower() == repo.id or (repo.github and value.lower() == repo.github.lower()):
        return True
    if value.rstrip("/\\") == repo.written.rstrip("/\\"):
        return True
    path = Path(value)
    if path.parts[:1] == ("~",):
        path = home.joinpath(*path.parts[1:])
    return path.is_absolute() and same_folder(path, repo.path)


def owning(registry: RepoRegistry, path: Path) -> Repo | None:
    """The repo whose clone holds `path`, in its main working tree or one of its worktrees:
    their git common dirs are one folder. None when `path` is in no repo of the registry."""
    folder = path if path.is_dir() else path.parent
    if not folder.is_dir():
        return None
    found = common_dir(folder.absolute(), registry.shown(folder.absolute()))
    if found is None:
        return None
    for repo in registry:
        if repo.path.is_dir():
            mine = common_dir(repo.path, repo.shown)
            if mine is not None and same_folder(mine, found):
                return repo
    return None


def locate(registry: RepoRegistry, sha: str) -> list[tuple[Repo, str]]:
    """Each repo that holds the commit `sha`, 7 to 40 hex digits, with its full SHA. A fork and
    its upstream can both hold it. A repo whose folder isn't there holds nothing. Not cached:
    a fetch changes the answer. Raises BadCommit for anything but hex digits, and GitReadError
    when a repo can't be read, since its answer is unknown."""
    sha = check_sha(sha)
    found: list[tuple[Repo, str]] = []
    for repo in registry:
        if not repo.path.is_dir():
            continue
        result = run_git(
            repo.path, "rev-parse", "--verify", "--quiet", "--end-of-options",
            f"{sha}^{{commit}}", shown=repo.shown,
        )  # fmt: skip
        if result.ok and result.line:
            found.append((repo, result.line))
    return found
