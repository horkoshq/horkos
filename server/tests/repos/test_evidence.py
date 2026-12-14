"""The evidence of a piece of work's repo, each kind alone: a prompt's Repo: line (named_in), a
path (owning) and a commit (locate)."""

from pathlib import Path

import pytest

from horkos.repos import (
    AmbiguousRepo,
    GitReadError,
    RepoRegistry,
    UnknownRepo,
    locate,
    named_in,
    owning,
)
from horkos.repos.git import BadCommit
from tests.repos.kit import Scene, entry, registry


@pytest.fixture
def repos(scene: Scene, tmp_path: Path) -> RepoRegistry:
    """shop (the clone), fork (its fork) and notes (written with ~), in the scene."""
    return registry(
        tmp_path,
        [
            entry("shop", scene.clone, github="acme/commerce"),
            entry("fork", scene.fork, github="someone/commerce"),
            entry("notes", "~/src/acme-notes"),
        ],
        home=tmp_path / "home",
    )


@pytest.mark.parametrize(
    "line",
    [
        "Repo: shop",
        "repo: shop",
        "REPO: shop",
        "Repo: `shop`",
        "- Repo: shop",
        "* Repo: shop",
        "> Repo: shop",
        "  -  Repo:   `shop`  ",
        "Repo: SHOP",
        "Repo: acme/commerce",
        "Repo: Acme/Commerce",
        "Repo: shop\r",
    ],
)
def test_a_repo_line_in_every_allowed_form(repos: RepoRegistry, line: str) -> None:
    """Any case, an optional - * or >, optional backticks, by id or GitHub name."""
    assert named_in(repos, f"Build the wishlist.\n{line}\nThanks.") == repos.get("shop")


def test_a_repo_line_by_path(repos: RepoRegistry, scene: Scene, tmp_path: Path) -> None:
    """A path as written, with ~ for home, or the same folder another way."""
    assert named_in(repos, "Repo: ~/src/acme-notes") == repos.get("notes")
    assert named_in(repos, "Repo: ~/src/acme-notes/") == repos.get("notes")
    assert named_in(repos, f"Repo: {scene.clone}") == repos.get("shop")
    assert named_in(repos, f"Repo: {scene.clone / '..' / scene.clone.name}") == repos.get("shop")
    home_notes = tmp_path / "home" / "src" / "acme-notes"
    home_notes.mkdir(parents=True)
    assert named_in(repos, f"Repo: {home_notes}") == repos.get("notes")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Fix the shop's checkout page.",
        "The repo: shop is where it goes.",
        "See Repo: shop above.",
        "Repository: shop",
        "Repo:",
        "Repo: ``",
        "**Repo:** shop",
    ],
)
def test_a_mention_that_isnt_a_repo_line_never_counts(repos: RepoRegistry, text: str) -> None:
    """Only a line of its own counts: a prompt may talk about another repo."""
    assert named_in(repos, text) is None


def test_only_the_first_repo_line_counts(repos: RepoRegistry) -> None:
    """A second Repo: line, such as one quoted from another prompt, is ignored."""
    assert named_in(repos, "Repo: fork\nQuoted:\nRepo: shop\n") == repos.get("fork")


def test_a_repo_line_that_names_no_repo(repos: RepoRegistry) -> None:
    """A value that matches nothing is an error with what it said, never the default."""
    with pytest.raises(UnknownRepo) as caught:
        named_in(repos, "Repo: shpo")
    assert caught.value.what == (
        "The prompt's Repo: line says shpo, which is no repo's id, path or GitHub name. The "
        "repos are: shop, fork, notes."
    )
    assert caught.value.fix == "correct the Repo: line, or add the repository with horkos repos add"


def test_a_repo_line_that_names_two_repos(tmp_path: Path) -> None:
    """A value that is one repo's id and another's path names both: refused."""
    found = registry(tmp_path, [entry("shop", "a"), entry("web", "shop")])
    with pytest.raises(AmbiguousRepo, match="says shop, which names shop and web"):
        named_in(found, "Repo: shop")


def test_owning_finds_the_clone_and_its_worktree(repos: RepoRegistry, scene: Scene) -> None:
    """A path in the clone, a file in it, or a path in its worktree: the same repo."""
    shop = repos.get("shop")
    (scene.clone / "web").mkdir()
    (scene.clone / "web" / "app.ts").write_text("x", encoding="utf-8")
    assert owning(repos, scene.clone) == shop
    assert owning(repos, scene.clone / "web") == shop
    assert owning(repos, scene.clone / "web" / "app.ts") == shop
    assert owning(repos, scene.worktree) == shop
    assert owning(repos, scene.fork) == repos.get("fork")


def test_owning_finds_nothing_outside_the_repos(
    repos: RepoRegistry, scene: Scene, tmp_path: Path
) -> None:
    """A folder in no repo, a repo not configured, or a path that isn't there: no evidence."""
    (tmp_path / "plain").mkdir()
    assert owning(repos, tmp_path / "plain") is None
    assert owning(repos, scene.headless) is None
    assert owning(repos, tmp_path / "gone" / "x") is None


def test_locate_finds_a_commit_in_each_repo_that_holds_it(
    repos: RepoRegistry, scene: Scene
) -> None:
    """A fork shares history: the first commit is in both, with its full SHA."""
    found = locate(repos, scene.first[:7])
    assert [(repo.id, sha) for repo, sha in found] == [("shop", scene.first), ("fork", scene.first)]
    assert [repo.id for repo, _ in locate(repos, scene.only_clone)] == ["shop"]


def test_locate_finds_nothing_for_an_unknown_commit(repos: RepoRegistry) -> None:
    """A commit in no repo, perhaps not fetched yet, is no evidence, not an error."""
    assert locate(repos, "0" * 40) == []


def test_locate_refuses_what_isnt_a_sha(repos: RepoRegistry) -> None:
    """A SHA from a prompt that could be an option never reaches git."""
    with pytest.raises(BadCommit):
        locate(repos, "--output=/tmp/x")


def test_locate_says_when_a_repo_cant_be_read(
    repos: RepoRegistry, scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A repo git refuses to read leaves the answer unknown: an error, not a quiet skip."""
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")
    with pytest.raises(GitReadError):
        locate(repos, scene.first)
