"""Adds horkos files and horkos files check to the root app and the home screen.

horkos files, a read like horkos read, is under Every day; horkos files check is under Checks,
beside horkos repos check. Registered here, apart from their modules, as horkos threads is, so
each module stays free of the others' registration.
"""

import typer


def register(app: typer.Typer) -> None:
    """Add horkos files and horkos files check to the root app, and the home screen."""
    from horkos.files.check_command import check_command
    from horkos.files.commands import files_app
    from horkos.output import CHECKS, EVERY_DAY, command
    from horkos.output.commands import HomeCommand, add_home_command

    add_home_command(HomeCommand("horkos files", "List a room's files and its usage", EVERY_DAY))
    command(files_app, "check", help="Check every file the ledger records against the store, "
            "read-only, with the server running or not. A missing or damaged file is a problem, "
            "shown with every id that names it, and exits 1; stored files no record names and "
            "uploads in progress are notes. --quick checks presence and size only, reading no "
            "bytes. Example: horkos files check --quick", group=CHECKS,
            description="Check every recorded file is whole")(check_command)  # fmt: skip
    app.add_typer(files_app, name="files")
