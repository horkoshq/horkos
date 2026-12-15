"""horkos backup show: what a backup holds, in plain words, and its config snapshot to compare.

show_backup reads the manifest through the same checks as verify, without opening the ledger:
when it was made, which project, how many events up to when, what's included, the files it holds
and any it left out, and the config snapshot's files. With --config DIR it writes that snapshot
into DIR, which must be new or empty, so it can be compared with `diff`: it never writes anywhere
else. An encrypted backup is
decrypted only into an owner-only folder in the system's temporary folder, removed when it ends.
"""

import json
import tempfile
from pathlib import Path
from typing import Annotated

import typer

from horkos.backups import disk
from horkos.backups.contents import CONFIG, PROJECT
from horkos.backups.encrypt import Keys
from horkos.backups.errors import BackupError, fail
from horkos.backups.extract import walk
from horkos.backups.keys import for_decrypting
from horkos.backups.manifest import Manifest
from horkos.backups.options import IdentityOption, StdinOption, opt
from horkos.backups.verify import open_plain
from horkos.ledger import iso_time
from horkos.ledger.commands.stats import file_size
from horkos.output import Console

BackupArgument = Annotated[Path, typer.Argument(help="The backup file.", show_default=False)]
SnapshotOption = Annotated[
    Path | None,
    opt("--config", text="Write the config snapshot into this empty folder, to compare with diff."),
]


def show_backup(backup: Path, keys: Keys | None, config: Path | None = None) -> Manifest:
    """The manifest of `backup`, after its member checks; with `config`, the config snapshot is
    written into that new or empty folder."""
    if config is not None and config.exists() and any(config.iterdir()):
        raise BackupError(
            f"{config} isn't empty.",
            "name a new or empty folder for the config snapshot.",
            code="backup.failed",
        )
    if not backup.is_file():
        raise BackupError(
            f"There's no backup at {backup}.", "check the path.", code="backup.not-found"
        )
    work = disk.work_folder(Path(tempfile.gettempdir()))
    try:
        plain, _ = open_plain(backup, keys, work)
        into = disk.private_folder(config.absolute()) if config is not None else work

        def target(name: str) -> Path | None:
            wanted = config is not None and name.startswith(CONFIG)
            return into / name.removeprefix(CONFIG) if wanted else None

        return walk(plain, into, target).manifest
    finally:
        disk.remove_tree(work)


def show_command(
    out: Console,
    backup: BackupArgument,
    config: SnapshotOption = None,
    identity: IdentityOption = None,
    passphrase_stdin: StdinOption = False,
) -> None:
    from horkos.secrets.listing import project_for  # Registers commands: only once one runs.

    try:
        project = project_for(out, None, required=False)
        keys = for_decrypting(backup, project, tuple(identity or ()), passphrase_stdin)
        manifest = show_backup(backup, keys, config)
    except BackupError as error:
        fail(out, error, {"command": "horkos backup show"})
    if out.json_mode:
        out.json(
            {
                "command": "horkos backup show",
                "ok": True,
                "path": str(backup),
                "manifest": json.loads(manifest.to_bytes()),
            }
        )
        return
    out.facts(describe(manifest))
    if config is not None:
        out.summary(
            f"Wrote the config snapshot to {config}.",
            f"diff -r {config} <project>",
            "to compare it",
        )


def describe(manifest: Manifest) -> list[tuple[str, str]]:
    """The manifest in plain words, a fact a line."""
    facts, project = manifest.ledger, manifest.project
    when = f"{manifest.created:%Y-%m-%d %H:%M} UTC, by Horkos {manifest.horkos_version}"
    last = (
        f", the last at {iso_time(facts.last_time)[:16].replace('T', ' ')} UTC"
        if (facts.last_time is not None)
        else ""
    )
    config = [
        each.path.removeprefix(CONFIG) for each in manifest.files if each.path.startswith(CONFIG)
    ]
    parts = ["the ledger", *(["project.json"] if manifest.entry(PROJECT) else [])]
    parts.append(f"the config snapshot ({len(config)} files)" if config else "no config snapshot")
    parts.append("the logs" if manifest.includes_logs else "no logs")
    return [
        ("Made", when),
        ("Project", f"{project.name or 'unknown'} ({project.id or 'no id'})"),
        ("Events", f"{facts.events}, seq {facts.first_seq} to {facts.last_seq}{last}"),
        ("Schema", f"version {facts.schema_version}"),
        ("Includes", ", ".join(parts)),
        ("Files", held_words(manifest)),
        *([("Config", ", ".join(config))] if config else []),
    ]


def held_words(manifest: Manifest) -> str:
    """`12, 48.2 MiB, 1 missing, left out`, or why there are none."""
    held = manifest.held_files
    if held is None:
        return "none: made before backups held files"
    words = [f"{held.count}, {file_size(held.bytes)}" if held.count else "none"]
    for count, why in ((len(held.missing), "missing"), (len(held.damaged), "damaged")):
        words += [f"{count} {why}, left out"] if count else []
    return ", ".join(words)
