"""The `horkos` command line. Subcommands are added to `app`."""

from typing import Annotated

import typer

from horkos import __version__
from horkos.checks.cli import check_app
from horkos.hooks_cli import hooks_app

app = typer.Typer(
    name="horkos",
    help="Horkos: a control room for coding agents.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(check_app, name="check")
app.add_typer(hooks_app, name="hooks")


def version_callback(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit


@app.callback()
def root(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Print the version and exit.",
            callback=version_callback,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Horkos: a control room for coding agents."""


def main() -> None:
    """Run the command line. This is the `horkos` console script."""
    app()
