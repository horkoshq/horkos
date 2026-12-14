"""The repos section: every repository the room works in, and the rules across its entries.

The first entry is the default repo: work with no other evidence of its repo goes there. There is
no default: true flag, so there can never be two. horkos.repos reads these entries; it, not this
module, looks at the disk.
"""

from typing import Annotated, Literal, LiteralString

from pydantic import AfterValidator, Field
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel
from horkos.config.sections.repo_names import BranchName, GitHubSlug, RemoteName
from horkos.config.types import Identifier, LocalPath

ReviewMode = Literal["by-hash", "plain"]
"""How strictly the room binds reviews to code: by-hash or plain."""


class RepoEntry(ConfigModel):
    """One repository the room works in: what it's called, where your clone is, where finished
    work is pushed, and how strictly its work is reviewed."""

    id: Identifier = Field(examples=["shop"])
    """The repository's name in the room: agents write it, units record it and prompts name it,
    as in Repo: shop. Lowercase words joined by hyphens, like an agent's id. Keep it once work
    uses it: work recorded under the old id no longer finds its repo after a rename."""

    path: LocalPath = Field(examples=["~/src/acme-commerce"])
    """The top folder of your clone, the one that holds .git. It's read from the folder that
    holds horkos.yaml, and ~ means your home folder. It must be the top of a working tree: not a
    folder inside one, and not a bare repository. horkos repos check says when it isn't."""

    github: GitHubSlug | None = Field(default=None, examples=["acme/commerce"])
    """The repository on GitHub, as owner/name. Optional for now: watching pushes and checks
    (P3.4) needs it. horkos repos check warns when it doesn't match the remote's URL."""

    remote: RemoteName = Field(default="origin", examples=["upstream"])
    """The remote that finished work is pushed to and read from. Set it for a fork or a mirror
    whose remote has another name, such as upstream. When it's wrong, horkos repos check names
    the remotes the clone has."""

    push_branch: BranchName | None = Field(default=None, examples=["main", "develop"])
    """The branch a push lands on after your GO, and the base new work starts from:
    <remote>/<push_branch>. When it's unset, Horkos uses the remote's default branch, as your
    clone recorded it in refs/remotes/<remote>/HEAD. Set it when you land on another branch,
    such as develop. horkos repos check says when the clone hasn't recorded a default, or
    hasn't fetched the branch."""

    review: ReviewMode = Field(default="by-hash", examples=["plain"])
    """How strictly the room binds reviews to code here. Both modes need a review and your GO.
    by-hash binds a verdict to the change's fingerprints, so it survives a rebase that doesn't
    change the change, and adds the conformance matrix and sensitive paths: use it for anything
    that ships. plain binds it to the commit's SHA alone: use it for small repos with no
    fingerprint tooling, such as dotfiles or notes."""


_UNIQUE: tuple[tuple[str, LiteralString, str], ...] = (
    ("id", "duplicate_repo_id", "Give each repo its own id."),
    ("path", "duplicate_repo_path", "List each clone once."),
    ("github", "duplicate_github", "GitHub reads names in any case, so list each repository once."),
)
"""Each field listed once across the entries: its key, its error type, and the fix. Paths are
compared as written: horkos repos check finds one clone named two ways."""


def _check_unique(repos: tuple[RepoEntry, ...]) -> None:
    for key, kind, fix in _UNIQUE:
        seen: dict[str, int] = {}
        for index, repo in enumerate(repos):
            value: str | None = getattr(repo, key)
            if value is None:
                continue
            folded = value.lower() if key == "github" else value
            if folded in seen:
                raise PydanticCustomError(
                    kind,
                    "repos[{first}] and repos[{second}] have the same {key}, {value}. {fix}",
                    {
                        "first": seen[folded],
                        "second": index,
                        "key": key,
                        "value": value,
                        "fix": fix,
                        "key_path": f"repos[{index}].{key}",
                    },
                )
            seen[folded] = index


def _check_repos(repos: tuple[RepoEntry, ...]) -> tuple[RepoEntry, ...]:
    """At least one repo, and each id, path and GitHub repository listed once."""
    if not repos:
        raise PydanticCustomError(
            "no_repos", "Add at least one repository under repos, with its id and path."
        )
    _check_unique(repos)
    return repos


Repos = Annotated[
    tuple[RepoEntry, ...],
    AfterValidator(_check_repos),
    Field(json_schema_extra={"minItems": 1}),
]
"""The repositories the room works in: at least one. The first is the default repo."""
