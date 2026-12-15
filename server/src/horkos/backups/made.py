"""What a made backup says about itself: its manifest, its log events, and the files left out.

manifest_for builds the manifest from what the readers gathered: each Member is listed with its
size and SHA-256, and each Skipped goes into held_files by its hash alone, missing or damaged.
log_created writes backup.created with the files held, and backup.files_skipped, a warning, when
any were left out: counts only, never a hash list or a file name. skipped_lines is the warning
horkos backup and horkos backup auto print after their summary, and the backup still succeeds.
"""

from collections.abc import Sequence
from datetime import datetime

from horkos import __version__
from horkos.backups.archive import kind_of
from horkos.backups.contents import CONFIG, FILES, LEDGER, LOGS_PREFIX, Member
from horkos.backups.file_reader import Skipped
from horkos.backups.manifest import FORMAT, FileEntry, HeldFiles, Manifest, ProjectFacts
from horkos.backups.snapshot import read_facts
from horkos.backups.verify import Verified
from horkos.ledger.commands.stats import file_size
from horkos.logs import event

NONE = HeldFiles(0, 0)


def manifest_for(
    project: ProjectFacts, found: Sequence[Member | Skipped], created: datetime
) -> Manifest:
    """The manifest of a backup holding the members in `found`, and leaving out its Skipped."""
    members = [each for each in found if isinstance(each, Member)]
    left = [each for each in found if isinstance(each, Skipped)]
    held = [each.size for each in members if each.name.startswith(FILES)]
    names = [each.name for each in members]
    return Manifest(
        FORMAT,
        __version__,
        created,
        project,
        read_facts(next(each.path for each in members if each.name == LEDGER)),
        any(n.startswith(CONFIG) for n in names),
        any(n.startswith(LOGS_PREFIX) for n in names),
        tuple(FileEntry(each.name, each.size, each.sha256) for each in members),
        HeldFiles(
            len(held),
            sum(held),
            tuple(sorted(each.sha256 for each in left if each.why == "missing")),
            tuple(sorted(each.sha256 for each in left if each.why == "damaged")),
        ),
    )


def plural(count: int, word: str) -> str:
    return f"{count:,} {word}{'' if count == 1 else 's'}"


def files_words(held: HeldFiles) -> str:
    """`12 files (48.2 MiB)`, or `no files`."""
    return f"{plural(held.count, 'file')} ({file_size(held.bytes)})" if held.count else "no files"


def held_counts(held: HeldFiles) -> dict[str, int]:
    """The files in a made backup's --json: held, their bytes, and the counts left out."""
    return {"files": held.count, "file_bytes": held.bytes, "missing": len(held.missing),
            "damaged": len(held.damaged)}  # fmt: skip


def skipped_lines(held: HeldFiles) -> list[str]:
    """The warning for the files left out: one sentence for missing, one for damaged."""
    lines: list[str] = []
    if count := len(held.missing):
        what = "it's" if count == 1 else "they're"
        lines.append(f"{_left(count)}: {what} missing from files/sha256/. {_stays(count)}")
    if count := len(held.damaged):
        what = "its bytes" if count == 1 else "their bytes"
        lines.append(f"{_left(count)}: {what} in files/sha256/ don't match. {_stays(count)}")
    return lines


def _left(count: int) -> str:
    return f"{plural(count, 'file')} the ledger records {'was' if count == 1 else 'were'} left out"


def _stays(count: int) -> str:
    if count == 1:
        return "Its record stays; a restore can take it from this folder if it comes back."
    return "Their records stay; a restore can take them from this folder if they come back."


def log_created(verified: Verified, to_stdout: bool, took: float) -> None:
    """backup.created, and backup.files_skipped when files were left out."""
    manifest = verified.manifest
    facts, held = manifest.ledger, manifest.held_files or NONE
    where = "stdout" if to_stdout else str(verified.path)
    event(
        "backup.created",
        f"Backed up {facts.events:,} events and {files_words(held)} to {where}, verified.",
        path=where,
        project=manifest.project.id,
        events=facts.events,
        last_seq=facts.last_seq,
        files=held.count,
        file_bytes=held.bytes,
        encrypted=verified.encrypted,
        kind="manual" if to_stdout else kind_of(verified.path.name),
        duration_s=round(took, 3),
    )
    missing, damaged = len(held.missing), len(held.damaged)
    if missing or damaged:
        event(
            "backup.files_skipped",
            f"Left out {plural(missing + damaged, 'file')} the ledger records: {missing} missing, "
            f"{damaged} damaged. Their records stay.",
            path=where,
            project=manifest.project.id,
            missing=missing,
            damaged=damaged,
        )
