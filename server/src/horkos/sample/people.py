"""The made-up people of Acme Platform, and the identity each git step is written with.

Two authors write the whole history: Dana Reyes and Sam Okafor. Both are made up, and their
emails are on `acme.example`: `.example` is reserved for documentation by RFC 2606, so it never
reaches anyone. Every step names the person who does it, and git gets their name, email and the
clock's date through the GIT_AUTHOR_* and GIT_COMMITTER_* variables, so neither the machine's
user.name nor its user.email can reach a commit. Source, checked 12 Dec 2026: git(1),
"Git Commits", https://git-scm.com/docs/git#_git_commits
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Person:
    """Someone who writes or rewrites commits in the sample repo."""

    name: str
    email: str


DANA = Person("Dana Reyes", "dana@acme.example")
"""Acme's platform lead: the first commit, the tag, the infrastructure and the data model."""

SAM = Person("Sam Okafor", "sam@acme.example")
"""Acme's API developer, and the one who signs commits with the test key."""


def identity(person: Person, date: str) -> dict[str, str]:
    """The variables that make `person` the author and committer of a step, at `date`.

    A rebase, amend or cherry-pick keeps each commit's original author and date, as git does
    whatever these say, and takes the committer from them.
    """
    return {
        "GIT_AUTHOR_NAME": person.name,
        "GIT_AUTHOR_EMAIL": person.email,
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_NAME": person.name,
        "GIT_COMMITTER_EMAIL": person.email,
        "GIT_COMMITTER_DATE": date,
    }
