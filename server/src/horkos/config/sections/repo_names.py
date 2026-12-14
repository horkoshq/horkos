"""The name types a repos entry holds: a GitHub owner/name, a remote and a branch, each checked
by git's and GitHub's rules in horkos.config.refnames, with its JSON Schema pattern beside it."""

from collections.abc import Callable
from typing import Annotated, LiteralString

from pydantic import AfterValidator, Field
from pydantic_core import PydanticCustomError

from horkos.config.refnames import (
    BRANCH_PATTERN,
    GITHUB_PATTERN,
    REMOTE_PATTERN,
    branch_problem,
    github_problem,
    remote_problem,
)


def _rule(
    kind: LiteralString, what: str, problem: Callable[[str], str | None], example: str
) -> object:
    def check(value: str) -> str:
        reason = problem(value)
        if reason is not None:
            raise PydanticCustomError(
                kind,
                "{value} isn't a valid {what}: {reason}. Write one such as {example}.",
                {"value": value, "what": what, "reason": reason, "example": example},
            )
        return value

    return AfterValidator(check)


GitHubSlug = Annotated[
    str,
    _rule("github_slug", "GitHub owner/name", github_problem, "acme/commerce"),
    Field(
        json_schema_extra={
            "pattern": GITHUB_PATTERN,
            "patternErrorMessage": "owner/name, such as acme/commerce: the owner up to 39 "
            "letters, digits and single hyphens, the name up to 100 letters, digits, ., - and "
            "_, with no .git.",
        }
    ),
]
"""A repository on GitHub, as owner/name, such as acme/commerce."""

RemoteName = Annotated[
    str,
    _rule("remote_name", "remote name", remote_problem, "origin or upstream"),
    Field(
        json_schema_extra={
            "pattern": REMOTE_PATTERN,
            "patternErrorMessage": "A remote name git takes, such as origin or upstream.",
        }
    ),
]
"""A git remote's name, such as origin, by the rules git remote add uses."""

BranchName = Annotated[
    str,
    _rule("branch_name", "branch name", branch_problem, "main or release/2.1"),
    Field(
        json_schema_extra={
            "pattern": BRANCH_PATTERN,
            "patternErrorMessage": "A branch name git takes, such as main or release/2.1: no "
            "spaces, no ~ ^ : ? * [ or backslash, no .., not starting with - or ending with .",
        }
    ),
]
"""A branch name, such as main, by the rules of git check-ref-format --branch."""
