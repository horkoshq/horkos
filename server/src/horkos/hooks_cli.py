"""The `horkos hooks` commands, which Claude Code runs as hooks for contributors to this repo.

They are set up in `.claude/settings.json` and are not meant to be run by hand, so the home screen
doesn't list them.
"""

from pathlib import Path

import typer

from horkos.checks import line_cap_hook
from horkos.checks.lines import MAX_LINES
from horkos.output import new_app

# Not listed on the home screen, and without the shared output options: these commands are run by
# Claude Code, and their input and output are a contract with it.
hooks_app = new_app(
    "hooks",
    "Hooks that Claude Code runs while contributors work in this repository. Claude Code runs "
    "them as set up in .claude/settings.json; they are not meant to be run by hand.",
    no_args_is_help=True,
)


@hooks_app.command(
    "line-cap",
    help=(
        f"Refuse a Write or Edit that would leave a file over {MAX_LINES} lines, before it is "
        f"written. Meant to be run by Claude Code as a PreToolUse hook, not by hand: it reads the "
        f"hook payload as JSON on standard input and prints its decision as JSON."
    ),
)
def line_cap_command() -> None:
    # `uv --directory server` runs this in server/, inside the project's checkout.
    decision = line_cap_hook.run(typer.get_binary_stream("stdin"), Path.cwd())
    if decision.stdout:
        typer.echo(decision.stdout)
    if decision.stderr:
        typer.echo(decision.stderr, err=True)
    raise typer.Exit(decision.exit_code)
