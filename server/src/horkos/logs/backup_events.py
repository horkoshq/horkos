"""The automatic backups' events (P1.1-8), and backup.files_skipped, registered by events.py in
the backups area: here so the registry stays a module of its own size. Each row is the name, the
level and the description, as events.register takes them."""

from typing import Literal

type AutoLevel = Literal["info", "warning", "error"]

# fmt: off
AUTO_BACKUP_EVENTS: tuple[tuple[str, AutoLevel, str], ...] = (
    ("backup.auto_scheduled", "info", "The server's automatic backups are on: the next due "
      "time, the folder, and whether it's on the same disk as the state folder."),
    ("backup.auto_started", "info", "An automatic backup began: the folder, the project, and "
      "the ledger's last seq."),
    ("backup.auto_skipped", "info", "An automatic backup wasn't made, and nothing needs you: "
      "the reason, unchanged (no new event since the last one), not-due, or cancelled (the server "
      "stopped mid-backup)."),
    ("backup.auto_failed", "error", "An automatic backup couldn't be made: the reason "
      "(folder-missing, low-disk, no-passphrase, failed, or busy: another backup held "
      "backup.lock for ten minutes), the error's code and id, the failures in a row, and when "
      "it's tried again."),
    ("backup.auto_failing", "error", "Automatic backups failed 3 times in a row: the first "
      "and latest error ids. Logged once until one succeeds."),
    ("backup.auto_recovered", "info", "An automatic backup succeeded after failures: how "
      "many failed in a row."),
    ("backup.auto_pruned", "info", "An expired automatic backup was deleted: its name, its "
      "age in days and the rule. Only this project's automatic backups ever are."),
    ("backup.auto_abandoned", "warning", "The server stopped while an automatic backup was "
      "still running past server.shutdown_timeout: it leaves only a .partial file or a work "
      "folder, which the next run removes."),
    ("backup.files_skipped", "warning", "A backup left out files its ledger records, and was "
      "still made: how many were missing from files/sha256/ and how many damaged. Their records "
      "stay. Never a hash list or a file name: the manifest's held_files names them by SHA-256."),
    ("backup.leftovers_removed", "info", "An automatic run removed a .partial file or a "
      "work folder a killed backup left: the paths. Only ever while holding backup.lock."),
)
# fmt: on
