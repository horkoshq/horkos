"""The `horkos ledger` commands: list, show, stats, export, path and check, which only read,
and migrate, the one that writes.

The commands that read open the ledger read-only and take no lock, so they work while the room
server writes, and can never change it. migrate backs the ledger up before it changes the schema,
holding the state folder's lock (horkos.state), so it's refused while the server runs. The
commands live here so the library in horkos.ledger stays free of Typer. cli.py adds ledger_app to
the root app.
"""

from horkos.ledger.commands.check import check_command
from horkos.ledger.commands.export import export_command
from horkos.ledger.commands.list import list_command
from horkos.ledger.commands.migrate import migrate_command
from horkos.ledger.commands.path import path_command
from horkos.ledger.commands.show import show_command
from horkos.ledger.commands.stats import stats_command
from horkos.output import HISTORY, command, new_app

ledger_app = new_app(
    "ledger",
    "Read the ledger, the record of everything that happened in the room: list events, show "
    "one, count them, export them as JSON Lines, print the file's path, or check it. migrate "
    "updates an older ledger, after a backup; nothing else here writes.",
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
    help="Show one event in full, with its payload, as recorded. --current shows it upcast to "
    "its type's latest version.",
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
    "output or a file, as recorded, or upcast with --current. The same ledger gives the same "
    "bytes every time.",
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
command(
    ledger_app,
    "check",
    help="Check the ledger, read-only: SQLite's integrity check, then its version, its tables, "
    "triggers, indexes and views, and the rules its events keep. Exit 1 on any problem.",
    group=HISTORY,
    description="Check the ledger for damage",
)(check_command)
command(
    ledger_app,
    "migrate",
    help="Update an older ledger to the schema this Horkos uses: show the steps, ask, back the "
    "ledger up and check the backup, then run each step. It takes the state folder's lock, so "
    "it's refused while the room server runs. --check only says whether it's needed.",
    group=HISTORY,
    description="Update an older ledger, after a backup",
)(migrate_command)

__all__ = ["ledger_app"]
