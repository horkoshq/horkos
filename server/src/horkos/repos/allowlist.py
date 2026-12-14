"""The read-only runner's rules: the commands it may run, the options every command gets, and
the environment git runs with. horkos.repos.git's docstring says why each is there."""

import os
from collections.abc import Mapping

from horkos.secrets import child_environment

REPOSITORY_VARIABLES = (
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
    "GIT_OBJECT_DIRECTORY", "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE",
    "GIT_GRAFT_FILE", "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE",
    "GIT_PREFIX", "GIT_SHALLOW_FILE", "GIT_COMMON_DIR",
)  # fmt: skip
"""What git rev-parse --local-env-vars prints in git 2.56: each points git at a repository."""

FORCED = {
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_NO_LAZY_FETCH": "1",
    "GIT_PAGER": "cat",
    "PAGER": "cat",
    "LC_ALL": "C",
    "LANG": "C",
}
"""Set for every command, over the user's own values."""

FIXED_OPTIONS = ("--no-pager", "-c", "core.fsmonitor=false")


def _one_name(args: tuple[str, ...], options: set[str]) -> bool:
    """One name after any of `options`, and no other option."""
    names = [arg for arg in args if not arg.startswith("-")]
    return len(names) == 1 and {arg for arg in args if arg.startswith("-")} <= options


def allowed(args: tuple[str, ...]) -> bool:
    """Whether `args`, the words after git, are a command in the allowlist."""
    match args:
        case ("rev-parse", *_) | ("for-each-ref", *_):
            return True
        case ("symbolic-ref", *rest):  # Two names would write it; -d would delete it.
            return _one_name(tuple(rest), {"--quiet", "-q", "--short"})
        case ("remote", "get-url", *rest):
            return _one_name(tuple(rest), {"--push", "--all"})
        case ("cat-file", "-e", name) | ("config", "--get", name):
            return not name.startswith("-")
        case _:
            return False


def without_repository_variables(environ: Mapping[str, str]) -> dict[str, str]:
    """`environ` without REPOSITORY_VARIABLES."""
    return {name: value for name, value in environ.items() if name not in REPOSITORY_VARIABLES}


def git_environment(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment git reads with: `base`, the current one by default, without secrets or
    the repository variables, with FORCED over it. run_git builds the same."""
    source = os.environ if base is None else base
    return child_environment(FORCED, base=without_repository_variables(source))
