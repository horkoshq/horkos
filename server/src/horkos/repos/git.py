"""The read-only git runner: the only way horkos.repos runs git, on your own repositories.

Reading your repositories differs from building the sample repo (horkos.sample.git): your
config matters, such as safe.directory, includeIf and the remote URLs, so the user's global and
system config are read. What could write, prompt, lock, reach the network or run a program is
forced off instead:

- Only the shapes in ALLOWED run: rev-parse, symbolic-ref reading one ref, remote get-url,
  for-each-ref, cat-file -e and config --get. Anything else raises GitNotAllowed, a bug. That
  list is the guarantee that this package never writes to a repository or touches the network:
  never fetch, ls-remote, push or status.
- -c core.fsmonitor=false, so a repository's config can't make git run its fsmonitor hook.
  None of these commands refreshes the index, which is when git runs it; the flag makes sure.
  git 2.35.1 and older read false as a hook's name, but run no hook for these commands either.
- GIT_TERMINAL_PROMPT=0: never ask for a password. GIT_OPTIONAL_LOCKS=0: never take the index
  lock. GIT_NO_LAZY_FETCH=1: a partial clone never fetches a missing object to answer. LC_ALL=C
  and LANG=C: messages in English, to recognise them. --no-pager, GIT_PAGER=cat and PAGER=cat.
- The rest of your environment is passed on, without HORKOS_SECRET_* (child_environment) and
  without the variables that point git at another repository, such as GIT_DIR: a git hook that
  runs Horkos would otherwise redirect every command.
- No shell: arguments are a list, and a commit from outside, such as a SHA in a prompt, is
  refused unless it is 7 to 40 hex digits, so it can't be read as an option.
- 10 seconds a call at most, then a GitReadError naming the repository and the command.
- "detected dubious ownership" becomes DubiousOwnership, with the safe.directory fix for you
  to run. Horkos never changes safe.directory itself.

Sources, checked 14 Dec 2026 against git 2.56 and its manual pages:
- git(1): GIT_TERMINAL_PROMPT, GIT_OPTIONAL_LOCKS, GIT_NO_LAZY_FETCH, GIT_PAGER, GIT_DIR and the
  others, -c and --no-pager. https://git-scm.com/docs/git#_environment_variables
- git rev-parse --local-env-vars lists the variables that point git at a repository.
- git-config(1): core.fsmonitor ("the pathname of the fsmonitor hook command") and
  safe.directory. https://git-scm.com/docs/git-config
- setup.c: "detected dubious ownership in repository at '%s'", through die(), exit code 128.
  https://github.com/git/git/blob/master/setup.c
"""

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from horkos.git_tool import GitToolError, find_git
from horkos.repos.allowlist import FIXED_OPTIONS, FORCED, allowed, without_repository_variables
from horkos.repos.errors import DubiousOwnership, GitNotAllowed, GitReadError, RepoError
from horkos.secrets import child_environment

TIMEOUT_SECONDS = 10
DUBIOUS = "detected dubious ownership in repository"

_SHA = re.compile(r"[0-9a-fA-F]{7,40}")


@dataclass(frozen=True, slots=True)
class GitResult:
    """What a git command printed, and its exit code."""

    code: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.code == 0

    @property
    def line(self) -> str:
        """The first line of standard output, without its line break."""
        return self.stdout.splitlines()[0] if self.stdout else ""


def run_git(folder: Path, *args: str, shown: str) -> GitResult:
    """Run `git <args>` in `folder`, read-only, as the module docstring says. `shown` is the
    repository as messages name it, such as ~/src/acme. Raises GitReadError when git is missing,
    the folder can't be entered, the command takes too long, or the repository belongs to
    another user (DubiousOwnership)."""
    if not allowed(args):
        raise GitNotAllowed(f"git {' '.join(args)} isn't in the read-only allowlist")
    try:
        program = find_git()
    except GitToolError as error:
        raise GitReadError(f"Can't read {shown}: {error.what}.", error.fix[0]) from error
    command = f"git {' '.join(args)}"
    try:
        result = subprocess.run(  # noqa: S603  A list of arguments, no shell.
            [program, *FIXED_OPTIONS, *args],
            cwd=folder,
            env=child_environment(FORCED, base=without_repository_variables(os.environ)),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise GitReadError(
            f"{command} took more than {TIMEOUT_SECONDS} seconds in {shown}, so Horkos stopped it.",
            "check that the folder is on a disk that answers, then run horkos repos check again",
        ) from error
    except OSError as error:
        raise GitReadError(
            f"Can't run git in {shown}: {error.strerror or error}.",
            "check that the folder exists and that you can open it",
        ) from error
    if DUBIOUS in result.stderr:
        raise DubiousOwnership(shown)
    return GitResult(result.returncode, result.stdout, result.stderr)


class BadCommit(RepoError):  # noqa: N818 (named for what happened)
    """A commit from outside that isn't 7 to 40 hex digits."""

    code = "repos.bad-commit"


def check_sha(value: str) -> str:
    """`value` in lowercase, when it's 7 to 40 hex digits. Anything else, such as -x or HEAD,
    raises BadCommit: a commit from a prompt never reaches git as an option or a ref name."""
    if value.startswith("-") or _SHA.fullmatch(value) is None:
        raise BadCommit(
            f"{value[:60]!r} isn't a commit Horkos looks up: it takes 7 to 40 hex digits.",
            "give the commit's SHA, such as 4f2a9c1",
        )
    return value.lower()
