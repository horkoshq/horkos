"""Adds horkos repos, its check, add and remove to the root app and the home screen.

horkos repos lists, as horkos config models does, so it's under Get started with add and
remove, which set the room up; check is under Checks, beside horkos config validate. The
commands are registered here, apart from their modules, since changes imports commands.
"""

import typer

from horkos.repos.commands import check_command, repos_app


def register(app: typer.Typer) -> None:
    """Add horkos repos and its commands to the root app, and to the home screen."""
    from horkos.output import CHECKS, GET_STARTED, command
    from horkos.output.commands import HomeCommand, add_home_command
    from horkos.repos.changes import add_command, remove_command

    add_home_command(HomeCommand("horkos repos", "List the repositories and their status",
                                 GET_STARTED))  # fmt: skip
    command(repos_app, "check", help="Check every repo: its folder, remote and push branch, "
            "read-only and offline. Exits 1 on a problem; --strict fails on a warning too.",
            group=CHECKS, description="Check each repo's folder, remote and push branch")(
        check_command
    )  # fmt: skip
    command(repos_app, "add", help="Add a clone to repos in horkos.yaml: reads its id, GitHub "
            "name and push branch, shows the change and the checks, then asks.",
            group=GET_STARTED, description="Add a repository the room works in",
            usage="horkos repos add <path>")(add_command)  # fmt: skip
    command(repos_app, "remove", help="Remove a repo from repos in horkos.yaml. Refuses the "
            "last one; from P2.5-1 it also refuses a repo that open work uses.",
            group=GET_STARTED, description="Remove a repository from the room",
            usage="horkos repos remove <id>")(remove_command)  # fmt: skip
    app.add_typer(repos_app, name="repos")
