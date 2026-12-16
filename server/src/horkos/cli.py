"""The `horkos` command line. Subcommands are added to `app`.

A bare `horkos` prints the home screen. Every app is made with `horkos.output.new_app`, so help is
plain text and Typer never prints Rich panels or pretty exceptions.
"""

import os
from typing import Annotated

import typer

from horkos import __version__
from horkos.access.commands import register as register_access
from horkos.backups.cli import register as register_backups
from horkos.checks.cli import check_app
from horkos.config.commands import config_app
from horkos.engines.fake.commands import fake_app
from horkos.files.cli import register as register_files
from horkos.hooks_cli import hooks_app
from horkos.ledger.commands import ledger_app
from horkos.logs.commands import register as register_logs
from horkos.output import (
    AsciiOption,
    ColorOption,
    Console,
    JsonOption,
    QuietOption,
    merge_settings,
    new_app,
    store_settings,
)
from horkos.output.home import show_home
from horkos.repos.cli import register as register_repos
from horkos.rooms.cli import register as register_rooms
from horkos.sample.commands import sample_app
from horkos.secrets.commands import secret_app
from horkos.server.commands import register as register_serve
from horkos.server.stop_command import register as register_stop
from horkos.state.commands import state_app
from horkos.templates.commands import roles_app
from horkos.threads.cli import register as register_threads

app = new_app(
    "horkos",
    "Horkos: a control room for coding agents.",
    invoke_without_command=True,
)
app.add_typer(config_app, name="config")
register_repos(app)
register_rooms(app)
register_threads(app)
register_files(app)
app.add_typer(roles_app, name="roles")
app.add_typer(check_app, name="check")
app.add_typer(hooks_app, name="hooks")
app.add_typer(ledger_app, name="ledger")
app.add_typer(state_app, name="state")
app.add_typer(secret_app, name="secret")
app.add_typer(fake_app, name="fake")
app.add_typer(sample_app, name="sample")
register_serve(app)
register_stop(app)
register_access(app)
register_logs(app)
register_backups(app)


def version_callback(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit


@app.callback()
def root(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Print the version and exit.",
            callback=version_callback,
            is_eager=True,
        ),
    ] = False,
    color: ColorOption = None,
    ascii_flag: AsciiOption = False,
    json_flag: JsonOption = False,
    quiet: QuietOption = False,
) -> None:
    """Horkos: a control room for coding agents. Run horkos alone to see the commands."""
    settings = merge_settings(None, color, ascii_flag, json_flag, quiet)
    store_settings(ctx, settings)
    if ctx.invoked_subcommand is None:
        show_home(Console(settings), __version__, os.environ)


def main() -> None:
    """Run the command line. This is the `horkos` console script."""
    # On Windows, Typer would otherwise expand `~`, `$VAR`, `%VAR%` and globs in every argument,
    # as no shell there does: a commit title holding `$HOME` would be checked with the path.
    app(windows_expand_args=False)
