"""horkos repos add and remove: what add reads for you, its diff, its refusals, comments kept,
and remove refusing the last repo."""

import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from tests.repos.kit import ROLE, Scene, git

runner = CliRunner()

CONFIG = """\
# Acme's room.
version: 2
project:
  name: Acme
operator:
  name: Dana Ortiz
  handle: dana
repos:
  # The shop: every agent works here.
  - id: shop
    path: {shop}  # Dana's clone.
agents:
  - id: reviewer
    role: roles/reviewer.md
"""


@pytest.fixture(autouse=True)
def room(tmp_path: Path, scene: Scene, monkeypatch: pytest.MonkeyPatch) -> Path:
    """horkos.yaml listing the scene's fork as shop, in the test's folder; home is the scene."""
    for name in list(os.environ):
        if name.upper().startswith("HORKOS_") and name.upper() != "HORKOS_STATE_HOME":
            monkeypatch.delenv(name)
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.setenv("HOME", str(scene.root))
    monkeypatch.setenv("USERPROFILE", str(scene.root))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "roles").mkdir()
    (tmp_path / ROLE).write_text("You review.\n", encoding="utf-8")
    (tmp_path / "horkos.yaml").write_text(CONFIG.format(shop="~/fork"), encoding="utf-8")
    return tmp_path / "horkos.yaml"


def run(*args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["--color=never", "--ascii", "repos", *args])
    return result.exit_code, result.stdout, result.stderr


def test_add_reads_the_id_github_and_push_branch(scene: Scene, room: Path) -> None:
    """The id from the folder, github from a github.com remote, push_branch left to the remote."""
    code, out, err = run("add", str(scene.clone), "--yes")
    assert code == 0, err
    assert "+  - id: acme-commerce\n+    path: ~/acme-commerce\n+    github: acme/commerce\n" in out
    assert "Inspection\n[ok] acme-commerce   " in out
    assert out.endswith(
        "Added acme-commerce to repos in horkos.yaml. A running server reads it at its next "
        "start.\n"
    )
    text = room.read_text(encoding="utf-8")
    assert (
        "  # The shop: every agent works here.\n  - id: shop\n    path: ~/fork  # Dana's clone.\n"
        in text
    )
    assert text.index("id: acme-commerce") > text.index("id: shop")
    assert text.endswith("    role: roles/reviewer.md\n")


def test_add_takes_what_it_is_given(scene: Scene, room: Path) -> None:
    """--id, --github, --remote, --push-branch and --review are written as given."""
    code, _, err = run("add", str(scene.clone), "--id", "web", "--github", "acme/web",
                       "--push-branch", "dev", "--review", "plain", "--yes")  # fmt: skip
    assert code == 0, err
    assert (
        "  - id: web\n    path: ~/acme-commerce\n    github: acme/web\n    push_branch: dev\n"
        "    review: plain\n"
    ) in room.read_text(encoding="utf-8")


def test_add_reads_no_github_from_another_host(scene: Scene, room: Path) -> None:
    """A remote that isn't on github.com leaves github unset."""
    git(scene.clone, "remote", "set-url", "origin", "https://ghe.acme.example/acme/commerce.git")
    assert run("add", str(scene.clone), "--yes")[0] == 0
    assert "github" not in room.read_text(encoding="utf-8").split("id: acme-commerce")[1]


def test_add_shows_a_problem_it_can_still_write(scene: Scene, room: Path) -> None:
    """A clone that hasn't recorded its remote's default is added, with the problem shown."""
    code, out, _ = run("add", str(scene.headless), "--yes")
    assert code == 0
    assert "push_branch isn't set and this clone doesn't know origin's default branch." in out


@pytest.mark.parametrize(
    ("where", "message"),
    [
        ("sub", "is inside the repository"),
        ("remote", "is a bare repository."),
        ("missing", "doesn't exist."),
    ],
)
def test_add_refuses_what_isnt_the_top_of_a_working_tree(
    scene: Scene, room: Path, where: str, message: str
) -> None:
    """A folder inside a clone, a bare repository or no folder at all: refused, nothing written."""
    (scene.clone / "sub").mkdir()
    path = {"sub": scene.clone / "sub", "remote": scene.remote, "missing": scene.root / "x"}[where]
    before = room.read_text(encoding="utf-8")
    code, _, err = run("add", str(path), "--yes")
    assert code == 1
    assert message in err
    assert "code: repos.cant-add" in err
    assert room.read_text(encoding="utf-8") == before


def test_add_refuses_a_repository_listed_already(scene: Scene, room: Path) -> None:
    """The same repository under another path, or one of its worktrees: refused."""
    assert run("add", str(scene.clone), "--yes")[0] == 0
    for path in (scene.worktree, scene.root / "wt" / ".." / "acme-commerce"):
        code, _, err = run("add", str(path), "--yes")
        assert code == 1
        assert "is the repository acme-commerce lists already" in err


def test_add_warns_about_a_worktree_of_an_unlisted_clone(scene: Scene, room: Path) -> None:
    """A worktree of a clone that isn't listed is added, with the warning shown."""
    code, out, _ = run("add", str(scene.worktree), "--yes")
    assert code == 0
    assert "is a worktree of" in out


def test_add_refuses_an_id_or_slug_taken(scene: Scene, room: Path) -> None:
    """The config's own rules refuse a duplicate id or GitHub name, and nothing is written."""
    code, out, _ = run("add", str(scene.clone), "--id", "shop", "--yes")
    assert code == 3
    assert "have the same id, shop" in out


def test_add_asks_first_and_writes_nothing_when_declined(scene: Scene, room: Path) -> None:
    """Without --yes and with no terminal, it refuses to guess."""
    before = room.read_text(encoding="utf-8")
    code, out, _ = run("add", str(scene.clone), "--json")
    assert code == 2
    assert "pass --yes to apply the changes." in out
    assert room.read_text(encoding="utf-8") == before


def test_remove_deletes_the_entry_and_names_the_new_default(scene: Scene, room: Path) -> None:
    """Removing the default says which repo is the default now."""
    assert run("add", str(scene.clone), "--yes")[0] == 0
    code, out, _ = run("remove", "shop", "--yes")
    assert code == 0
    assert (
        "Removed shop from repos in horkos.yaml. It was the default repo; acme-commerce is now."
        in out
    )
    text = room.read_text(encoding="utf-8")
    assert "id: shop" not in text
    assert "# Acme's room.\n" in text


def test_remove_of_another_repo(scene: Scene, room: Path) -> None:
    """Removing a repo that isn't the default says nothing about the default."""
    assert run("add", str(scene.clone), "--yes")[0] == 0
    code, out, _ = run("remove", "acme-commerce", "--yes")
    assert code == 0
    assert "default" not in out.splitlines()[-1]


def test_remove_refuses_the_last_repo(room: Path) -> None:
    """repos needs at least one entry."""
    code, _, err = run("remove", "shop", "--yes")
    assert code == 1
    assert "error: shop is the only repo, and repos needs at least one." in err
    assert "code: repos.last-repo" in err


def test_remove_refuses_an_unknown_id(room: Path) -> None:
    """An id that isn't there lists those that are."""
    code, _, err = run("remove", "shpo", "--yes")
    assert code == 1
    assert "No repo has the id shpo. The repos are: shop." in err
