"""RepoRegistry and location: the repos in config order, the default, describe(), and the cache
of common dirs."""

from pathlib import Path

import pytest

from horkos.repos import RepoRegistry, UnknownRepo, inspect_all, shown_path
from tests.repos.kit import Scene, entry, loaded, registry


def test_repos_keep_their_order_and_the_first_is_the_default(tmp_path: Path) -> None:
    """The first entry is the default repo; there is no other way to set it."""
    found = registry(tmp_path, [entry("shop", "a"), entry("infra", "b"), entry("notes", "c")])
    assert found.ids() == ("shop", "infra", "notes")
    assert found.default.id == "shop"
    assert [repo.is_default for repo in found] == [True, False, False]
    assert len(found) == 3


def test_paths_are_read_from_the_config_folder_and_home(tmp_path: Path) -> None:
    """A relative path is read from horkos.yaml's folder, ~ from home; both are kept as written."""
    home = tmp_path / "home"
    found = registry(tmp_path, [entry("shop", "~/src/acme"), entry("infra", "../infra")], home)
    shop, infra = found
    assert shop.path == home / "src" / "acme"
    assert (shop.written, shop.shown) == ("~/src/acme", str(Path("~", "src", "acme")))
    assert infra.path == tmp_path / ".." / "infra"
    assert infra.written == "../infra"


def test_each_field_is_carried(tmp_path: Path) -> None:
    """github, remote, push_branch and review reach the Repo as written, defaults filled in."""
    found = registry(tmp_path, [
        entry("shop", "a", github="acme/commerce", remote="upstream", push_branch="develop",
              review="plain"),
        entry("infra", "b"),
    ])  # fmt: skip
    shop, infra = found
    assert (shop.github, shop.remote, shop.push_branch, shop.review) == (
        "acme/commerce", "upstream", "develop", "plain"
    )  # fmt: skip
    assert (infra.github, infra.remote, infra.push_branch, infra.review) == (
        None, "origin", None, "by-hash"
    )  # fmt: skip


def test_an_unknown_id_is_an_error_never_the_default(tmp_path: Path) -> None:
    """A typo in an id lists the ids instead of quietly using the default."""
    found = registry(tmp_path, [entry("shop", "a"), entry("infra", "b")])
    assert found.get("infra").id == "infra"
    with pytest.raises(UnknownRepo) as caught:
        found.get("shpo")
    assert caught.value.what == "No repo has the id shpo. The repos are: shop, infra."
    assert caught.value.fix == "use one of those ids, or add the repository with horkos repos add"
    assert caught.value.code == "repos.unknown"


def test_shown_path_uses_tilde_for_home(tmp_path: Path) -> None:
    """Paths are shown with ~ for home, as horkos.yaml writes them."""
    home = tmp_path / "home"
    assert shown_path(home, home) == "~"
    assert shown_path(home / "src" / "a", home) == str(Path("~", "src", "a"))
    assert shown_path(tmp_path / "x", home) == str(tmp_path / "x")


def test_the_registry_uses_the_real_home_by_default(tmp_path: Path) -> None:
    """Without a home given, ~ is the user's own home folder."""
    found = RepoRegistry.from_config(loaded(tmp_path, [entry("shop", "~/x")]))
    assert found.home == Path.home()


def test_describe_gives_plain_data_with_each_check(scene: Scene, tmp_path: Path) -> None:
    """describe() is what the API returns: plain data, the push branch with its source."""
    found = registry(tmp_path, [
        entry("shop", scene.clone, github="acme/commerce"),
        entry("gone", tmp_path / "gone", review="plain", push_branch="dev"),
    ])  # fmt: skip
    shop, gone = found.describe()
    assert {key: shop[key] for key in shop if key != "checks"} == {
        "id": "shop",
        "path": str(scene.clone),
        "github": "acme/commerce",
        "remote": "origin",
        "remote_url": "https://github.com/acme/commerce.git",
        "push_branch": {"name": "main", "source": "remote default"},
        "review": "by-hash",
        "default": True,
        "present": True,
        "current_branch": "main",
        "status": "ok",
    }
    assert gone["present"] is False
    assert gone["status"] == "problem"
    assert gone["push_branch"] == {"name": None, "source": None}
    assert gone["checks"] == [
        {"check": "path", "status": "problem", "message": f"{tmp_path / 'gone'} doesn't exist.",
         "fix": "clone it there, or correct the path."},
    ]  # fmt: skip
    assert found.describe(inspect_all(found)) == found.describe()
