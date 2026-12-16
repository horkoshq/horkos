"""Adds horkos threads and its commands, horkos post and horkos read, to the root app and the
home screen.

All three are under Every day, by the home screen's rules: post and read are at the top level,
since they're what you do most in a room. The threads subcommands (show, new, rename, tag,
complete and reopen) are listed by horkos threads --help, not on the home screen, whose command
column would otherwise widen for every line. Registered here, apart from their modules, as horkos
rooms is, so each module stays free of the others' registration.
"""

from collections.abc import Callable

import typer


def register(app: typer.Typer) -> None:
    """Add horkos threads, horkos post and horkos read to the root app, and the home screen."""
    from horkos.output import EVERY_DAY, command
    from horkos.output.commands import HomeCommand, add_home_command
    from horkos.threads import changes, talk
    from horkos.threads.commands import threads_app
    from horkos.threads.show import show_command

    add_home_command(HomeCommand("horkos threads", "List a room's threads", EVERY_DAY))
    subcommands = (
        ("show", show_command, "Show one thread's facts and its history, newest first, read from "
         "the ledger."),
        ("new", changes.new_command, "Open a thread for one topic, through the running server. "
         "Its id is made from the title unless --id gives one."),
        ("rename", changes.rename_command, "Give a thread a new title, through the running "
         "server."),
        ("tag", changes.tag_command, "Add tags to a thread with --add, and take them off with "
         "--remove, through the running server."),
        ("complete", changes.complete_command, "Complete a thread whose topic is done: it's "
         "kept, and takes no message until it's reopened."),
        ("reopen", changes.reopen_command, "Reopen a completed thread, if threads.max_open "
         "allows one more."),
    )  # fmt: skip
    for name, function, text in subcommands:
        _add(threads_app, name, function, text)
    app.add_typer(threads_app, name="threads")
    command(app, "post", help="Post a message to a thread, main by default, through the running "
            "server. TEXT, or standard input. --room defaults to the only active room. --file "
            "attaches a file, given once per file: each is checked, then uploaded, then the "
            "message is posted once, so a failure posts nothing. Example: horkos post --file "
            "shot.png --file trace.txt \"The retry path fails here.\"",
            group=EVERY_DAY, description="Post a message",
            usage="horkos post <text>")(talk.post_command)  # fmt: skip
    command(app, "read", help="Read a thread's messages, main by default, a page at a time, "
            "oldest to newest, from the ledger. --room defaults to the only active room.",
            group=EVERY_DAY, description="Read a thread's messages",
            usage="horkos read")(talk.read_command)  # fmt: skip


def _add(app: typer.Typer, name: str, function: Callable[..., None], text: str) -> None:
    """A subcommand of horkos threads, listed by its --help and not on the home screen."""
    from horkos.output import command

    command(app, name, help=text)(function)
