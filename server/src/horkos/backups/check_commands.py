"""horkos backup verify and horkos backup list: check a backup, and list them.

verify runs every check (verify.CHECKS) and lists each by name; it passes only when every one
does, and stops at the first that fails, naming it. list shows the backups in this project's
backups folders, or DIR, newest first, without decrypting any (listing.py); --verify runs verify
on each, asking for a passphrase once for all of them. Both decrypt only into an owner-only
folder in the system's temporary folder, removed when they end.
"""

import tempfile
import time
from pathlib import Path
from typing import Annotated

import typer

from horkos.backups import disk
from horkos.backups.age import kind
from horkos.backups.encrypt import Keys
from horkos.backups.errors import BackupError, VerifyFailed, fail
from horkos.backups.keys import for_decrypting
from horkos.backups.listing import list_backups
from horkos.backups.options import IdentityOption, StdinOption, opt
from horkos.backups.settings import backups_folder, resolve
from horkos.backups.show import BackupArgument
from horkos.backups.verify import CHECKS, verify_backup
from horkos.ledger.commands.stats import file_size
from horkos.logs import event
from horkos.output import Console, Item, JsonValue, ToneName, tone_item
from horkos.secrets.listing import project_config, project_for
from horkos.state.logged import existing_state, logged

FolderArgument = Annotated[
    Path | None,
    typer.Argument(
        help="The folder to list. Without it, this project's backups.", show_default=False
    ),
]
VerifyOption = Annotated[bool, opt("--verify", text="Verify each backup and show the result.")]


def verify_command(
    out: Console,
    backup: BackupArgument,
    identity: IdentityOption = None,
    passphrase_stdin: StdinOption = False,
) -> None:
    started, work = time.monotonic(), disk.work_folder(Path(tempfile.gettempdir()))
    loaded = project_config(None)
    with logged(out, existing_state(loaded), loaded):
        try:
            project = project_for(out, None, required=False)
            keys = for_decrypting(backup, project, tuple(identity or ()), passphrase_stdin)
            verified = verify_backup(backup, keys, work)
        except VerifyFailed as error:
            out.items([tone_item(ToneName.DANGER, error.check, title=error.detail)])
            error.fix += " Verify stops at the first check that fails."
            fail(out, error, {"command": "horkos backup verify"})
        except BackupError as error:
            fail(out, error, {"command": "horkos backup verify"})
        finally:
            disk.remove_tree(work)
        facts, took = verified.manifest.ledger, round(time.monotonic() - started, 3)
        event(
            "backup.verified",
            f"Verified {backup}: every check passed.",
            path=backup,
            project=verified.manifest.project.id,
            events=facts.events,
            duration_s=took,
        )
    if out.json_mode:
        out.json(
            {
                "command": "horkos backup verify",
                "ok": True,
                "path": str(backup),
                "checks": list(verified.checks),
                "events": facts.events,
            }
        )
        return
    out.items([tone_item(ToneName.GO, name, title=CHECKS[name]) for name in verified.checks])
    out.summary(f"Verified: {backup} passed all {len(verified.checks)} checks.")


def list_command(
    out: Console,
    folder: FolderArgument = None,
    verify: VerifyOption = False,
    identity: IdentityOption = None,
    passphrase_stdin: StdinOption = False,
) -> None:
    loaded = project_config(None)
    where = existing_state(loaded)
    folders = [folder] if folder is not None else []
    if folder is None and where is not None:
        mine = [resolve(loaded, where.folder).folder, backups_folder(where.folder)]
        folders = list(dict.fromkeys(mine))
    project = project_for(out, None, required=False)
    asked: dict[str, Keys] = {}

    def keys_for(path: Path) -> Keys | None:
        """Each backup's keys, by its age header: one passphrase is asked for once, for all."""
        if "passphrase" in asked and path.is_file() and kind(path) == "passphrase":
            return asked["passphrase"]
        keys = for_decrypting(path, project, tuple(identity or ()), passphrase_stdin)
        if keys is not None and keys.passphrase is not None:
            asked["passphrase"] = keys
        return keys

    rows = list_backups(folders, keys_for if verify else None)
    if out.json_mode:
        out.json({"command": "horkos backup list", "ok": True, "backups": list[JsonValue](rows)})
        return
    out.items([_item(each) for each in rows])
    count = f"{len(rows)} backup{'' if len(rows) == 1 else 's'}"
    out.summary(f"{count} in {' and '.join(str(each) for each in folders) or 'no folder'}.")


def _item(each: dict[str, JsonValue]) -> Item:
    check = each["verified"]
    passed = ToneName.GO if check == "passed" else ToneName.DANGER
    when = str(each["created"] or "unknown time")[:16].replace("T", " ")
    events = "? events" if each["events"] is None else f"{each['events']} events"
    marks = ", ".join(str(m) for m in ("encrypted" if each["encrypted"] else "plain", check) if m)
    size = file_size(int(str(each["size"])))
    return tone_item(
        ToneName.NEUTRAL if check is None else passed,
        when,
        str(each["project"]),
        str(each["kind"]),
        events,
        size,
        marks,
        title=str(each["path"]),
    )
