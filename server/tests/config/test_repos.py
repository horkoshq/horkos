"""The repos section: each field's valid and invalid values, its defaults, and the rules across
entries, with the exact message of each and the key the loader points at."""

from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter

from horkos.config import HorkosConfig, PathsSection, RepoEntry, Repos
from tests.config.examples import errors, minimal
from tests.config.loader.files import problems

REPOS: TypeAdapter[Any] = TypeAdapter(Repos)


def repo(**fields: object) -> dict[str, object]:
    return {"id": "shop", "path": "~/src/acme-commerce", **fields}


def field_errors(key: str, value: object) -> list[tuple[str, str]]:
    return errors(RepoEntry, repo(**{key: value}))


def test_a_repo_needs_an_id_and_a_path() -> None:
    """id and path are required; nothing else is."""
    assert errors(RepoEntry, {}) == [("id", "Field required"), ("path", "Field required")]


def test_the_defaults() -> None:
    """Unset, remote is origin, push_branch is the remote's default (None), review is by-hash,
    and github is unset."""
    entry = RepoEntry.model_validate(repo())
    assert (entry.github, entry.remote, entry.push_branch, entry.review) == (
        None,
        "origin",
        None,
        "by-hash",
    )


def test_every_field_set() -> None:
    """Each field keeps the value written."""
    entry = RepoEntry.model_validate(
        repo(github="acme/commerce", remote="upstream", push_branch="develop", review="plain")
    )
    assert (entry.github, entry.remote, entry.push_branch, entry.review) == (
        "acme/commerce",
        "upstream",
        "develop",
        "plain",
    )


@pytest.mark.parametrize("value", ["shop", "acme-shop-2", "a" * 32])
def test_an_id_is_an_identifier(value: str) -> None:
    """A repo's id is lowercase words joined by hyphens, like an agent's."""
    assert RepoEntry.model_validate(repo(id=value)).id == value


@pytest.mark.parametrize("value", ["Shop", "my shop", "2shop", "shop-", "a" * 33])
def test_an_id_that_isnt_an_identifier_is_refused(value: str) -> None:
    """A capital, a space, a leading digit, a trailing hyphen or 33 characters is refused."""
    assert [key for key, _ in field_errors("id", value)] == ["id"]


def test_an_ids_message() -> None:
    """The id's message names the value and the shape it takes."""
    assert field_errors("id", "Shop") == [
        (
            "id",
            "Shop isn't a valid id. Use lowercase letters, digits and single hyphens, starting "
            "with a letter, such as dana or reviewer-2.",
        )
    ]


@pytest.mark.parametrize(
    "value", ["~/src/acme", "/srv/acme", "../acme", "acme", "C:\\Users\\Dana Ortiz\\src\\café"]
)
def test_a_path_is_kept_as_written(value: str) -> None:
    """A path is checked for shape only and kept as written: ~, relative, absolute or Windows."""
    assert RepoEntry.model_validate(repo(path=value)).path == value


@pytest.mark.parametrize(
    ("value", "message"),
    [("", "String should have at least 1 character"), (3, "Input should be a valid string")],
)
def test_an_empty_path_or_a_number_is_refused(value: object, message: str) -> None:
    """A path is text of at least one character."""
    assert field_errors("path", value) == [("path", message)]


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        (
            "github",
            "acme",
            "acme isn't a valid GitHub owner/name: write it as owner/name, with one slash. "
            "Write one such as acme/commerce.",
        ),
        (
            "github",
            "acme/web.git",
            "acme/web.git isn't a valid GitHub owner/name: leave .git off the name. Write one "
            "such as acme/commerce.",
        ),
        (
            "remote",
            "my remote",
            "my remote isn't a valid remote name: it holds a space. Write one such as origin or "
            "upstream.",
        ),
        (
            "remote",
            "-x",
            "-x isn't a valid remote name: it starts with -. Write one such as origin or upstream.",
        ),
        (
            "push_branch",
            "HEAD",
            "HEAD isn't a valid branch name: HEAD is git's name for the current commit. Write "
            "one such as main or release/2.1.",
        ),
        (
            "push_branch",
            "a~b",
            "a~b isn't a valid branch name: it holds ~. Write one such as main or release/2.1.",
        ),
        ("review", "strict", "Input should be 'by-hash' or 'plain'"),
        ("review", True, "Input should be 'by-hash' or 'plain'"),
        ("push_branch", 2, "Input should be a valid string"),
    ],
)
def test_a_bad_value_names_itself_and_the_rule(key: str, value: object, message: str) -> None:
    """Each field's own rule refuses a bad value with a message that says why and gives an
    example."""
    assert field_errors(key, value) == [(key, message)]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("github", "Acme-Labs/acme_web.site"),
        ("github", None),
        ("remote", "upstream"),
        ("remote", "team/mirror"),
        ("push_branch", "release/2.1"),
        ("push_branch", None),
        ("review", "plain"),
    ],
)
def test_good_values_are_kept(key: str, value: object) -> None:
    """Valid values of each optional field pass unchanged."""
    assert getattr(RepoEntry.model_validate(repo(**{key: value})), key) == value


def test_an_unknown_key_is_refused() -> None:
    """branch isn't a key: a typo never becomes a setting that's ignored."""
    assert [key for key, _ in errors(RepoEntry, repo(branch="main"))] == ["branch"]


def test_repos_needs_at_least_one() -> None:
    """An empty list is refused with what to add."""
    assert errors(REPOS, []) == [
        ("", "Add at least one repository under repos, with its id and path.")
    ]


@pytest.mark.parametrize(
    ("entries", "message"),
    [
        (
            [repo(), repo(path="~/src/other")],
            "repos[0] and repos[1] have the same id, shop. Give each repo its own id.",
        ),
        (
            [repo(), repo(id="web")],
            "repos[0] and repos[1] have the same path, ~/src/acme-commerce. List each clone once.",
        ),
        (
            [
                repo(github="acme/Shop"),
                repo(id="web", path="~/web"),
                repo(id="api", path="~/api", github="ACME/shop"),
            ],
            "repos[0] and repos[2] have the same github, ACME/shop. GitHub reads names in any "
            "case, so list each repository once.",
        ),
    ],
    ids=["id", "path", "github in another case"],
)
def test_each_id_path_and_github_is_listed_once(
    entries: list[dict[str, object]], message: str
) -> None:
    """Two entries can't share an id, a path as written, or a GitHub name in any case."""
    assert errors(REPOS, entries) == [("", message)]


def test_paths_are_compared_as_written() -> None:
    """~/a and ~/a/ are two spellings the model can't tell apart: horkos repos check finds that
    they're one clone."""
    found = REPOS.validate_python([repo(path="~/a"), repo(id="web", path="~/a/")])
    assert [entry.path for entry in found] == ["~/a", "~/a/"]


def test_repos_without_github_never_clash() -> None:
    """Entries with no github don't count as sharing one."""
    assert len(REPOS.validate_python([repo(), repo(id="web", path="~/web")])) == 2


HEAD = "version: 2\nproject:\n  name: Acme\noperator:\n  name: Dana Ortiz\n  handle: dana\nrepos:\n"
TAIL = "agents:\n  - id: reviewer\n    role: roles/reviewer.md\n"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (
            "  - id: shop\n    path: ~/a\n  - id: shop\n    path: ~/b\n",
            "horkos.yaml:10:9: repos[1].id: repos[0] and repos[1] have the same id, shop. "
            "Give each repo its own id.",
        ),
        (
            "  - id: shop\n    path: ~/a\n  - id: web\n    path: ~/a\n",
            "horkos.yaml:11:11: repos[1].path: repos[0] and repos[1] have the same path, ~/a. "
            "List each clone once.",
        ),
        (
            "  - id: shop\n    path: ~/a\n    github: acme/Shop\n"
            "  - id: web\n    path: ~/b\n    github: ACME/shop\n",
            "horkos.yaml:13:13: repos[1].github: repos[0] and repos[1] have the same github, "
            "ACME/shop. GitHub reads names in any case, so list each repository once.",
        ),
    ],
    ids=["id", "path", "github"],
)
def test_the_loader_points_at_the_second_entry(tmp_path: Path, body: str, expected: str) -> None:
    """A clash is reported on the later entry's key, at its line in horkos.yaml."""
    assert problems(tmp_path, HEAD + body + TAIL) == [expected]


def test_the_loader_points_at_a_bad_branch(tmp_path: Path) -> None:
    """A field's own rule points at that field's value."""
    found = problems(tmp_path, HEAD + "  - id: shop\n    path: ~/a\n    push_branch: HEAD\n" + TAIL)
    assert found == [
        "horkos.yaml:10:18: repos[0].push_branch: HEAD isn't a valid branch name: HEAD is git's "
        "name for the current commit. Write one such as main or release/2.1."
    ]


def test_an_empty_list_points_at_repos(tmp_path: Path) -> None:
    """repos: [] is refused at its line, with what to add."""
    assert problems(tmp_path, HEAD.replace("repos:\n", "repos: []\n") + TAIL) == [
        "horkos.yaml:7:8: repos: Add at least one repository under repos, with its id and path."
    ]


def test_paths_is_optional_and_checkout_is_gone(tmp_path: Path) -> None:
    """paths holds only state now: unset, it defaults; checkout, from version 1, is unknown."""
    config = HorkosConfig.model_validate(minimal())
    assert config.paths == PathsSection()
    assert config.paths.state is None
    found = problems(
        tmp_path, HEAD + "  - id: shop\n    path: ~/a\npaths:\n  checkout: ~/a\n" + TAIL
    )
    assert found == [
        "horkos.yaml:11:3: paths.checkout: paths has no key checkout. Remove it. Its keys are "
        "state."
    ]


def test_the_first_repo_comes_first() -> None:
    """Order is kept: the first entry is the default repo."""
    data = minimal()
    data["repos"] = [repo(id="web", path="~/web"), repo()]
    assert [entry.id for entry in HorkosConfig.model_validate(data).repos] == ["web", "shop"]
