"""The conformance cases for the repos and paths sections: each key's valid values and each rule
broken. CASES in cases.py takes these in place, so the corpus stays one list."""

from typing import Any

from tests.config.examples import minimal
from tests.config.schema.case_kit import REMOVE, Case, bad, ok, setting

SHOP = {"id": "shop", "path": "~/src/acme-commerce"}
INFRA = {"id": "infra", "path": "~/src/acme-infra"}


def repos(*items: dict[str, Any]) -> dict[str, Any]:
    return setting("repos", list(items))


def entry(key: str, value: object) -> dict[str, Any]:
    """The minimal config with one repo, whose `key` is `value`."""
    return repos(SHOP | {key: value})


def good(name: str, key: str, value: object) -> Case:
    return ok(f"repo {name}", f"repos[].{key}", entry(key, value))


def wrong(name: str, key: str, value: object) -> Case:
    return bad(f"repo {name}", f"repos[].{key}", entry(key, value))


REPOS_CASES: list[Case] = [
    # repos
    bad("no repos", "repos", setting("repos", REMOVE)),
    bad("empty repos", "repos", repos()),
    bad("repos is a mapping", "repos", setting("repos", SHOP)),
    ok(
        "three repos", "repos repos[].id repos[].path", repos(SHOP, INFRA, {"id": "x", "path": "x"})
    ),
    bad("unknown repo key", "repos", repos(SHOP | {"branch": "main"})),
    bad(
        "two repos with one id",
        "repos[].id",
        repos(SHOP, INFRA | {"id": "shop"}),
        cant_express="unique-repos",
    ),
    bad(
        "two repos with one path",
        "repos[].path",
        repos(SHOP, INFRA | {"path": SHOP["path"]}),
        cant_express="unique-repos",
    ),
    bad(
        "two repos with one github in different cases",
        "repos[].github",
        repos(SHOP | {"github": "acme/shop"}, INFRA | {"github": "Acme/Shop"}),
        cant_express="unique-repos",
    ),
    ok(
        "two repos on one owner",
        "repos[].github",
        repos(SHOP | {"github": "acme/shop"}, INFRA | {"github": "acme/infra"}),
    ),
    # id
    bad("no repo id", "repos[].id", repos({"path": "x"})),
    wrong("id in capitals", "id", "Shop"),
    wrong("id with a space", "id", "my shop"),
    good("id with hyphens", "id", "acme-shop-2"),
    # path
    bad("no repo path", "repos[].path", repos({"id": "shop"})),
    wrong("empty path", "path", ""),
    good("absolute path", "path", "/srv/acme"),
    good("relative path", "path", "../acme"),
    good("windows path", "path", "C:\\Users\\Dana Ortiz\\src\\café"),
    wrong("path is a number", "path", 3),
    # github
    good("github", "github", "acme/commerce"),
    good("github null", "github", None),
    good("github with dots and underscores", "github", "Acme-Labs/acme_web.site"),
    good("github owner of 39 characters", "github", "a" * 39 + "/x"),
    wrong("github owner of 40 characters", "github", "a" * 40 + "/x"),
    good("github name of 100 characters", "github", "acme/" + "x" * 100),
    wrong("github name of 101 characters", "github", "acme/" + "x" * 101),
    wrong("github with no slash", "github", "acme"),
    wrong("github with two slashes", "github", "acme/web/site"),
    wrong("github as a URL", "github", "https://github.com/acme/web"),
    wrong("github with .git", "github", "acme/web.git"),
    wrong("github with .GIT", "github", "acme/web.GIT"),
    wrong("github owner with a double hyphen", "github", "ac--me/web"),
    wrong("github owner starting with a hyphen", "github", "-acme/web"),
    wrong("github owner with an underscore", "github", "acme_labs/web"),
    wrong("github name ..", "github", "acme/.."),
    wrong("github name with a space", "github", "acme/my web"),
    # remote
    good("remote upstream", "remote", "upstream"),
    good("remote with a slash", "remote", "team/mirror"),
    wrong("empty remote", "remote", ""),
    wrong("remote starting with a hyphen", "remote", "-x"),
    wrong("remote with a space", "remote", "my remote"),
    wrong("remote with ..", "remote", "a..b"),
    wrong("remote ending in .lock", "remote", "origin.lock"),
    # push_branch
    good("push_branch main", "push_branch", "main"),
    good("push_branch with a slash", "push_branch", "release/2.1"),
    good("push_branch null", "push_branch", None),
    wrong("push_branch HEAD", "push_branch", "HEAD"),
    wrong("push_branch starting with a hyphen", "push_branch", "-dev"),
    wrong("push_branch with a space", "push_branch", "my branch"),
    wrong("push_branch with ..", "push_branch", "a..b"),
    wrong("push_branch ending with a dot", "push_branch", "dev."),
    wrong("push_branch ending with .lock", "push_branch", "dev.lock"),
    wrong("push_branch with @{", "push_branch", "dev@{1}"),
    wrong("push_branch with a colon", "push_branch", "a:b"),
    wrong("push_branch with //", "push_branch", "a//b"),
    wrong("push_branch with a part starting with a dot", "push_branch", "a/.b"),
    wrong("push_branch is a number", "push_branch", 2),
    # review
    good("review by-hash", "review", "by-hash"),
    good("review plain", "review", "plain"),
    wrong("review strict", "review", "strict"),
    wrong("review true", "review", True),
    # paths
    ok("no paths", "paths", minimal()),
    bad("paths.checkout, from version 1", "paths", setting("paths.checkout", "~/code/acme")),
    ok("state set", "paths.state", setting("paths.state", "~/state/acme")),
    ok("state null", "paths.state", setting("paths.state", None)),
    bad("empty state", "paths.state", setting("paths.state", "")),
    bad("state is a number", "paths.state", setting("paths.state", 3)),
]
