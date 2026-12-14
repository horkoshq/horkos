"""The errors horkos.repos raises, each with what happened, the fix and its catalogue code.

The resolve errors are never a quiet fallback: an id or a Repo: line that names no repo is
UnknownRepo, a commit in several repos with nothing to choose between them is AmbiguousRepo,
and two pieces of evidence that name different repos are ConflictingRepo, naming both.
"""


class RepoError(Exception):
    """Something about a repo that Horkos won't guess at. `fix` says what to do."""

    code = "repos.failed"

    def __init__(self, what: str, fix: str) -> None:
        super().__init__(what)
        self.what = what
        self.fix = fix


class UnknownRepo(RepoError):  # noqa: N818 (named for what happened)
    """A repo id, or a prompt's Repo: line, that names no repo in horkos.yaml."""

    code = "repos.unknown"


class AmbiguousRepo(RepoError):  # noqa: N818 (named for what happened)
    """A commit found in several repos, such as a fork and its upstream, and nothing else to
    choose between them."""

    code = "repos.ambiguous"


class ConflictingRepo(RepoError):  # noqa: N818 (named for what happened)
    """Two pieces of evidence about a piece of work's repo name different repos."""

    code = "repos.conflicting"


class GitReadError(RepoError):
    """git couldn't read a repository: it took too long, refused another user's repository, or
    isn't installed."""

    code = "repos.git-failed"


class DubiousOwnership(GitReadError):  # noqa: N818 (named for what happened)
    """git refuses to read a repository that belongs to another user. Horkos never adds the
    safe.directory setting that allows it: the user decides."""

    code = "repos.dubious-ownership"

    def __init__(self, path: str) -> None:
        super().__init__(
            f"Git refuses to read {path} because it belongs to another user.",
            f"if you trust it, run git config --global --add safe.directory {path}",
        )
        self.path = path


class GitNotAllowed(AssertionError):  # noqa: N818 (named for what happened)
    """A bug: code asked the read-only runner for a git command outside its allowlist."""

    code = "internal.unexpected"
