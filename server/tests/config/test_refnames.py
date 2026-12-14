"""The git and GitHub name rules in horkos.config.refnames: each pure rule agrees with real git
on a table of names, and each JSON Schema pattern agrees with its pure rule."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from horkos.config import branch_problem, build_schema, github_problem, remote_problem
from horkos.secrets import child_environment


def _pattern(key: str) -> str:
    """The pattern the published JSON Schema gives repos[].<key>: what editors check."""
    entry = build_schema()["$defs"]["RepoEntry"]["properties"][key]
    shape = entry["anyOf"][0] if "anyOf" in entry else entry
    return str(shape["pattern"])


BRANCH_PATTERN = _pattern("push_branch")
REMOTE_PATTERN = _pattern("remote")
GITHUB_PATTERN = _pattern("github")

NAMES = [
    "main",
    "dev",
    "develop",
    "feature/x",
    "release/2.1",
    "release-1.2",
    "a/b/c",
    "-x",
    "HEAD",
    "head",
    "HEAD/x",
    "x/HEAD",
    "@",
    "a@b",
    "a@",
    "a@{b",
    "a..b",
    "..",
    ".",
    "a/.b",
    ".a",
    "a/./b",
    "a.",
    "a/",
    "/a",
    "a//b",
    "a.lock",
    "a/b.lock",
    "x.lock/y",
    "a.lock.b",
    "a/-b",
    "a b",
    "a~b",
    "a^b",
    "a:b",
    "a?b",
    "a*b",
    "a[b",
    "a]b",
    "{a}",
    "a\\b",
    "a\tb",
    "a\x7fb",
    "a\x01b",
    "refs/heads/x",
    "é",
    "café/日本",
    "origin",
    "up.stream",
]
"""Branch and remote names that cover each rule of git check-ref-format, good and bad."""

ON_WINDOWS = sys.platform == "win32"
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git isn't installed")


def real_git(names: list[str]) -> list[str]:
    """`names`, without those Windows can't pass as an argument: control characters."""
    if not ON_WINDOWS:
        return names
    return [name for name in names if not any(ord(char) < 32 or ord(char) == 127 for char in name)]


def git_env(home: Path) -> dict[str, str]:
    return child_environment({"GIT_CONFIG_NOSYSTEM": "1", "HOME": str(home)})


def run_git(folder: Path, *args: str) -> int:
    git = shutil.which("git")
    assert git is not None
    return subprocess.run(  # noqa: S603  A list of arguments, no shell.
        [git, *args], cwd=folder, env=git_env(folder), capture_output=True, check=False
    ).returncode


@needs_git
@pytest.mark.parametrize("name", real_git(NAMES))
def test_branch_rule_matches_git_check_ref_format(name: str, tmp_path: Path) -> None:
    """branch_problem accepts exactly the names git check-ref-format --branch accepts."""
    accepted = run_git(tmp_path, "check-ref-format", "--branch", name) == 0
    assert (branch_problem(name) is None) == accepted


@pytest.fixture(scope="module")
def remote_repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("remotes")
    assert run_git(folder, "init", "-q") == 0
    return folder


@needs_git
@pytest.mark.parametrize("name", real_git([name for name in NAMES if not name.startswith("-")]))
def test_remote_rule_matches_git_remote_add(name: str, remote_repo: Path) -> None:
    """remote_problem accepts exactly the names git remote add accepts."""
    accepted = run_git(remote_repo, "remote", "add", name, "https://example.invalid/r.git") == 0
    if accepted:
        run_git(remote_repo, "remote", "remove", name)
    assert (remote_problem(name) is None) == accepted


def test_a_remote_starting_with_a_dash_is_refused_on_purpose() -> None:
    """A remote named -x is refused although git's refname rules allow it: every git command
    Horkos runs would read it as an option."""
    assert remote_problem("-x") == "it starts with -"
    assert remote_problem("") == "it is empty"


@pytest.mark.parametrize("name", NAMES)
def test_branch_pattern_agrees_with_the_rule(name: str) -> None:
    """The schema's branch pattern accepts what branch_problem accepts, so editors agree."""
    assert (re.search(BRANCH_PATTERN, name) is not None) == (branch_problem(name) is None)


@pytest.mark.parametrize("name", NAMES)
def test_remote_pattern_agrees_with_the_rule(name: str) -> None:
    """The schema's remote pattern accepts what remote_problem accepts."""
    assert (re.search(REMOTE_PATTERN, name) is not None) == (remote_problem(name) is None)


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("", "it is empty"),
        ("-dev", "it starts with -"),
        ("HEAD", "HEAD is git's name for the current commit"),
        ("a b", "it holds a space"),
        ("a~b", "it holds ~"),
        ("a\tb", "it holds a control character"),
        ("a..b", "it holds two dots in a row"),
        ("a@{1}", "it holds @{"),
        ("dev.", "it ends with a dot"),
        ("a//b", "it starts or ends with /, or holds //"),
        ("a/.b", "a part between slashes starts with a dot"),
        ("dev.lock", "a part between slashes ends in .lock"),
    ],
)
def test_each_branch_rule_says_why(name: str, reason: str) -> None:
    """Each broken rule gives its own reason, which the config's message quotes."""
    assert branch_problem(name) == reason


def test_at_alone_is_a_branch_name() -> None:
    """Rule 9 refuses a ref that is @ alone, but a branch @ is refs/heads/@, so git takes it."""
    assert branch_problem("@") is None


GITHUB = [
    ("acme/commerce", None),
    ("Acme-Labs/acme_web.site", None),
    ("a" * 39 + "/x", None),
    ("acme/" + "x" * 100, None),
    ("a1/b", None),
    ("acme/.github", None),
    ("acme", "write it as owner/name, with one slash"),
    ("acme/web/site", "write it as owner/name, with one slash"),
    ("https://github.com/acme/web", "write it as owner/name, with one slash"),
    ("/web", "the owner is 1 to 39"),
    ("a" * 40 + "/x", "the owner is 1 to 39"),
    ("-acme/web", "the owner is 1 to 39"),
    ("acme-/web", "the owner is 1 to 39"),
    ("ac--me/web", "the owner is 1 to 39"),
    ("acme_labs/web", "the owner is 1 to 39"),
    ("acme/", "the name is 1 to 100"),
    ("acme/" + "x" * 101, "the name is 1 to 100"),
    ("acme/my web", "the name is 1 to 100"),
    ("acme/café", "the name is 1 to 100"),
    ("acme/.", "the name can't be . or .."),
    ("acme/..", "the name can't be . or .."),
    ("acme/web.git", "leave .git off the name"),
    ("acme/web.GIT", "leave .git off the name"),
]
"""GitHub owner/name values and the start of the reason each is refused, or None."""


@pytest.mark.parametrize(("slug", "reason"), GITHUB)
def test_github_names_follow_githubs_rules(slug: str, reason: str | None) -> None:
    """An owner is 1 to 39 letters, digits and single hyphens; a name 1 to 100 ASCII letters,
    digits, ., - and _, not . or .., with no .git; one slash between them."""
    found = github_problem(slug)
    if reason is None:
        assert found is None
    else:
        assert found is not None
        assert found.startswith(reason)


@pytest.mark.parametrize(("slug", "reason"), GITHUB)
def test_github_pattern_agrees_with_the_rule(slug: str, reason: str | None) -> None:
    """The schema's github pattern accepts what github_problem accepts."""
    assert (re.search(GITHUB_PATTERN, slug) is not None) == (reason is None)


def test_the_patterns_use_no_python_only_syntax() -> None:
    """The patterns go into the JSON Schema, which editors read as ECMA-262: no named groups,
    inline flags, possessive quantifiers or \\A and \\Z anchors."""
    for pattern in (BRANCH_PATTERN, REMOTE_PATTERN, GITHUB_PATTERN):
        assert not re.search(r"\(\?P|\(\?[aiLmsux]|\\[AZ]|[*+?]\+", pattern)
        assert pattern.startswith("^")
        assert pattern.endswith("$")
