"""horkos repos and horkos repos check: the table, --json, the notes under it, and the check's
exit codes with and without --strict."""

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from tests.repos.kit import Scene, entry, write_config

runner = CliRunner()


@pytest.fixture(autouse=True)
def in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in list(os.environ):
        if name.upper().startswith("HORKOS_") and name.upper() != "HORKOS_STATE_HOME":
            monkeypatch.delenv(name)
    monkeypatch.setenv("COLUMNS", "1000")  # Wide enough that no temp path wraps the table.
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(*args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["--color=never", *args])
    return result.exit_code, result.stdout, result.stderr


def good(scene: Scene, tmp_path: Path) -> None:
    """Two repos with nothing wrong: the clone, and a plain one with push_branch dev."""
    shop = entry("shop", scene.clone, github="acme/commerce")
    write_config(tmp_path, [shop, entry("fork", scene.fork, push_branch="dev", review="plain")])


def broken(scene: Scene, tmp_path: Path) -> None:
    """One warning (an unfetched branch) and one problem (a missing clone)."""
    write_config(tmp_path, [entry("shop", scene.clone, push_branch="release"),
                            entry("infra", tmp_path / "acme-infra")])  # fmt: skip


def test_the_table_marks_the_default_and_each_push_branchs_source(
    scene: Scene, tmp_path: Path
) -> None:
    """One line per repo, the default marked, the remote's default branch said as such."""
    good(scene, tmp_path)
    code, out, _ = run("repos")
    assert code == 0
    lines = out.splitlines()
    assert lines[0].split() == ["id", "path", "github", "push", "branch", "review", "status"]
    assert lines[1].split() == ["shop", "(default)", str(scene.clone), "acme/commerce", "main",
                                "(remote", "default)", "by-hash", "ok"]  # fmt: skip
    assert lines[2].split() == ["fork", str(scene.fork), "-", "dev", "plain", "ok"]
    assert lines[-1] == "2 repos, all ok. The default is shop."


def test_each_warning_and_problem_is_given_under_the_table_with_its_fix(
    scene: Scene, tmp_path: Path
) -> None:
    """The status column names the worst finding; the notes give each one in full."""
    broken(scene, tmp_path)
    code, out, _ = run("repos", "--ascii")
    assert code == 0  # Listing never fails: horkos repos check does.
    lines = out.splitlines()
    assert lines[1].endswith("by-hash  [!] origin/release not fetched")
    assert lines[2].endswith("by-hash  [x] not found")
    assert "\n".join(lines[4:]) == (
        "Warnings and problems\n"
        "[!] shop    origin/release isn't in this clone yet.\n"
        "      fix: run git fetch origin.\n"
        f"[x] infra   {tmp_path / 'acme-infra'} doesn't exist.\n"
        "      fix: clone it there, or correct the path.\n"
        "\n"
        "2 repos: 1 problem, 1 warning. The default is shop."
    )


def test_json_gives_describe(scene: Scene, tmp_path: Path) -> None:
    """--json prints each repo as GET /api/repos does."""
    good(scene, tmp_path)
    code, out, _ = run("repos", "--json")
    document = json.loads(out)
    assert code == 0
    assert (document["command"], document["ok"], document["file"]) == (
        "horkos repos",
        True,
        "horkos.yaml",
    )
    assert [repo["id"] for repo in document["repos"]] == ["shop", "fork"]
    assert document["repos"][1]["push_branch"] == {"name": "dev", "source": "config"}


def test_a_config_that_doesnt_load_exits_3(tmp_path: Path) -> None:
    """horkos.yaml's own problems are listed as validate lists them."""
    (tmp_path / "horkos.yaml").write_text("version: 2\n", encoding="utf-8")
    code, out, err = run("repos")
    assert code == 3
    assert "fix: Add repos: at the top level." in out + err


def test_check_passes_with_no_problems(scene: Scene, tmp_path: Path) -> None:
    """Exit 0, an ok line per repo."""
    good(scene, tmp_path)
    code, out, _ = run("repos", "check", "--ascii")
    assert code == 0
    assert out == (f"[ok] shop   {scene.clone}\n[ok] fork   {scene.fork}\n\n2 repos, all ok.\n")


def test_check_fails_on_a_problem_and_lists_each(scene: Scene, tmp_path: Path) -> None:
    """Exit 1, each warning and problem with its fix, and a fix line at the end."""
    broken(scene, tmp_path)
    code, out, err = run("repos", "check", "--ascii")
    assert code == 1
    assert out == (
        "[!] shop    origin/release isn't in this clone yet.\n"
        "      fix: run git fetch origin.\n"
        f"[x] infra   {tmp_path / 'acme-infra'} doesn't exist.\n"
        "      fix: clone it there, or correct the path.\n"
    )
    assert err == (
        "error: 2 repos: 1 problem, 1 warning.\n"
        "fix: correct each one as its fix: line says, then run horkos repos check again.\n"
    )


def test_warnings_pass_unless_strict(scene: Scene, tmp_path: Path) -> None:
    """A warning alone passes; --strict, for CI, makes it fail."""
    write_config(tmp_path, [entry("shop", scene.clone, push_branch="release")])
    assert run("repos", "check")[0] == 0
    assert run("repos", "check", "--strict")[0] == 1


def test_check_json(scene: Scene, tmp_path: Path) -> None:
    """--json gives the items, the result and describe() in one document."""
    broken(scene, tmp_path)
    code, out, _ = run("repos", "check", "--json", "--strict")
    document = json.loads(out)
    assert code == 1
    assert document["ok"] is False
    assert document["strict"] is True
    assert [item["check"] for item in document["items"]] == ["push-branch-fetched", "path"]
    assert [repo["status"] for repo in document["repos"]] == ["warning", "problem"]


def test_credentials_in_a_remote_url_never_show(scene: Scene, tmp_path: Path) -> None:
    """A token in the remote's URL is in no output: not the table, not --json."""
    from tests.repos.kit import git

    token = "ghp_" + "a1" * 18
    git(scene.clone, "remote", "set-url", "origin", f"https://{token}@github.com/acme/shop.git")
    write_config(tmp_path, [entry("shop", scene.clone, github="acme/commerce")])
    outputs = [run("repos"), run("repos", "--json"), run("repos", "check"),
               run("repos", "check", "--json")]  # fmt: skip
    for _, out, err in outputs:
        assert token not in out
        assert token not in err
    assert "github says acme/commerce but origin points to acme/shop." in outputs[0][1]
    assert "https://github.com/acme/shop.git" in outputs[1][1]


def test_repos_is_on_the_home_screen(monkeypatch: pytest.MonkeyPatch) -> None:
    """horkos repos, add and remove under Get started; check under Checks."""
    _, out, _ = run()
    assert "horkos repos                   List the repositories and their status" in out
    assert "horkos repos add <path>" in out
    assert "horkos repos remove <id>" in out
    checks = out[out.index("Checks") :]
    assert "horkos repos check" in checks
