"""The rules git and GitHub set for the names horkos.yaml's repos hold: branch names, remote
names and GitHub's owner/name. Pure functions with no I/O, so the config models can check them.

Each returns None for a valid name, or the reason it isn't, in words for the user. The tests
compare the branch and remote rules with real git on a table of names.

Sources, checked 14 Dec 2026 against git 2.56:
- git-check-ref-format(1), the ten rules for a ref name, and --branch, which also refuses a
  name that starts with a dash. https://git-scm.com/docs/git-check-ref-format
  git 2.56 also refuses HEAD as a branch name (git check-ref-format --branch HEAD fails).
- remote.c, valid_remote_name: a remote's name is valid when refs/remotes/<name>/test is a
  valid ref. https://github.com/git/git/blob/master/remote.c
- GitHub: a repository's name is at most 100 characters, "ASCII letters, digits, and the
  characters ., - and _". https://docs.github.com/en/repositories/creating-and-managing-
  repositories/creating-a-new-repository. An owner's name, a user's or an organization's, is at
  most 39 characters of letters, digits and single hyphens, and doesn't start or end with a
  hyphen. https://docs.github.com/en/enterprise-cloud@latest/admin/managing-iam/iam-
  configuration-reference/username-considerations-for-external-authentication
"""

import re

_FORBIDDEN = re.compile(r"[\x00-\x20\x7f~^:?*\[\\]")
"""Rules 4, 5 and 10: control characters, space, ~ ^ : ? * [ and backslash."""


def ref_problem(ref: str) -> str | None:
    """Why `ref`, a full ref name such as refs/heads/main, breaks git check-ref-format's rules.
    Rule 9, a ref of @ alone, can't apply: every ref here starts with refs/."""
    found = _FORBIDDEN.search(ref)
    if found is not None:
        character = found.group()
        if character == " ":
            return "it holds a space"
        return (
            f"it holds {character}" if character.isprintable() else "it holds a control character"
        )
    if ".." in ref:
        return "it holds two dots in a row"
    if "@{" in ref:
        return "it holds @{"
    if ref.endswith("."):
        return "it ends with a dot"
    for part in ref.split("/"):
        if not part:
            return "it starts or ends with /, or holds //"
        if part.startswith("."):
            return "a part between slashes starts with a dot"
        if part.endswith(".lock"):
            return "a part between slashes ends in .lock"
    return None


def branch_problem(name: str) -> str | None:
    """Why `name` isn't a valid branch name, as git check-ref-format --branch decides."""
    if not name:
        return "it is empty"
    if name.startswith("-"):
        return "it starts with -"
    if name == "HEAD":
        return "HEAD is git's name for the current commit"
    return ref_problem(f"refs/heads/{name}")


def remote_problem(name: str) -> str | None:
    """Why `name` isn't a valid remote name, as git remote add decides. A name starting with a
    dash is refused too, since a git command would read it as an option."""
    if not name:
        return "it is empty"
    if name.startswith("-"):
        return "it starts with -"
    return ref_problem(f"refs/remotes/{name}/test")


OWNER_SHAPE = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
NAME_SHAPE = re.compile(r"[A-Za-z0-9._-]+")


def github_problem(slug: str) -> str | None:
    """Why `slug` isn't a GitHub owner/name, such as acme/commerce."""
    owner, slash, name = slug.partition("/")
    if not slash or "/" in name:
        return "write it as owner/name, with one slash"
    if not 1 <= len(owner) <= 39 or OWNER_SHAPE.fullmatch(owner) is None:
        return (
            "the owner is 1 to 39 letters, digits and single hyphens, not starting or ending "
            "with a hyphen"
        )
    if not 1 <= len(name) <= 100 or NAME_SHAPE.fullmatch(name) is None:
        return "the name is 1 to 100 ASCII letters, digits, ., - and _"
    if name in {".", ".."}:
        return "the name can't be . or .."
    if name.lower().endswith(".git"):
        return "leave .git off the name"
    return None


GITHUB_PATTERN = (
    r"^(?=[^/]{1,39}/)[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*/"
    r"(?!\.{1,2}$)(?![\s\S]*\.[gG][iI][tT]$)[A-Za-z0-9._-]{1,100}$"
)
"""github_problem's rules as one JSON Schema pattern, for editors."""

BRANCH_PATTERN = (
    r"^(?!-)(?!HEAD$)(?![\s\S]*(?:\.\.|@\{|//))(?!/)(?![\s\S]*[/.]$)"
    r"(?![\s\S]*(?:^|/)\.)(?![\s\S]*\.lock(?:/|$))[^\x00-\x20\x7f~^:?*\[\\]+$"
)
"""branch_problem's rules as one JSON Schema pattern, for editors."""

REMOTE_PATTERN = (
    r"^(?!-)(?![\s\S]*(?:\.\.|@\{|//))(?!/)(?![\s\S]*/$)"
    r"(?![\s\S]*(?:^|/)\.)(?![\s\S]*\.lock(?:/|$))[^\x00-\x20\x7f~^:?*\[\\]+$"
)
"""remote_problem's rules as one JSON Schema pattern, for editors. A remote may end with a dot,
since refs/remotes/<name>/test doesn't."""
