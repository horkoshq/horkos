"""verify: every check a backup must pass before anything trusts it, by name.

`horkos backup` runs it on its temporary file before giving it its final name; `horkos restore`
runs it in full before it touches anything; `horkos backup verify` runs it alone. A backup passes
only when every check does, and the first that fails stops the rest: VerifyFailed names it. The
failure each prevents is in CHECKS. Each runs in an owner-only work folder that the caller removes:
the decrypted archive and the extracted ledger never stay on disk.
"""

from dataclasses import dataclass, field
from pathlib import Path

from horkos.backups import contents
from horkos.backups.age import kind
from horkos.backups.encrypt import Keys, decrypt
from horkos.backups.errors import BackupError, VerifyFailed
from horkos.backups.extract import walk
from horkos.backups.file_reader import recorded
from horkos.backups.files_match import files_problem
from horkos.backups.manifest import Manifest
from horkos.backups.snapshot import integrity, ledger_problems, read_facts
from horkos.files import ReplayError
from horkos.ledger import SCHEMA_VERSION, LedgerError

CHECKS: dict[str, str] = {
    "decrypt": "An encrypted backup decrypts with the key or passphrase given.",
    "archive": "The file is a whole gzip tar archive, not truncated or something else.",
    "manifest": "manifest.json comes first and reads as a backup's manifest.",
    "format": "The backup's format is one this Horkos reads.",
    "member-names": "Every member is a name a backup holds: no absolute path, no .., no stranger.",
    "member-types": "Every member is a regular file: no link, device or folder, as tarfile's data "
    "filter also checks.",
    "size-caps": "No member, header or total is larger than a backup writes: no zip bomb.",
    "members": "Every file the manifest lists is there once, with its size and SHA-256, and no "
    "other.",
    "manifest-hash": "manifest.sha256, the last member, matches manifest.json.",
    "ledger-integrity": "SQLite's integrity_check finds the ledger sound.",
    "schema-version": "The ledger's schema is one this Horkos reads or migrates.",
    "ledger-checks": "The ledger passes horkos ledger check's full check.",
    "ledger-matches": "The ledger's schema version, event count, first and last seq and last time "
    "are the manifest's.",
    "files-match": "The archive holds exactly the files its ledger records, less those the "
    "manifest says were left out, each under its own SHA-256.",
}
"""Every check, in the order it runs, with what it makes sure of."""


@dataclass(frozen=True, slots=True)
class Verified:
    """A backup that passed every check: its manifest, the plain archive, the checks run."""

    path: Path
    manifest: Manifest
    plain: Path
    """The archive checked: the backup itself, or decrypted into the work folder when encrypted.
    Only while that work folder and file are there: create_backup's caller gets `path`."""
    encrypted: bool
    checks: tuple[str, ...]
    recorded: dict[str, int] = field(default_factory=dict[str, int])
    """The size of each file its ledger records, by SHA-256: what a restore must put back."""


def open_plain(path: Path, keys: Keys | None, work: Path) -> tuple[Path, bool]:
    """The plain archive for the backup at `path`: itself, or decrypted into `work`."""
    if kind(path) is None:
        return path, False
    if keys is None:
        raise BackupError(
            f"The backup {path} is encrypted, and no key or passphrase was given.",
            "pass its private key with --identity FILE, or its passphrase when "
            "asked, with --passphrase-stdin, or as the secret backup-passphrase.",
            code="backup.encrypted-needs-key",
        )
    plain = work / "plain.tar.gz"
    decrypt(path, plain, keys)
    return plain, True


def verify_backup(path: Path, keys: Keys | None, work: Path) -> Verified:
    """Run every check on the backup at `path`. Raises VerifyFailed naming the one that failed,
    or BackupError when it can't be decrypted."""
    if not path.is_file():
        raise BackupError(
            f"There's no backup at {path}.",
            "check the path: horkos backup list shows the backups.",
            code="backup.not-found",
        )
    plain, encrypted = open_plain(path, keys, work)
    ledger = work / "ledger.db"
    walked = walk(plain, work, lambda name: ledger if name == contents.LEDGER else None)
    manifest = walked.manifest

    def fail(check: str, detail: str) -> VerifyFailed:
        return VerifyFailed(check, detail, str(path))

    if problems := integrity(ledger):
        raise fail("ledger-integrity", problems[0])
    try:
        found = read_facts(ledger)
    except LedgerError as error:
        raise fail("ledger-checks", error.what) from error
    if max(found.schema_version, manifest.ledger.schema_version) > SCHEMA_VERSION:
        raise fail(
            "schema-version",
            f"the ledger is version {found.schema_version}, from a "
            f"newer Horkos; this one reads {SCHEMA_VERSION}.",
        )
    if problems := ledger_problems(ledger):
        raise fail("ledger-checks", problems[0])
    if found != manifest.ledger:
        raise fail(
            "ledger-matches",
            f"the ledger holds {found.events} events to seq "
            f"{found.last_seq}; the manifest says {manifest.ledger.events} to seq "
            f"{manifest.ledger.last_seq}.",
        )
    try:
        files = recorded(ledger)
    except (LedgerError, ReplayError) as error:
        raise fail("files-match", f"its ledger's file records can't be read: {error}") from error
    if problem := files_problem(manifest, files):
        raise fail("files-match", problem)
    ran = tuple(name for name in CHECKS if encrypted or name != "decrypt")
    return Verified(path, manifest, plain, encrypted, ran, files)
