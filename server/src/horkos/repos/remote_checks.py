"""The checks on a repo's remote and push branch, read from the clone, never from the network:
the remote exists, github matches its URL, the push branch is known, and it's fetched."""

from horkos.repos.findings import Collected
from horkos.repos.git import run_git
from horkos.repos.urls import parse_remote_url, strip_credentials


def check_remote(found: Collected) -> bool:
    remote = found.repo.remote
    code, url = found.git("remote", "get-url", remote)
    if code == 0:
        found.remote_url = strip_credentials(url)
        return found.ok("remote")
    names = sorted({ref.split("/")[2] for ref in _remote_refs(found) if ref.count("/") >= 3})
    heard = f" It has fetched from: {', '.join(names)}." if names else ""
    return found.stop(
        "remote",
        f"no remote {remote}",
        f"This clone has no remote named {remote}.{heard}",
        f"set remote to the one you push to, or add it: git remote add {remote} <url>.",
    )


def _remote_refs(found: Collected) -> list[str]:
    result = run_git(
        found.repo.path, "for-each-ref", "--format=%(refname)", "refs/remotes/",
        shown=found.repo.shown,
    )  # fmt: skip
    return result.stdout.splitlines()


def check_github(found: Collected) -> bool:
    github, remote, url = found.repo.github, found.repo.remote, found.remote_url or ""
    if github is None:
        return True
    address = parse_remote_url(url)
    if address is None:
        return found.warn(
            "github",
            "github not on the remote",
            f"github says {github} but {remote} points to {url}, which isn't on a GitHub host.",
            f"correct github, or remove it while {remote} isn't on GitHub.",
        )
    if address.slug.lower() != github.lower():
        return found.warn(
            "github",
            f"{remote} is {address.slug}",
            f"github says {github} but {remote} points to {address.slug}.",
            f"correct github, or {remote}'s URL with git remote set-url {remote} <url>.",
        )
    return found.ok("github")


def check_push_branch(found: Collected) -> bool:
    remote = found.repo.remote
    if found.repo.push_branch is not None:
        found.push_branch, found.push_branch_source = found.repo.push_branch, "config"
        return found.ok("push-branch")
    prefix = f"refs/remotes/{remote}/"
    code, target = found.git("symbolic-ref", "--quiet", f"{prefix}HEAD")
    if code != 0 or not target.startswith(prefix):
        return found.stop(
            "push-branch",
            "push branch unknown",
            f"push_branch isn't set and this clone doesn't know {remote}'s default branch.",
            f"run git remote set-head {remote} --auto, which asks the remote, or set push_branch.",
        )
    found.push_branch, found.push_branch_source = target.removeprefix(prefix), "remote default"
    return found.ok("push-branch")


def check_fetched(found: Collected) -> bool:
    remote, branch = found.repo.remote, found.push_branch
    ref = f"refs/remotes/{remote}/{branch}^{{commit}}"
    code, _ = found.git("rev-parse", "--verify", "--quiet", "--end-of-options", ref)
    if code != 0:
        return found.warn(
            "push-branch-fetched",
            f"{remote}/{branch} not fetched",
            f"{remote}/{branch} isn't in this clone yet.",
            f"run git fetch {remote}.",
        )
    return found.ok("push-branch-fetched")
