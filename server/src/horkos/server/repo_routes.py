"""GET /api/repos, and the repos' report at the server's start.

    GET /api/repos   token or session   {"repos": [...]}: each repo as RepoRegistry.describe()
                                        gives it, with every check's status

The registry is built once, from the config the server started with, and put on the app under
REPOS. Each request inspects every repo again, in a thread, read-only and offline: a fetch or a
new worktree shows at once. P1.3-5 will add the route to the OpenAPI document.

At start, report_repos logs repos.loaded, then repos.check_problem for each problem, with its
fix. The server starts anyway: no agent runs yet. From P1.8, agents won't start in a repo with a
problem. No record holds a remote URL's credentials: inspect strips them first.
"""

import asyncio

from aiohttp import web

from horkos.logs import event
from horkos.repos import RepoRegistry, inspect_all

REPOS = web.AppKey("horkos.repos", RepoRegistry)
ROUTE = "/api/repos"


async def list_repos(request: web.Request) -> web.Response:
    registry = request.app[REPOS]
    facts = await asyncio.to_thread(inspect_all, registry)
    return web.json_response({"repos": registry.describe(facts)})


def add_repo_routes(app: web.Application) -> None:
    app.router.add_get(ROUTE, list_repos)


def report_repos(registry: RepoRegistry) -> None:
    """Log the repos the server read, and each problem horkos repos check would name."""
    facts = inspect_all(registry)
    problems = [(each.repo, finding) for each in facts for finding in each.problems]
    ids = list(registry.ids())
    count = f"{len(problems) or 'no'} problem{'' if len(problems) == 1 else 's'}"
    event(
        "repos.loaded",
        f"Read {len(ids)} repo{'' if len(ids) == 1 else 's'}: {', '.join(ids)}. The default is "
        f"{registry.default.id}; {count}.",
        repos=ids,
        default=registry.default.id,
        problems=len(problems),
    )
    for repo, finding in problems:
        event(
            "repos.check_problem",
            f"Repo {repo.id}: {finding.message} Fix: {finding.fix}",
            repo=repo.id,
            check=finding.check,
            fix=finding.fix,
        )
