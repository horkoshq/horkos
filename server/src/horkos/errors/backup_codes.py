"""The automatic backups' error codes: backup.auto-*, and backup.cancelled.

Each one is logged with an error id as backup.auto_failed, shown at the top of horkos backup auto,
and makes horkos backup auto run exit 1. See docs/guides/automatic-backups.md, whose "When it
fails" table matches these. None ever holds a passphrase or a key.
"""

from horkos.errors.entry import ErrorCode, entry

LOOK = "run horkos backup auto to see the latest error, and horkos logs --error <id> for its cause."

# fmt: off
AUTO_BACKUP_ENTRIES: tuple[tuple[str, ErrorCode], ...] = (
    entry("backup.auto-folder-missing", "The automatic backups' folder isn't there",
          "The folder automatic backups go to doesn't exist. Horkos never creates a folder you "
          "named: on an unplugged disk, that would fill the system disk instead. It tries again "
          "every 15 minutes.",
          ("A USB or network disk isn't plugged in or mounted.", "A typo in the folder's path."),
          ("plug in and mount the disk.",
           "correct backups.automatic.folder, or backups.destination.")),
    entry("backup.auto-low-disk", "There's too little room for an automatic backup",
          "The backup folder's disk has less free space than twice the last backup plus 100 MiB, "
          "so no backup was started. Horkos never deletes a backup to make room.",
          ("The disk is nearly full.", "The ledger grew a lot."),
          ("free some space on that disk.", "lower backups.automatic.keep_last or keep_days.",
           "point backups.automatic.folder at a larger disk.")),
    entry("backup.auto-no-passphrase", "The automatic backups' passphrase isn't set",
          "backups.automatic.encrypt is passphrase, and the secret backup-passphrase isn't set. "
          "An automatic run never asks for one: no one is there to type it.",
          ("The secret was never set, or was removed.", "The keychain isn't reachable here."),
          ("run horkos secret set backup-passphrase.",
           "or set backups.automatic.encrypt to keys, with backups.encrypt_to.")),
    entry("backup.auto-failing", "Automatic backups keep failing",
          "The last 3 or more automatic backups failed in a row, so your newest backup is getting "
          "old. The backups you have are kept: nothing is deleted after a failed run.",
          ("The latest error says which: the folder, the disk, the passphrase or the ledger.",),
          (LOOK,)),
    entry("backup.cancelled", "The backup was cancelled",
          "The server stopped while an automatic backup was running, so the backup stopped "
          "between two stages and removed its temporary files. No backup was written.",
          ("horkos stop, Ctrl+C, or the machine shutting down mid-backup.",),
          ("nothing: the next automatic backup runs as scheduled.",)),
)
# fmt: on
