"""What horkos restore shows before it asks, and after it's done, in plain words.

Before: the backup (when it was made, its events, its last event's time), the current ledger, the
difference ("This backup is 2 days older than your ledger: 418 events made since it will be
replaced"), its files and where they come from, what it replaces and where the pre-restore backup
goes. Losing events is the
dangerous case: then the person types the project's name (the output kit's typed confirmation);
otherwise it's yes or no. After: what was restored, the pre-restore backup, how to undo, whether
the backup's config snapshot differs from the files now, an older schema's migration, and which
secrets aren't set here: backups never hold them.
"""

import hashlib
from pathlib import Path

from horkos.backups.contents import CONFIG
from horkos.backups.file_restore import FileCounts
from horkos.backups.manifest import LedgerFacts, Manifest
from horkos.config import LoadedConfig
from horkos.ledger import SCHEMA_VERSION, iso_time
from horkos.secrets import KNOWN_SECRETS, SecretsError, where_is


def moment(facts: LedgerFacts) -> str:
    """`1204 events, the last at 2026-12-13 15:29 UTC`."""
    count = f"{facts.events} event{'' if facts.events == 1 else 's'}"
    if facts.last_time is None:
        return f"{count}, none yet"
    return f"{count}, the last at {iso_time(facts.last_time)[:16].replace('T', ' ')} UTC"


def span(micros: int) -> str:
    """A length of time in words: `2 days`, `3 hours`, `5 minutes`, `less than a minute`."""
    seconds = micros // 1_000_000
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if (count := seconds // size) >= 1:
            return f"{count} {unit}{'' if count == 1 else 's'}"
    return "less than a minute"


def difference(backup: LedgerFacts, current: LedgerFacts | None) -> tuple[str, bool]:
    """The difference in words, and whether restoring loses events: the dangerous case."""
    if current is None or current.events == 0:
        return "This state folder has no events yet: nothing is lost.", False
    newer = current.last_seq - backup.last_seq
    if newer > 0:
        gap = span((current.last_time or 0) - (backup.last_time or 0))
        made = f"{newer} event{'' if newer == 1 else 's'} made since it"
        return f"This backup is {gap} older than your ledger: {made} will be replaced.", True
    if newer < 0:
        more = f"{-newer} more event{'s' if newer < -1 else ''}"
        return f"This backup has {more} than your ledger.", False
    return "This backup ends at the same event as your ledger.", False


def files_words(counts: FileCounts, made_before: bool) -> str:
    """`12 in the backup, 2 taken from this folder, 1 missing from both: ...`."""
    if not counts.held + counts.filled + counts.missing:
        return "none recorded"
    held = f"{counts.held} in the backup" + (" (made before backups held files)" * made_before)
    words = f"{held}, {counts.filled} taken from this folder, {counts.missing} missing from both"
    if counts.missing:
        one = counts.missing == 1
        words += (f": {'its record stays' if one else 'their records stay'}, and downloading "
                  f"{'it' if one else 'one'} will fail")  # fmt: skip
    return words


def config_differs(manifest: Manifest, loaded: LoadedConfig | None) -> bool | None:
    """Whether the backup's config snapshot differs from horkos.yaml and its roles now: None
    when there's no snapshot or no config to compare."""
    snapshot = {
        e.path.removeprefix(CONFIG): e.sha256 for e in manifest.files if e.path.startswith(CONFIG)
    }
    if not snapshot or loaded is None:
        return None
    now = {
        loaded.file.name: loaded.file,
        **{
            Path(agent.role).as_posix(): loaded.folder / agent.role
            for agent in loaded.config.agents
        },
    }
    if set(snapshot) != set(now):
        return True
    return any(_sha(now[name]) != sha for name, sha in snapshot.items())


def _sha(path: Path) -> str:
    try:
        with path.open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest()
    except OSError:
        return ""


def after(
    manifest: Manifest, loaded: LoadedConfig | None, backup: Path, project: str | None
) -> list[tuple[str, str]]:
    """The facts printed after a restore, beyond what was restored and the pre-restore backup."""
    lines: list[tuple[str, str]] = []
    differs = config_differs(manifest, loaded)
    if differs:
        lines.append(
            (
                "Config",
                "the backup's config snapshot differs from yours now, which "
                f"wasn't changed. Compare: horkos backup show {backup} --config DIR",
            )
        )
    if manifest.ledger.schema_version < SCHEMA_VERSION:
        lines.append(
            (
                "Schema",
                f"version {manifest.ledger.schema_version}: horkos serve migrates "
                "it when it next starts, with its own backup first.",
            )
        )
    needed = [str(name) for name in KNOWN_SECRETS if name != "backup-passphrase"]  # optional
    missing = [name for name in needed if _missing(name, project)]
    if missing:
        lines.append(
            (
                "Secrets",
                "backups never hold secrets. Not set here: "
                + ", ".join(missing)
                + ". Set them with horkos secret set.",
            )
        )
    return lines


def _missing(name: str, project: str | None) -> bool:
    try:
        return where_is(name, project) is None
    except SecretsError:
        return True
