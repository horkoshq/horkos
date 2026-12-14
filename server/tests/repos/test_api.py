"""GET /api/repos, which needs the access token like every route, and the repos' report in the
log when the server starts."""

from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest

from horkos.ledger import LedgerStore
from horkos.server import ServerContext, create_app
from horkos.server.repo_routes import report_repos
from tests.log_kit import Logs
from tests.repos.kit import Scene, entry, git, loaded, registry
from tests.server.kit import VERSION, client_for, sessions_for


@pytest.fixture
def ledgers() -> Iterator[list[LedgerStore]]:
    opened: list[LedgerStore] = []
    yield opened
    for each in opened:
        if not each.closed:  # The app's cleanup closes it once it ran.
            each.close()


def app_for(folder: Path, repos: list[dict[str, object]], ledgers: list[LedgerStore]) -> object:
    ledger = LedgerStore.create(folder / "ledger.db")
    ledgers.append(ledger)
    context = ServerContext(loaded(folder, repos), ledger, lambda: 0, VERSION)
    return create_app(context, sessions_for(context))


@pytest.mark.asyncio
async def test_api_repos_needs_the_token(
    scene: Scene, tmp_path: Path, ledgers: list[LedgerStore]
) -> None:
    """Without the access token: 401, and nothing about the repos."""
    app = app_for(tmp_path, [entry("shop", scene.clone)], ledgers)
    async with client_for(app, token=False) as client:  # type: ignore[arg-type]
        response = await client.get("/api/repos")
        body = await response.text()
    assert response.status == 401
    assert "shop" not in body
    assert str(scene.clone) not in body


@pytest.mark.asyncio
async def test_api_repos_returns_describe(
    scene: Scene, tmp_path: Path, ledgers: list[LedgerStore]
) -> None:
    """With the token: each repo as describe() gives it, checks included, read afresh."""
    repos = [entry("shop", scene.clone, github="acme/commerce"), entry("infra", tmp_path / "gone")]
    app = app_for(tmp_path, repos, ledgers)
    expected = registry(tmp_path, repos).describe()
    async with client_for(app) as client:  # type: ignore[arg-type]
        first = await (await client.get("/api/repos")).json()
        git(scene.clone, "remote", "set-head", "origin", "--delete")
        second = await (await client.get("/api/repos")).json()
    assert first == {"repos": expected}
    assert [repo["status"] for repo in first["repos"]] == ["ok", "problem"]
    assert second["repos"][0]["status"] == "problem"  # Each request reads git again.


def test_the_start_up_report(scene: Scene, tmp_path: Path) -> None:
    """repos.loaded with the ids, the default and the count; repos.check_problem per problem."""
    token = "ghp_" + "b2" * 18
    git(scene.clone, "remote", "set-url", "origin", f"https://{token}@github.com/acme/x.git")
    found = registry(tmp_path, [entry("shop", scene.clone, github="acme/commerce"),
                                entry("infra", tmp_path / "gone"),
                                entry("notes", scene.headless)])  # fmt: skip
    logs = Logs(tmp_path / "logs")
    report_repos(found)
    loaded_record = logs.one("repos.loaded")
    assert loaded_record["message"] == (
        "Read 3 repos: shop, infra, notes. The default is shop; 2 problems."
    )
    assert loaded_record["fields"] == {"repos": ["shop", "infra", "notes"], "default": "shop",
                                       "problems": 2}  # fmt: skip
    problems = logs.events("repos.check_problem")
    fields = [cast(dict[str, object], each["fields"]) for each in problems]
    assert [(each["repo"], each["check"]) for each in fields] == [
        ("infra", "path"), ("notes", "push-branch")
    ]  # fmt: skip
    assert problems[0]["message"] == (
        f"Repo infra: {tmp_path / 'gone'} doesn't exist. Fix: clone it there, or correct the path."
    )
    assert problems[0]["level"] == "warning"
    assert token not in logs.text


def test_a_clean_start_says_no_problems(scene: Scene, tmp_path: Path) -> None:
    """One repo, nothing wrong: one record, and no check_problem."""
    logs = Logs(tmp_path / "logs")
    report_repos(registry(tmp_path, [entry("shop", scene.clone)]))
    assert (
        logs.one("repos.loaded")["message"]
        == "Read 1 repo: shop. The default is shop; no problems."
    )
    assert logs.events("repos.check_problem") == []
