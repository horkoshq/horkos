"""Repo and RepoRegistry: the repos in horkos.yaml, read once, in the order written.

The first is the default repo. Nothing here reads git: inspect does that, and describe() calls
it. RepoRegistry.get refuses an id it doesn't know, listing those it does: it never falls back
to the default, which would hide a typo.
"""

import os
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Self

from horkos.config import LoadedConfig, ReviewMode, resolve_local_path
from horkos.json_data import JsonData
from horkos.repos.errors import UnknownRepo

if TYPE_CHECKING:
    from horkos.repos.inspect import RepoFacts


def shown_path(path: Path, home: Path) -> str:
    """`path` as Horkos shows it: ~ for your home folder, as horkos.yaml writes it."""
    try:
        inside = path.relative_to(home)
    except ValueError:
        return str(path)
    return "~" if not inside.parts else f"~{os.sep}{inside}"


@dataclass(frozen=True, slots=True)
class Repo:
    """One repository the room works in, with its path resolved on this machine."""

    id: str
    path: Path
    """The clone's folder, absolute: ~ and relative paths resolved, links kept."""
    written: str
    """The path as horkos.yaml writes it, such as ~/src/acme-commerce."""
    shown: str
    """The path as Horkos shows it, with ~ for your home folder."""
    github: str | None
    remote: str
    push_branch: str | None
    """The branch set in horkos.yaml, or None for the remote's default."""
    review: ReviewMode
    is_default: bool


class RepoRegistry:
    """Every repo in horkos.yaml, in order. Build it once with from_config."""

    def __init__(self, repos: Sequence[Repo], home: Path) -> None:
        self._repos = tuple(repos)
        self.home = home

    @classmethod
    def from_config(cls, loaded: LoadedConfig, *, home: Path | None = None) -> Self:
        """The repos of `loaded`, each path read from the folder that holds horkos.yaml."""
        home = Path.home() if home is None else home
        folder = loaded.file.parent
        repos: list[Repo] = []
        for index, entry in enumerate(loaded.config.repos):
            path = resolve_local_path(entry.path, home=home, folder=folder).absolute()
            repos.append(
                Repo(
                    id=entry.id,
                    path=path,
                    written=entry.path,
                    shown=shown_path(path, home),
                    github=entry.github,
                    remote=entry.remote,
                    push_branch=entry.push_branch,
                    review=entry.review,
                    is_default=index == 0,
                )
            )
        return cls(repos, home)

    def __iter__(self) -> Iterator[Repo]:
        return iter(self._repos)

    def __len__(self) -> int:
        return len(self._repos)

    def ids(self) -> tuple[str, ...]:
        return tuple(repo.id for repo in self._repos)

    @property
    def default(self) -> Repo:
        """The first repo: where work with no other evidence of its repo goes."""
        return self._repos[0]

    def get(self, repo_id: str) -> Repo:
        """The repo with `repo_id`. Raises UnknownRepo, listing the ids, for any other."""
        for repo in self._repos:
            if repo.id == repo_id:
                return repo
        raise UnknownRepo(
            f"No repo has the id {repo_id}. The repos are: {', '.join(self.ids())}.",
            "use one of those ids, or add the repository with horkos repos add",
        )

    def shown(self, path: Path) -> str:
        return shown_path(path, self.home)

    def describe(self, facts: Sequence["RepoFacts"] | None = None) -> list[dict[str, JsonData]]:
        """Each repo as plain data, for the API and the agents' room rules: id, path, github,
        remote, push_branch with where it came from, review, whether it's the default, and
        whether its folder is there. Reads git through inspect_all unless given `facts`."""
        from horkos.repos.inspect import inspect_all  # inspect imports this module.

        found = inspect_all(self) if facts is None else facts
        return [each.describe() for each in found]
