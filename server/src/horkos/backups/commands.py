"""horkos backup: make one verified backup. Its subcommands are registered by cli.py.

`horkos backup` alone makes a backup of this project's state folder, beside a running server, into
backups/ in the state folder, backups.destination, or --output: a folder, a file, or - for stdout.
It prints the path, size, event count, last event time, the files held, whether it's encrypted, and
"Verified.", then a warning for any recorded file left out, or one --json document. verify and
list are in check_commands.py, show in show.py, and horkos restore in restore_command.py;
options.py has the options they share. Every failure ends with
what failed and its fix, and a backup that fails leaves no file with a backup's name.
"""

import sys

import typer

from horkos.backups import keys as keys_from
from horkos.backups.create import Target, create_backup
from horkos.backups.errors import BackupError, fail
from horkos.backups.made import NONE, files_words, held_counts, skipped_lines
from horkos.backups.options import (
    EncryptOption,
    LogsOption,
    NoConfigOption,
    OutputOption,
    StdinOption,
    ToOption,
)
from horkos.backups.settings import project_facts, resolve, slug_of, sources
from horkos.backups.verify import Verified
from horkos.ledger import iso_time
from horkos.ledger.commands.stats import file_size
from horkos.output import (
    AsciiOption,
    ColorOption,
    Console,
    JsonOption,
    JsonValue,
    QuietOption,
    merge_settings,
    new_app,
    store_settings,
)
from horkos.output.commands import stored_settings
from horkos.state.locate import ConfigOption, LedgerOption, load, locate
from horkos.state.logged import logged


def summary(verified: Verified) -> dict[str, JsonValue]:
    """What a made backup's output says, as --json gives it."""
    facts, held = verified.manifest.ledger, verified.manifest.held_files or NONE
    return {
        "path": str(verified.path),
        "size": verified.path.stat().st_size,
        "events": facts.events,
        "last_seq": facts.last_seq,
        "last_event_time": iso_time(facts.last_time) if facts.last_time else None,
        **held_counts(held),
        "encrypted": verified.encrypted,
        "verified": True,
    }  # fmt: skip


def _readable(time: int | None) -> str:
    """`2026-12-13 18:04:16 UTC`, or `none yet`: the ledger's time in microseconds since 1970."""
    return "none yet" if time is None else iso_time(time)[:19].replace("T", " ") + " UTC"


backup_app = new_app(
    "backup",
    "Make a verified backup of this project's state: its ledger, "
    "project.json and a snapshot of its config. Never its secrets.",
)


@backup_app.callback(invoke_without_command=True)
def backup_command(
    ctx: typer.Context,
    output: OutputOption = None,
    encrypt: EncryptOption = False,
    to: ToOption = None,
    passphrase_stdin: StdinOption = False,
    with_logs: LogsOption = False,
    no_config: NoConfigOption = False,
    config: ConfigOption = None,
    ledger: LedgerOption = None,
    color: ColorOption = None,
    ascii_flag: AsciiOption = False,
    json_flag: JsonOption = False,
    quiet: QuietOption = False,
) -> None:
    """Make one backup, verify it, and only then give it its name."""
    settings = merge_settings(stored_settings(ctx), color, ascii_flag, json_flag, quiet)
    store_settings(ctx, settings)
    if ctx.invoked_subcommand is not None:
        return
    out = Console(settings, command="backup")
    where = locate(out, config, ledger)
    loaded = load(out, config) if ledger is None else None
    found = resolve(loaded, where.folder)
    project = project_facts(loaded, where.folder)
    to_stdout = output is not None and str(output) == "-"
    folder, name = found.folder, ""
    if output is not None and not to_stdout:
        folder, name = (output, "") if output.is_dir() else (output.parent, output.name)
    with logged(out, where, loaded):
        try:
            keys = keys_from.for_encrypting(
                project.id, encrypt, tuple(to or ()), passphrase_stdin, found.encrypt_to
            )
            target = Target(
                folder.absolute(),
                name,
                slug_of(project, where.folder),
                sys.stdout.buffer if to_stdout else None,
            )
            made = create_backup(
                sources(
                    loaded,
                    where.folder,
                    where.ledger,
                    with_config=not no_config,
                    with_logs=with_logs,
                ),
                project,
                target,
                keys,
            )
        except BackupError as error:
            fail(out, error, {"command": "horkos backup"})
    if to_stdout:
        return
    result = summary(made)
    if out.json_mode:
        out.json({"command": "horkos backup", "ok": True, **result})
        return
    out.facts(
        [
            ("Backup", str(made.path)),
            ("Size", file_size(int(str(result["size"])))),
            ("Events", f"{result['events']}, to seq {result['last_seq']}"),
            ("Last event", _readable(made.manifest.ledger.last_time)),
            ("Files", files_words(made.manifest.held_files or NONE)),
            ("Encrypted", "yes, with age" if made.encrypted else "no"),
        ]
    )
    out.summary("Verified.", "horkos backup verify " + str(made.path), "to check it again")
    for line in skipped_lines(made.manifest.held_files or NONE):
        out.emit(f"Warning: {line}")
