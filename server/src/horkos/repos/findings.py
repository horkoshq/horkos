"""Finding, one check's result, and Collected, what the checks on one repo find as they go."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from horkos.repos.git import run_git
from horkos.repos.location import Location
from horkos.repos.registry import Repo, RepoRegistry

type Status = Literal["ok", "warning", "problem"]
type BranchSource = Literal["config", "remote default"]


@dataclass(frozen=True, slots=True)
class Finding:
    """One check's result. `check` is its stable name, such as remote or push-branch."""

    check: str
    status: Status
    message: str = ""
    fix: str = ""
    short: str = ""
    """A few words for the status column of horkos repos, such as origin/main not fetched."""


@dataclass
class Collected:
    """What the checks find, as they go."""

    repo: Repo
    registry: RepoRegistry
    findings: list[Finding] = field(default_factory=list[Finding])
    location: Location | None = None
    top: Path | None = None
    remote_url: str | None = None
    push_branch: str | None = None
    push_branch_source: BranchSource | None = None

    def ok(self, check: str) -> bool:
        self.findings.append(Finding(check, "ok"))
        return True

    def warn(self, check: str, short: str, message: str, fix: str) -> bool:
        self.findings.append(Finding(check, "warning", message, fix, short))
        return True

    def stop(self, check: str, short: str, message: str, fix: str) -> bool:
        self.findings.append(Finding(check, "problem", message, fix, short))
        return False

    def git(self, *args: str) -> tuple[int, str]:
        result = run_git(self.repo.path, *args, shown=self.repo.shown)
        return result.code, result.line
