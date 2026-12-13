"""Adds horkos backup, its verify, show and list, and horkos restore to the root app.

They're registered here, apart from the modules that define them, because verify, show and list
share commands.py's options, so commands.py can't import them back. The command modules are
imported inside register: importing them at the top of cli.py would register the ledger's
commands, which they use, before the commands cli.py lists first, and change the home screen.
"""

import typer


def register(app: typer.Typer) -> None:
    """Add horkos backup and horkos restore to the root app, and both to the home screen."""
    from horkos.backups.check_commands import list_command, verify_command
    from horkos.backups.commands import backup_app
    from horkos.backups.restore_command import register as register_restore
    from horkos.backups.show import show_command
    from horkos.output import EVERY_DAY, command
    from horkos.output.commands import HomeCommand, add_home_command

    command(backup_app, "verify", help="Run every check on a backup, and name the first that "
            "fails. An encrypted one needs its passphrase or key.")(verify_command)  # fmt: skip
    command(backup_app, "show", help="Say what a backup holds: when it was made, its project, "
            "its events, and the config snapshot, which --config DIR writes out to compare.")(
        show_command
    )  # fmt: skip
    command(backup_app, "list", help="List the backups, newest first, without decrypting any. "
            "--verify checks each.")(list_command)  # fmt: skip
    app.add_typer(backup_app, name="backup")
    add_home_command(HomeCommand("horkos backup", "Make a verified backup", EVERY_DAY))
    register_restore(app)
