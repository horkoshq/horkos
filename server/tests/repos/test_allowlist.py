"""The read-only runner's allowlist and environment: what git may be asked, and how it runs."""

from pathlib import Path

import pytest

from horkos.repos import GitNotAllowed
from horkos.repos.allowlist import allowed, git_environment
from horkos.repos.git import run_git

ALLOWED = [
    ("rev-parse", "--show-toplevel"),
    ("rev-parse", "--verify", "--quiet", "--end-of-options", "abc1234^{commit}"),
    ("for-each-ref", "--format=%(refname)", "refs/remotes/"),
    ("symbolic-ref", "--quiet", "refs/remotes/origin/HEAD"),
    ("symbolic-ref", "--quiet", "--short", "HEAD"),
    ("remote", "get-url", "origin"),
    ("cat-file", "-e", "abc1234"),
    ("config", "--get", "remote.origin.url"),
]
REFUSED = [
    ("fetch", "origin"),
    ("ls-remote", "origin"),
    ("push", "origin", "main"),
    ("pull",),
    ("status",),
    ("gc",),
    ("checkout", "main"),
    ("symbolic-ref", "HEAD", "refs/heads/evil"),
    ("symbolic-ref", "-d", "refs/remotes/origin/HEAD"),
    ("symbolic-ref", "--delete", "HEAD"),
    ("remote", "add", "x", "https://example.org/x.git"),
    ("remote", "set-head", "origin", "--auto"),
    ("remote", "get-url", "origin", "upstream"),
    ("cat-file", "-p", "HEAD"),
    ("cat-file", "-e", "--batch"),
    ("config", "--add", "safe.directory", "*"),
    ("config", "--get", "--add"),
    ("config", "safe.directory", "*"),
    ("-c", "core.fsmonitor=x", "rev-parse"),
    (),
]


@pytest.mark.parametrize("args", ALLOWED, ids=" ".join)
def test_the_allowlist_takes_its_read_only_commands(args: tuple[str, ...]) -> None:
    """Each command horkos.repos needs is in the allowlist."""
    assert allowed(args)


@pytest.mark.parametrize("args", REFUSED, ids=lambda args: " ".join(args) or "nothing")
def test_the_allowlist_refuses_every_other_command(args: tuple[str, ...], tmp_path: Path) -> None:
    """Anything that could write, prompt, fetch or run a program is refused before git runs."""
    assert not allowed(args)
    with pytest.raises(GitNotAllowed, match="isn't in the read-only allowlist"):
        run_git(tmp_path, *args, shown="~/x")


def test_the_environment_forces_no_prompt_no_lock_no_lazy_fetch_and_plain_messages() -> None:
    """GIT_TERMINAL_PROMPT, GIT_OPTIONAL_LOCKS and the rest win over the user's own values."""
    env = git_environment({"GIT_TERMINAL_PROMPT": "1", "LC_ALL": "fr_FR.UTF-8", "PATH": "/bin"})
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GIT_OPTIONAL_LOCKS"] == "0"
    assert env["GIT_NO_LAZY_FETCH"] == "1"
    assert (env["LC_ALL"], env["LANG"], env["GIT_PAGER"], env["PAGER"]) == ("C", "C", "cat", "cat")
    assert env["PATH"] == "/bin"
