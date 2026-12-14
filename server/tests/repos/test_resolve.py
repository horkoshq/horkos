"""resolve: a piece of work's repo from each kind of evidence, every pair that agrees or
conflicts, ambiguous commits, and the default, each with how it was found."""

from pathlib import Path

import pytest

from horkos.repos import (
    AmbiguousRepo,
    ConflictingRepo,
    RepoRegistry,
    Resolution,
    UnknownRepo,
    resolve,
)
from tests.repos.kit import Scene, entry, git, registry


@pytest.fixture
def repos(scene: Scene, tmp_path: Path) -> RepoRegistry:
    """shop (the clone), infra (the headless clone, another repository) and fork."""
    return registry(
        tmp_path,
        [entry("shop", scene.clone), entry("infra", scene.headless), entry("fork", scene.fork)],
    )


@pytest.fixture
def infra_commit(scene: Scene) -> str:
    git(scene.headless, "commit", "--quiet", "--allow-empty", "-m", "Infra only")
    return git(scene.headless, "rev-parse", "HEAD")


def test_no_evidence_is_the_default_and_says_so(repos: RepoRegistry) -> None:
    """With nothing to go on, the first repo, with how="default"."""
    found = resolve(repos)
    assert found == Resolution(repos.default, "default")
    assert str(found) == "shop, the default repo, with no other evidence"


def test_each_kind_of_evidence_alone(repos: RepoRegistry, scene: Scene, infra_commit: str) -> None:
    """given, prompt, worktree and commit each find their repo and say how."""
    assert resolve(repos, repo_id="infra") == Resolution(repos.get("infra"), "given")
    assert resolve(repos, prompt="Do it.\nRepo: fork\n") == Resolution(repos.get("fork"), "prompt")
    assert resolve(repos, path=scene.worktree) == Resolution(repos.get("shop"), "worktree")
    assert resolve(repos, commit=infra_commit[:7]) == Resolution(repos.get("infra"), "commit")
    assert str(resolve(repos, prompt="Repo: fork")) == "fork, from the prompt's Repo: line"


def test_evidence_that_names_nothing_falls_to_the_default(
    repos: RepoRegistry, tmp_path: Path
) -> None:
    """A prompt with no Repo: line, a folder in no repo and an unknown commit add nothing."""
    (tmp_path / "plain").mkdir()
    found = resolve(repos, prompt="Fix infra's DNS.", path=tmp_path / "plain", commit="0" * 40)
    assert found.how == "default"


def test_an_unknown_id_is_an_error(repos: RepoRegistry) -> None:
    """An id that isn't configured never falls back to the default."""
    with pytest.raises(UnknownRepo, match="No repo has the id shpo"):
        resolve(repos, repo_id="shpo")


def test_an_unknown_repo_line_is_an_error(repos: RepoRegistry) -> None:
    """A Repo: line naming nothing is an error, with what it said."""
    with pytest.raises(UnknownRepo, match="Repo: line says payments"):
        resolve(repos, prompt="Repo: payments")


def test_evidence_that_agrees_is_fine(repos: RepoRegistry, scene: Scene) -> None:
    """Every kind naming shop: shop, by the first kind in the rules' order."""
    found = resolve(repos, repo_id="shop", prompt="Repo: shop", path=scene.worktree,
                    commit=scene.only_clone)  # fmt: skip
    assert found == Resolution(repos.get("shop"), "given")
    assert resolve(repos, path=scene.clone, commit=scene.only_clone).how == "worktree"


PAIRS = [
    ("given", "prompt", "The work names shop, but the prompt's Repo: line says infra."),
    ("given", "worktree", "The work names shop, but {headless} is in infra."),
    ("given", "commit", "The work names shop, but commit {commit} is only in infra."),
    ("prompt", "worktree", "The prompt's Repo: line says shop, but {headless} is in infra."),
    ("prompt", "commit",
     "The prompt's Repo: line says shop, but commit {commit} is only in infra."),
    ("worktree", "commit", "{clone} is in shop, but commit {commit} is only in infra."),
]  # fmt: skip


@pytest.mark.parametrize(("first", "second", "message"), PAIRS, ids=lambda x: str(x)[:8])
def test_every_pair_that_conflicts_names_both(
    repos: RepoRegistry, scene: Scene, infra_commit: str, first: str, second: str, message: str
) -> None:
    """Two kinds of evidence that name different repos: ConflictingRepo, naming each."""
    shop = {"given": {"repo_id": "shop"}, "prompt": {"prompt": "Repo: shop"},
            "worktree": {"path": scene.clone}, "commit": {"commit": scene.only_clone}}  # fmt: skip
    infra = {"given": {"repo_id": "infra"}, "prompt": {"prompt": "Repo: infra"},
             "worktree": {"path": scene.headless},
             "commit": {"commit": infra_commit[:7]}}  # fmt: skip
    with pytest.raises(ConflictingRepo) as caught:
        resolve(repos, **shop[first], **infra[second])  # type: ignore[arg-type]
    expected = message.format(headless=scene.headless, clone=scene.clone, commit=infra_commit[:7])
    assert caught.value.what == expected
    assert caught.value.fix.startswith("correct the one that's wrong: ")
    assert caught.value.code == "repos.conflicting"


def test_three_pieces_that_disagree_are_all_named(repos: RepoRegistry, infra_commit: str) -> None:
    """Every piece of evidence is in the message."""
    with pytest.raises(ConflictingRepo) as caught:
        resolve(repos, repo_id="fork", prompt="Repo: shop", commit=infra_commit)
    assert caught.value.what == (
        f"The work names fork, but the prompt's Repo: line says shop, and commit {infra_commit} "
        "is only in infra."
    )
    assert caught.value.fix == (
        "correct the one that's wrong: the repo the work names, the prompt's Repo: line or "
        "the commit"
    )


def test_a_commit_in_several_repos_is_settled_by_other_evidence(
    repos: RepoRegistry, scene: Scene
) -> None:
    """The fork and the clone share the first commit; a Repo: line picks one of them."""
    found = resolve(repos, prompt="Repo: fork", commit=scene.first)
    assert found == Resolution(repos.get("fork"), "prompt")


def test_a_commit_in_several_repos_alone_is_ambiguous(repos: RepoRegistry, scene: Scene) -> None:
    """With nothing else, Horkos won't pick between a fork and its upstream."""
    with pytest.raises(AmbiguousRepo) as caught:
        resolve(repos, commit=scene.first[:9])
    assert caught.value.what == (
        f"Commit {scene.first[:9]} is in shop, infra and fork, and nothing else says which repo "
        "the work is in."
    )
    assert caught.value.fix == "name the repo, such as with a Repo: shop line in the prompt"


def test_other_evidence_outside_a_shared_commits_repos_conflicts(
    tmp_path: Path, scene: Scene
) -> None:
    """Evidence naming a repo that doesn't hold the shared commit conflicts with it."""
    git(tmp_path, "init", "--quiet", "other")
    found = registry(tmp_path, [entry("shop", scene.clone), entry("fork", scene.fork),
                                entry("other", tmp_path / "other")])  # fmt: skip
    with pytest.raises(ConflictingRepo) as caught:
        resolve(found, repo_id="other", commit=scene.first)
    assert caught.value.what == (
        f"The work names other, but commit {scene.first} is only in shop and fork."
    )
