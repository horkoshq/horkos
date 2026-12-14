"""inspect: every check on one repo, each row of the reference page's table, and the same
repository named twice."""

import os
import sys
from pathlib import Path
from typing import Any

import pytest

from horkos.repos import Finding, RepoFacts, inspect, inspect_all
from horkos.repos import git as git_module
from tests.repos.kit import Scene, entry, git, registry


def one(tmp_path: Path, path: Path | str, **extra: Any) -> RepoFacts:
    found = registry(tmp_path, [entry("shop", path, **extra)])
    return inspect(found.default, found)


def not_ok(facts: RepoFacts) -> list[tuple[str, str, str, str]]:
    return [(f.check, f.status, f.message, f.fix) for f in facts.findings if f.status != "ok"]


def test_a_good_clone_is_ok_with_every_fact(scene: Scene, tmp_path: Path) -> None:
    """A clone with its remote, a recorded default branch and that branch fetched passes."""
    facts = one(tmp_path, scene.clone, github="acme/commerce")
    assert facts.status == "ok"
    assert [f.check for f in facts.findings] == [
        "path", "repository", "top", "worktree", "remote", "github", "push-branch",
        "push-branch-fetched",
    ]  # fmt: skip
    assert facts.top is not None
    assert facts.top.samefile(scene.clone)
    assert facts.common_dir is not None
    assert facts.common_dir.samefile(scene.clone / ".git")
    assert facts.remote_url == "https://github.com/acme/commerce.git"
    assert (facts.push_branch, facts.push_branch_source) == ("main", "remote default")
    assert facts.current_branch == "main"


def test_a_push_branch_in_the_config_wins(scene: Scene, tmp_path: Path) -> None:
    """push_branch set in horkos.yaml is used, and says so."""
    facts = one(tmp_path, scene.clone, push_branch="dev")
    assert (facts.push_branch, facts.push_branch_source, facts.status) == ("dev", "config", "ok")


def test_a_missing_path(tmp_path: Path) -> None:
    """A path that doesn't exist: clone it there, or correct the path."""
    facts = one(tmp_path, tmp_path / "acme-infra")
    assert not_ok(facts) == [
        ("path", "problem", f"{tmp_path / 'acme-infra'} doesn't exist.",
         "clone it there, or correct the path."),
    ]  # fmt: skip
    assert facts.findings[0].short == "not found"


def test_a_path_that_is_a_file(tmp_path: Path) -> None:
    """A file where the clone should be."""
    (tmp_path / "notes").write_text("x", encoding="utf-8")
    assert (
        not_ok(one(tmp_path, tmp_path / "notes"))[0][2] == f"{tmp_path / 'notes'} isn't a folder."
    )


def test_a_folder_that_is_no_repository(tmp_path: Path) -> None:
    """A folder with no .git: it isn't a git repository."""
    (tmp_path / "notes").mkdir()
    assert not_ok(one(tmp_path, tmp_path / "notes")) == [
        ("repository", "problem", f"{tmp_path / 'notes'} isn't a git repository.",
         "clone it there, or correct the path."),
    ]  # fmt: skip


def test_a_folder_inside_a_clone(scene: Scene, tmp_path: Path) -> None:
    """A subfolder of a clone: set path to its top folder."""
    (scene.clone / "web").mkdir()
    facts = one(tmp_path, scene.clone / "web")
    top = str(facts.top)
    assert not_ok(facts) == [
        ("top", "problem", f"{scene.clone / 'web'} is inside the repository {top}.",
         f"set path to its top folder, {top}."),
    ]  # fmt: skip
    assert Path(top).samefile(scene.clone)


def test_a_bare_repository(scene: Scene, tmp_path: Path) -> None:
    """A bare repository has no files to work on."""
    assert not_ok(one(tmp_path, scene.remote)) == [
        ("repository", "problem", f"{scene.remote} is a bare repository.",
         "point path at a clone with files."),
    ]  # fmt: skip


def test_a_dot_git_folder(scene: Scene, tmp_path: Path) -> None:
    """The .git folder itself isn't a working tree."""
    assert not_ok(one(tmp_path, scene.clone / ".git"))[0][2] == (
        f"{scene.clone / '.git'} is inside a repository's .git folder."
    )


def test_a_worktree_is_a_warning(scene: Scene, tmp_path: Path) -> None:
    """A worktree works, but Launch's worktrees should share the main clone."""
    facts = one(tmp_path, scene.worktree)
    found = not_ok(facts)
    assert found[0][:2] == ("worktree", "warning")
    assert found[0][2].startswith(f"{scene.worktree} is a worktree of ")
    assert Path(found[0][2].removeprefix(f"{scene.worktree} is a worktree of ")[:-1]).samefile(
        scene.clone
    )
    assert found[0][3] == "point path at the main clone, so Launch's worktrees share it."
    assert facts.status == "warning"
    assert facts.current_branch == "feature"


def test_a_missing_remote_names_those_fetched(scene: Scene, tmp_path: Path) -> None:
    """remote: upstream, on a clone that only has origin."""
    assert not_ok(one(tmp_path, scene.clone, remote="upstream")) == [
        ("remote", "problem",
         "This clone has no remote named upstream. It has fetched from: origin.",
         "set remote to the one you push to, or add it: git remote add upstream <url>."),
    ]  # fmt: skip


def test_a_missing_remote_on_a_clone_with_none(tmp_path: Path) -> None:
    """A new repository with no remote at all."""
    git(tmp_path, "init", "--quiet", "solo")
    assert not_ok(one(tmp_path, tmp_path / "solo"))[0][2] == (
        "This clone has no remote named origin."
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/acme/shop",
        "https://github.com/acme/shop.git",
        "git@github.com:acme/shop.git",
        "ssh://git@github.com/acme/shop.git",
        "https://ghe.acme.example/Acme/Shop.git",
    ],
)
def test_github_that_doesnt_match_the_remote(scene: Scene, tmp_path: Path, url: str) -> None:
    """github says one repository, the remote's URL another, in any URL form and on any host."""
    git(scene.clone, "remote", "set-url", "origin", url)
    found = not_ok(one(tmp_path, scene.clone, github="acme/commerce"))
    slug = "Acme/Shop" if "ghe" in url else "acme/shop"
    assert found == [
        ("github", "warning", f"github says acme/commerce but origin points to {slug}.",
         "correct github, or origin's URL with git remote set-url origin <url>."),
    ]  # fmt: skip


@pytest.mark.parametrize(
    "url", ["git@github.com:ACME/Commerce.git", "https://ghe.acme.example/acme/commerce"]
)
def test_github_matches_in_any_case_on_any_host(scene: Scene, tmp_path: Path, url: str) -> None:
    """GitHub names compare without case, and an Enterprise host counts."""
    git(scene.clone, "remote", "set-url", "origin", url)
    assert one(tmp_path, scene.clone, github="acme/commerce").status == "ok"


def test_github_with_a_local_remote(scene: Scene, tmp_path: Path) -> None:
    """A remote that's a folder can't be the GitHub repository named."""
    git(scene.clone, "remote", "set-url", "origin", str(scene.remote))
    assert not_ok(one(tmp_path, scene.clone, github="acme/commerce"))[0][2] == (
        f"github says acme/commerce but origin points to {scene.remote}, which isn't on a "
        "GitHub host."
    )


def test_no_recorded_default_branch(scene: Scene, tmp_path: Path) -> None:
    """No push_branch and no refs/remotes/origin/HEAD: the fix names set-head, never runs it."""
    facts = one(tmp_path, scene.headless)
    assert not_ok(facts) == [
        ("push-branch", "problem",
         "push_branch isn't set and this clone doesn't know origin's default branch.",
         "run git remote set-head origin --auto, which asks the remote, or set push_branch."),
    ]  # fmt: skip
    assert facts.push_branch is None


def test_an_unfetched_push_branch(scene: Scene, tmp_path: Path) -> None:
    """push_branch set to a branch the clone hasn't fetched: run git fetch."""
    facts = one(tmp_path, scene.clone, push_branch="release")
    assert not_ok(facts) == [
        ("push-branch-fetched", "warning", "origin/release isn't in this clone yet.",
         "run git fetch origin."),
    ]  # fmt: skip
    assert facts.findings[-1].short == "origin/release not fetched"


def test_a_repository_git_refuses_to_read(
    scene: Scene, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another user's repository is one problem, with the safe.directory fix."""
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    facts = one(tmp_path, scene.clone)
    assert not_ok(facts) == [
        ("git", "problem", f"Git refuses to read {scene.clone} because it belongs to another user.",
         f"if you trust it, run git config --global --add safe.directory {scene.clone}."),
    ]  # fmt: skip
    assert facts.current_branch is None


def test_a_detached_head_has_no_current_branch(scene: Scene, tmp_path: Path) -> None:
    """The current branch is information only, and None when HEAD is detached."""
    git(scene.clone, "switch", "--quiet", "--detach")
    assert one(tmp_path, scene.clone).current_branch is None


def test_inspect_runs_nothing_that_writes_or_reaches_the_network(
    scene: Scene, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A spy on the runner: inspect never asks for fetch, ls-remote, push or status."""
    seen: list[tuple[str, ...]] = []
    real = git_module.run_git

    def spy(folder: Path, *args: str, shown: str) -> git_module.GitResult:
        seen.append(args)
        return real(folder, *args, shown=shown)

    for module in (
        "findings",
        "remote_checks",
        "location",
        "inspect",
    ):  # The package's inspect is the function.
        monkeypatch.setattr(sys.modules[f"horkos.repos.{module}"], "run_git", spy)
    found = registry(tmp_path, [entry("shop", scene.clone, github="acme/commerce"),
                                entry("dev", scene.headless, remote="upstream")])  # fmt: skip
    inspect_all(found)
    assert seen
    assert {args[0] for args in seen} <= {"rev-parse", "symbolic-ref", "remote", "for-each-ref"}
    assert not {"fetch", "ls-remote", "push", "status", "pull"} & {a for args in seen for a in args}


def same(facts: list[RepoFacts]) -> list[Finding]:
    return [f for each in facts for f in each.findings if f.check == "same-repository"]


def test_the_same_repository_through_a_worktree(scene: Scene, tmp_path: Path) -> None:
    """A clone and its worktree share a common dir: list it once."""
    facts = inspect_all(
        registry(tmp_path, [entry("shop", scene.clone), entry("web", scene.worktree)])
    )
    found = same(facts)
    assert len(found) == 1
    assert found[0].message.startswith("shop and web are the same repository: ")
    assert found[0].fix == "list it once: remove web with horkos repos remove web."
    assert facts[1].status == "problem"
    assert facts[0].status == "ok"


def test_the_same_repository_through_another_spelling(scene: Scene, tmp_path: Path) -> None:
    """Two paths written differently, one relative, that are one folder."""
    relative = os.path.relpath(scene.clone, tmp_path)
    facts = inspect_all(registry(tmp_path, [entry("shop", scene.clone), entry("web", relative)]))
    assert [f.message.split(":")[0] for f in same(facts)] == [
        "shop and web are the same repository"
    ]


def test_the_same_repository_through_a_link(scene: Scene, tmp_path: Path) -> None:
    """A link to the clone is the clone."""
    link = tmp_path / "link"
    try:
        link.symlink_to(scene.clone, target_is_directory=True)
    except OSError:
        pytest.skip("this system can't make a symlink without rights")
    facts = inspect_all(registry(tmp_path, [entry("shop", scene.clone), entry("web", link)]))
    assert len(same(facts)) == 1


def test_the_same_repository_in_another_case(scene: Scene, tmp_path: Path) -> None:
    """On macOS and Windows, ~/src/Acme and ~/src/acme are one folder."""
    upper = scene.clone.with_name(scene.clone.name.upper())
    if not upper.exists():
        pytest.skip("this file system is case-sensitive: the other case is another folder")
    facts = inspect_all(registry(tmp_path, [entry("shop", scene.clone), entry("web", upper)]))
    assert len(same(facts)) == 1


def test_different_repositories_are_not_the_same(scene: Scene, tmp_path: Path) -> None:
    """A fork shares history, not a common dir: no problem."""
    facts = inspect_all(registry(tmp_path, [entry("shop", scene.clone), entry("fork", scene.fork)]))
    assert same(facts) == []


@pytest.mark.skipif(sys.platform != "win32", reason="Windows paths only")
def test_a_windows_path_with_spaces_and_accents(tmp_path: Path) -> None:
    """A clone under a folder with spaces and non-ASCII letters, by its drive letter."""
    folder = tmp_path / "Dana Ortiz" / "café repo"
    folder.parent.mkdir(parents=True)
    git(folder.parent, "init", "--quiet", str(folder))
    facts = one(tmp_path, str(folder.resolve()))
    assert facts.findings[0].status == "ok"
    assert facts.top is not None
    assert facts.top.samefile(folder)
