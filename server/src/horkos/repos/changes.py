"""horkos repos add and remove: change the repos in horkos.yaml through the config writer.

add inspects the folder first and refuses one that isn't the top of a working tree, or that is
a repository repos lists already, under any path or through a worktree. It fills in what it can
read: the id from the folder's name, github from a github.com remote, and it leaves push_branch
unset when the clone knows the remote's default. Then it shows the diff and the inspection,
asks (--yes answers), and writes, keeping the file's comments. horkos init (P1.16-1) will add
repos the same way. remove refuses the last repo; from P2.5-1 it will also refuse a repo that
open work uses.
"""

from pathlib import Path
from typing import Annotated

import typer

from horkos.config import DeleteKey, KeyPath, SetValue, github_problem
from horkos.config.commands import ConfigOption, change
from horkos.output import Console, YesOption
from horkos.repos.commands import finding_items, read
from horkos.repos.errors import RepoError
from horkos.repos.inspect import RepoFacts, inspect
from horkos.repos.location import same_folder
from horkos.repos.naming import suggest_id, written_path
from horkos.repos.registry import Repo, RepoRegistry, shown_path
from horkos.repos.urls import parse_remote_url

FATAL = {"path", "repository", "top", "git"}
"""The checks whose problem means the folder isn't a clone to add."""
RESTART = "A running server reads it at its next start."


def _opt(flag: str, text: str) -> object:
    return typer.Option(flag, help=text, show_default=False)


IdOption = Annotated[str | None, _opt("--id", "The repo's id. Default: from the folder's name.")]
GitHubOption = Annotated[
    str | None, _opt("--github", "owner/name on GitHub. Default: from a github.com remote.")
]
RemoteOption = Annotated[str, typer.Option("--remote", help="The remote work is pushed to.")]
BranchOption = Annotated[
    str | None, _opt("--push-branch", "The branch pushes land on. Default: the remote's default.")
]
ReviewOption = Annotated[str, typer.Option("--review", help="by-hash or plain.")]
PathArgument = Annotated[Path, typer.Argument(help="Your clone's top folder.", show_default=False)]
IdArgument = Annotated[
    str, typer.Argument(help="The id of the repo to remove.", show_default=False)
]


def add_command(
    out: Console,
    path: PathArgument,
    repo_id: IdOption = None,
    github: GitHubOption = None,
    remote: RemoteOption = "origin",
    push_branch: BranchOption = None,
    review: ReviewOption = "by-hash",
    config: ConfigOption = None,
    yes: YesOption = False,
) -> None:
    _, registry, facts = read(out, config)
    folder = path.expanduser().absolute()
    chosen = repo_id or suggest_id(folder, registry.ids())
    mode = "plain" if review == "plain" else "by-hash"
    where = shown_path(folder, registry.home)
    probe = Repo(chosen, folder, str(path), where, github, remote, push_branch, mode,
                 is_default=False)  # fmt: skip
    found = inspect(probe, registry)
    _refuse_unusable(out, found)
    _refuse_listed(out, found, facts)
    values: dict[str, str] = {"id": chosen}
    values["path"] = written_path(folder, registry.home)
    address = parse_remote_url(found.remote_url or "")
    if github is None and address and address.host == "github.com":
        github = address.slug if github_problem(address.slug) is None else None
    extra = {
        "github": github,
        "remote": None if remote == "origin" else remote,
        "push_branch": push_branch,
        "review": None if review == "by-hash" else review,
    }
    values |= {key: value for key, value in extra.items() if value is not None}
    key = KeyPath(("repos", len(registry)))
    change(out, config, (SetValue(key, values),), yes, checks=lambda: _show(out, found),
           done=lambda file: f"Added {values['id']} to repos in {file}. {RESTART}",
           unchanged=lambda file: f"{file} already lists it.")  # fmt: skip


def _refuse_unusable(out: Console, found: RepoFacts) -> None:
    for each in found.problems:
        if each.check in FATAL:
            out.fail(each.message, each.fix, error_code="repos.cant-add")


def _refuse_listed(out: Console, found: RepoFacts, facts: list[RepoFacts]) -> None:
    """Refuse a repository an entry lists already. A folder with no common dir was refused as
    unusable before this runs."""
    mine = found.common_dir
    for each in facts:
        theirs = each.common_dir
        if mine is not None and theirs is not None and same_folder(theirs, mine):
            out.fail(
                f"{found.repo.shown} is the repository {each.repo.id} lists already, at "
                f"{each.repo.shown}.",
                "keep that entry: each repository is listed once.",
                error_code="repos.cant-add",
            )


def _show(out: Console, found: RepoFacts) -> None:
    out.heading("Inspection")
    out.items(finding_items(found, ok=True))


def remove_command(
    out: Console, repo_id: IdArgument, config: ConfigOption = None, yes: YesOption = False
) -> None:
    _, registry, _ = read(out, config)
    try:
        repo = registry.get(repo_id)
    except RepoError as error:
        out.fail(error.what, error.fix, error_code=error.code)
    if len(registry) == 1:
        out.fail(
            f"{repo.id} is the only repo, and repos needs at least one.",
            "add the repository that replaces it first, with horkos repos add.",
            error_code="repos.last-repo",
        )
    index = registry.ids().index(repo.id)
    after = _default_note(registry, repo)
    change(out, config, (DeleteKey(KeyPath(("repos", index))),), yes,
           done=lambda file: f"Removed {repo.id} from repos in {file}.{after} {RESTART}",
           unchanged=lambda file: f"{file} doesn't list {repo.id}.")  # fmt: skip


def _default_note(registry: RepoRegistry, repo: Repo) -> str:
    if not repo.is_default:
        return ""
    return f" It was the default repo; {registry.ids()[1]} is now."
