"""Backups and restores of a project's state: horkos backup, and horkos restore.

Five promises, each kept by one place and proved by tests/backups:

1. No partial backup ever has a final name: a backup is written under a .partial name, verified,
   and only then renamed (create.py).
2. No restore without full verification and a verified pre-restore backup (restore.py).
3. A restore is all or nothing: a journalled swap, rolled back on any failure, and after a crash
   by the next command that takes the state lock (journal.py, recovery.py, state/lock.py).
4. Nothing is extracted outside staging: every member is checked by name, type and size against
   the manifest before a byte is written, and only listed files are written (extract.py).
5. No secrets or passphrases in archives, logs or arguments: secrets are excluded by name, and a
   passphrase reaches age only through its environment (excluded.py, keys.py, encrypt.py).
"""

from horkos.backups.contents import INCLUDED, Sources
from horkos.backups.create import Target, create_backup
from horkos.backups.encrypt import Keys
from horkos.backups.errors import BackupError, RestoreFailed, VerifyFailed
from horkos.backups.excluded import EXCLUDED
from horkos.backups.listing import list_backups
from horkos.backups.manifest import Manifest
from horkos.backups.prepare import Request
from horkos.backups.recovery import RecoveryFailed, recover_restore
from horkos.backups.restore import Restored, restore, undo_restore
from horkos.backups.show import show_backup
from horkos.backups.verify import CHECKS, Verified, verify_backup

__all__ = [
    "CHECKS",
    "EXCLUDED",
    "INCLUDED",
    "BackupError",
    "Keys",
    "Manifest",
    "RecoveryFailed",
    "Request",
    "RestoreFailed",
    "Restored",
    "Sources",
    "Target",
    "Verified",
    "VerifyFailed",
    "create_backup",
    "list_backups",
    "recover_restore",
    "restore",
    "show_backup",
    "undo_restore",
    "verify_backup",
]
