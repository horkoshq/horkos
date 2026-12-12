"""The `horkos ledger` commands: list, show, stats, export and path. All of them only read.

They open the ledger read-only, so they work while the room server writes, and can never change
it. The commands live here so the library in horkos.ledger stays free of Typer. cli.py adds
ledger_app to the root app.
"""

from horkos.ledger.commands.export import export_command
from horkos.ledger.commands.list import list_command
from horkos.ledger.commands.path import path_command
from horkos.ledger.commands.show import show_command
from horkos.ledger.commands.stats import stats_command
from horkos.output import HISTORY, command, new_app

ledger_app = new_app(
    "ledger",
    "Read the ledger, the record of everything that happened in the room: list events, show "
    "one, count them, export them as JSON Lines, or print the file's path. Nothing here writes.",
    no_args_is_help=True,
)

command(
    ledger_app,
    "list",
    help="List the ledger's events, newest first, a page at a time. Filter by stream, type, "
    "actor and time; --before takes the cursor for the next page, and --follow shows new "
    "events as they're recorded.",
    group=HISTORY,
    description="List the room's events, newest first",
)(list_command)
command(
    ledger_app,
    "show",
    help="Show one event in full, with its payload.",
    group=HISTORY,
    description="Show one event in full",
    usage="horkos ledger show <seq>",
)(show_command)
command(
    ledger_app,
    "stats",
    help="Count the ledger's events, by type, with the first and last times and the file's size.",
    group=HISTORY,
    description="Count events by type",
)(stats_command)
command(
    ledger_app,
    "export",
    help="Write the ledger's events as JSON Lines, one per line, oldest first, to standard "
    "output or a file. The same ledger gives the same bytes every time.",
    group=HISTORY,
    description="Export events as JSON Lines",
)(export_command)
command(
    ledger_app,
    "path",
    help="Print the path of the ledger file, to open it read-only in other tools.",
    group=HISTORY,
    description="Print the ledger file's path",
)(path_command)

__all__ = ["ledger_app"]
