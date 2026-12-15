"""horkos restore <file>, and horkos restore --undo: put a verified backup in place, safely.

It verifies the backup in full and refuses when that's unsafe (prepare.py), shows what will
happen and asks (confirm.py), then restores under the state lock after a verified pre-restore
backup, all or nothing (apply.py). --undo restores the newest pre-restore backup the same way.
Afterwards it says what was restored, where the pre-restore backup is, how to undo, and what to
check (preview.after): config is never restored, an older schema migrates on the next start, and
secrets are never in a backup.
"""

from pathlib import Path
from typing import Annotated

import typer

from horkos.backups.confirm import Asker
from horkos.backups.errors import BackupError, fail
from horkos.backups.keys import for_decrypting
from horkos.backups.options import IdentityOption, StdinOption, opt
from horkos.backups.prepare import Request
from horkos.backups.preview import after, files_words, moment
from horkos.backups.restore import restore, undo_restore
from horkos.backups.settings import project_facts, resolve, sources
from horkos.output import EVERY_DAY, Console, ExitCode, JsonValue, YesOption, command
from horkos.output.writes import stop
from horkos.state.locate import ConfigOption, LedgerOption, load, locate
from horkos.state.logged import logged

FileArgument = Annotated[
    Path | None, typer.Argument(help="The backup to restore.", show_default=False)
]
UndoOption = Annotated[
    bool,
    opt(
        "--undo",
        text="Put back what was there before the last restore, from its pre-restore backup.",
    ),
]
OtherOption = Annotated[
    bool,
    opt(
        "--other-project",
        text="Restore a backup of another project here, as when moving a project to a new machine.",
    ),
]


def restore_command(
    out: Console,
    backup: FileArgument = None,
    undo: UndoOption = False,
    other_project: OtherOption = False,
    yes: YesOption = False,
    identity: IdentityOption = None,
    passphrase_stdin: StdinOption = False,
    config: ConfigOption = None,
    ledger: LedgerOption = None,
) -> None:
    if (backup is None) != undo:
        stop(
            out,
            {"command": "horkos restore"},
            "Name one backup to restore, or pass --undo, not both.",
            "run horkos restore <file>, or horkos restore --undo.",
            ExitCode.USAGE,
            error_code="backup.not-found",
        )
    where = locate(out, config, ledger)
    loaded = load(out, config) if ledger is None else None
    project = project_facts(loaded, where.folder)
    encrypt_to = resolve(loaded, where.folder).encrypt_to

    def make(path: Path) -> Request:
        path = path.absolute()
        keys = for_decrypting(path, project.id, tuple(identity or ()), passphrase_stdin)
        current = sources(loaded, where.folder, where.ledger)
        return Request(path, keys, current, project, encrypt_to, other_project or undo)

    preview: dict[str, JsonValue] = {}
    asker = Asker(out, yes, project.name or where.folder.name, preview)
    with logged(out, where, loaded):
        try:
            if undo:
                done = undo_restore(where.folder, make, asker)
            else:
                done = restore(make(backup or Path()), asker)
        except BackupError as error:
            fail(out, error, {"command": "horkos restore"} | preview)
    manifest, pre, files = done.prepared.verified.manifest, done.pre_restore, done.files
    path = done.prepared.request.backup
    if out.json_mode:
        counts = {"files_held": files.held, "files_filled": files.filled,
                  "files_missing": files.missing}  # fmt: skip
        out.json(preview | counts | {"ok": True, "applied": True,
                                     "pre_restore": str(pre) if pre else None})  # fmt: skip
        return
    out.facts(
        [
            ("Restored", f"{path.name}: {moment(manifest.ledger)}"),
            ("Files", files_words(files, manifest.held_files is None)),
            ("Before it", str(pre) if pre else "nothing to keep: there was no ledger"),
            *after(manifest, loaded, path, project.id),
        ]
    )
    out.summary("Undone." if undo else "Restored.", "horkos restore --undo", "to undo it")


def register(app: typer.Typer) -> None:
    """Add horkos restore to the root app, under Every day on the home screen."""
    command(
        app,
        "restore",
        help="Restore a verified backup into this project's state folder, "
        "after a backup of what's there now, all or nothing. --undo puts back what was there "
        "before the last restore.",
        group=EVERY_DAY,
        description="Restore a backup",
        usage="horkos restore <file>",
    )(restore_command)
