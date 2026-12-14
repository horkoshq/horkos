"""inspect: what one repo entry points at, checked read-only and offline, as RepoFacts.

Each check in horkos.repos.checks gives a Finding with a status, ok, warning or problem, and a
message and a fix when it isn't ok. inspect_all inspects every repo, then finds entries that are
the same repository twice: two whose common dirs are one folder, through a link, another
spelling, another case, or a worktree. horkos repos check, GET /api/repos and the server's
start-up use it. From P1.8, agents won't start in a repo with a problem.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from horkos.json_data import JsonData
from horkos.repos.checks import CHECKS, BranchSource, Collected, Finding, Status
from horkos.repos.errors import GitReadError
from horkos.repos.git import run_git
from horkos.repos.location import same_folder
from horkos.repos.registry import Repo, RepoRegistry

_ORDER: dict[Status, int] = {"ok": 0, "warning": 1, "problem": 2}


@dataclass(frozen=True, slots=True)
class RepoFacts:
    """Everything inspect read about one repo, and every check's finding."""

    repo: Repo
    findings: tuple[Finding, ...]
    top: Path | None
    common_dir: Path | None
    remote_url: str | None
    """The remote's URL, with any credentials taken out."""
    push_branch: str | None
    """The branch work is pushed to: push_branch, or the remote's default as recorded."""
    push_branch_source: BranchSource | None
    current_branch: str | None
    """The branch checked out now, for information only; None when HEAD is detached."""

    @property
    def status(self) -> Status:
        """The worst finding's status."""
        worst: Status = "ok"
        for each in self.findings:
            if _ORDER[each.status] > _ORDER[worst]:
                worst = each.status
        return worst

    @property
    def problems(self) -> tuple[Finding, ...]:
        return tuple(each for each in self.findings if each.status == "problem")

    @property
    def warnings(self) -> tuple[Finding, ...]:
        return tuple(each for each in self.findings if each.status == "warning")

    def describe(self) -> dict[str, JsonData]:
        """The repo as plain data, with every check's status."""
        repo = self.repo
        return {
            "id": repo.id,
            "path": repo.shown,
            "github": repo.github,
            "remote": repo.remote,
            "remote_url": self.remote_url,
            "push_branch": {"name": self.push_branch, "source": self.push_branch_source},
            "review": repo.review,
            "default": repo.is_default,
            "present": repo.path.is_dir(),
            "current_branch": self.current_branch,
            "status": self.status,
            "checks": [_finding_data(each) for each in self.findings],
        }


def _finding_data(finding: Finding) -> dict[str, JsonData]:
    return {"check": finding.check, "status": finding.status, "message": finding.message,
            "fix": finding.fix}  # fmt: skip


def inspect(repo: Repo, registry: RepoRegistry) -> RepoFacts:
    """Run every check on `repo`, stopping at the first that leaves the rest nothing to read."""
    found = Collected(repo, registry)
    try:
        for check in CHECKS:
            if not check(found):
                break
        current = _current_branch(repo) if found.location is not None else None
    except GitReadError as error:
        found.findings.append(Finding("git", "problem", error.what, error.fix + ".", "can't read"))
        current = None
    location = found.location
    return RepoFacts(
        repo=repo,
        findings=tuple(found.findings),
        top=found.top,
        common_dir=location.common_dir if location is not None else None,
        remote_url=found.remote_url,
        push_branch=found.push_branch,
        push_branch_source=found.push_branch_source,
        current_branch=current,
    )


def _current_branch(repo: Repo) -> str | None:
    result = run_git(repo.path, "symbolic-ref", "--quiet", "--short", "HEAD", shown=repo.shown)
    return result.line or None if result.ok else None


def inspect_all(registry: RepoRegistry) -> list[RepoFacts]:
    """inspect each repo, in order, then add a problem to each entry that is a repository an
    entry before it already names."""
    facts = [inspect(repo, registry) for repo in registry]
    return [_same_as_before(each, facts[:index], registry) for index, each in enumerate(facts)]


def _same_as_before(
    facts: RepoFacts, before: Sequence[RepoFacts], registry: RepoRegistry
) -> RepoFacts:
    if facts.common_dir is None:
        return facts
    for earlier in before:
        if earlier.common_dir is not None and same_folder(earlier.common_dir, facts.common_dir):
            clone = earlier.top or earlier.repo.path
            finding = Finding(
                "same-repository",
                "problem",
                f"{earlier.repo.id} and {facts.repo.id} are the same repository: "
                f"{registry.shown(clone)}.",
                f"list it once: remove {facts.repo.id} with horkos repos remove {facts.repo.id}.",
                f"same as {earlier.repo.id}",
            )
            return replace(facts, findings=(*facts.findings, finding))
    return facts
