"""Adds horkos rooms and its commands to the root app and the home screen.

horkos rooms is under Every day, with show and the changes beside it; the changes reach the
server through horkos.rooms.changes. Registered here, apart from their modules, as horkos repos
is, so each module stays free of the others' registration.
"""

from collections.abc import Callable

import typer


def register(app: typer.Typer) -> None:
    """Add horkos rooms and its commands to the root app, and to the home screen."""
    from horkos.output import EVERY_DAY
    from horkos.output.commands import HomeCommand, add_home_command
    from horkos.rooms import changes
    from horkos.rooms.commands import rooms_app
    from horkos.rooms.show import show_command

    add_home_command(HomeCommand("horkos rooms", "List the rooms and their status", EVERY_DAY))
    commands = (
        ("show", show_command, "Show one room's facts and its history, newest first, read from "
         "the ledger.", "Show a room and its history", "horkos rooms show <room>"),
        ("new", changes.new_command, "Open a room, active or with --paused, through the running "
         "server. Refused beyond rooms.max_active.", "Open a room", "horkos rooms new"),
        ("rename", changes.rename_command, "Give a room a new title, through the running "
         "server. An ended room can be renamed too.", "Rename a room",
         "horkos rooms rename <room>"),
        ("pause", changes.pause_command, "Pause a room: nothing runs in it until you resume it, "
         "and everything is kept.", "Pause a room", "horkos rooms pause <room>"),
        ("resume", changes.resume_command, "Make a paused room active again, if "
         "rooms.max_active allows one more.", "Resume a room", "horkos rooms resume <room>"),
        ("end", changes.end_command, "End a room for good, after you confirm: it stays for the "
         "record, and can't be resumed. --yes answers for scripts.", "End a room for good",
         "horkos rooms end <room>"),
    )  # fmt: skip
    for name, function, text, description, usage in commands:
        _add(rooms_app, name, function, text, description, usage)
    app.add_typer(rooms_app, name="rooms")


def _add(app: typer.Typer, name: str, function: Callable[..., None], text: str, description: str,
         usage: str) -> None:  # fmt: skip
    from horkos.output import EVERY_DAY, command

    command(app, name, help=text, group=EVERY_DAY, description=description, usage=usage)(function)
