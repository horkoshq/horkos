"""resolve: which repo a piece of work is in, and how Horkos found it.

Units, turns and prompts (P2 and P3) all ask this one function, with whatever evidence they
have, so the room can say "shop, from the prompt's Repo: line". The rules, in order:

1. given: a repo id the work names. An id that isn't configured raises UnknownRepo, listing the
   ids. It never falls back.
2. prompt: the prompt's own Repo: line (horkos.repos.evidence.named_in). A value that names no
   repo raises UnknownRepo.
3. worktree: the path is in a clone or a worktree of the repo: their git common dirs match.
4. commit: a 7 to 40 hex SHA, looked up in every repo. In one: that repo. In several, as forks
   share history: AmbiguousRepo, unless other evidence picks one of them. In none: no evidence,
   since the commit may not be fetched yet.
5. Two kinds of evidence that name different repos raise ConflictingRepo, naming each piece and
   its repo. Evidence that agrees is fine.
6. With no evidence at all, the first repo, with how="default". A caller that must not guess,
   such as the GO (P3.3), refuses how == "default".
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from horkos.repos.errors import AmbiguousRepo, ConflictingRepo
from horkos.repos.evidence import locate, named_in, owning
from horkos.repos.registry import Repo, RepoRegistry

type How = Literal["given", "prompt", "worktree", "commit", "default"]

HOW_WORDS: dict[How, str] = {
    "given": "named by the work",
    "prompt": "from the prompt's Repo: line",
    "worktree": "from the folder the work is in",
    "commit": "from the commit, found only there",
    "default": "the default repo, with no other evidence",
}


@dataclass(frozen=True, slots=True)
class Resolution:
    """A piece of work's repo, and how it was found."""

    repo: Repo
    how: How

    def __str__(self) -> str:
        """Such as: shop, from the prompt's Repo: line."""
        return f"{self.repo.id}, {HOW_WORDS[self.how]}"


@dataclass(frozen=True, slots=True)
class _Evidence:
    how: How
    clause: str
    """What it says, to put in a sentence: the prompt's Repo: line says infra."""
    repo: Repo


def resolve(
    registry: RepoRegistry,
    *,
    repo_id: str | None = None,
    prompt: str | None = None,
    path: Path | None = None,
    commit: str | None = None,
) -> Resolution:
    """The repo the evidence names, and how. Raises UnknownRepo, AmbiguousRepo or
    ConflictingRepo, as the module docstring says: it never quietly picks one."""
    evidence: list[_Evidence] = []
    if repo_id is not None:
        repo = registry.get(repo_id)
        evidence.append(_Evidence("given", f"the work names {repo.id}", repo))
    named = named_in(registry, prompt) if prompt is not None else None
    if named is not None:
        evidence.append(_Evidence("prompt", f"the prompt's Repo: line says {named.id}", named))
    owner = owning(registry, path) if path is not None else None
    if owner is not None and path is not None:
        where = registry.shown(path.absolute())
        evidence.append(_Evidence("worktree", f"{where} is in {owner.id}", owner))
    holders = [repo for repo, _ in locate(registry, commit)] if commit is not None else []
    if commit is not None and len(holders) == 1:
        clause = f"commit {commit} is only in {holders[0].id}"
        evidence.append(_Evidence("commit", clause, holders[0]))
    _check_agrees(evidence)
    if len(holders) > 1:
        _check_one_of(commit or "", holders, evidence)
    if evidence:
        return Resolution(evidence[0].repo, evidence[0].how)
    return Resolution(registry.default, "default")


def _check_agrees(evidence: list[_Evidence]) -> None:
    if len({each.repo.id for each in evidence}) > 1:
        first, *rest = (each.clause for each in evidence)
        raise ConflictingRepo(
            f"{first[0].upper()}{first[1:]}, but {', and '.join(rest)}.",
            "correct the one that's wrong: " + _kinds(evidence),
        )


def _check_one_of(commit: str, holders: list[Repo], evidence: list[_Evidence]) -> None:
    """A commit in several repos: the other evidence must pick one of them."""
    names = _listed([repo.id for repo in holders])
    if not evidence:
        raise AmbiguousRepo(
            f"Commit {commit} is in {names}, and nothing else says which repo the work is in.",
            f"name the repo, such as with a Repo: {holders[0].id} line in the prompt",
        )
    chosen = evidence[0]
    if chosen.repo not in holders:
        clause = chosen.clause
        raise ConflictingRepo(
            f"{clause[0].upper()}{clause[1:]}, but commit {commit} is only in {names}.",
            "correct the one that's wrong: "
            + _kinds([*evidence, _Evidence("commit", "", chosen.repo)]),
        )


_KIND_WORDS: dict[How, str] = {
    "given": "the repo the work names",
    "prompt": "the prompt's Repo: line",
    "worktree": "the folder the work runs in",
    "commit": "the commit",
    "default": "",
}


def _kinds(evidence: list[_Evidence]) -> str:
    return _listed([_KIND_WORDS[each.how] for each in evidence], "or")


def _listed(words: list[str], last: str = "and") -> str:
    """shop, infra and fork."""
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} {last} {words[-1]}"
