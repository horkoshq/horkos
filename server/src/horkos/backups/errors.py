"""BackupError: every failure horkos backup and horkos restore show, with its fix and its code.

Each says what failed, what to do, and, for anything that writes, what state it left: "Nothing was
changed" is said only when it's true. The code leads to its entry in horkos.errors, where the
causes and fixes are written out. No message ever holds a passphrase, a key or a file's contents:
only paths, names and numbers.
"""

from typing import NoReturn

from horkos.output import Console, ExitCode, JsonValue
from horkos.output.writes import stop


class BackupError(Exception):
    """A backup, a check or a restore that can't go on. `what` and `fix` are shown as they are."""

    def __init__(
        self, what: str, fix: str, *, code: str, exit_code: ExitCode = ExitCode.FAILED
    ) -> None:
        super().__init__(what)
        self.what, self.fix, self.code, self.exit_code = what, fix, code, exit_code


class VerifyFailed(BackupError):  # noqa: N818 (named for what happened)
    """A backup failed a named check: it can't be trusted, so nothing uses it."""

    code = "backup.verify-failed"

    def __init__(self, check: str, detail: str, path: str) -> None:
        super().__init__(
            f"The backup {path} failed the check {check}: {detail}",
            "use another backup: this one is damaged, incomplete or not a Horkos backup.",
            code="backup.verify-failed",
        )
        self.check, self.detail = check, detail


class BackupCancelled(BackupError):  # noqa: N818 (named for what happened)
    """A backup stopped between two stages because its caller asked, as a stopping server does.
    Its temporary file and work folder are removed, as on any failure."""

    code = "backup.cancelled"

    def __init__(self, after: str) -> None:
        super().__init__(
            f"The backup was cancelled after {after}: no file with a backup's name was written.",
            "nothing to do: the next automatic backup runs as scheduled.",
            code="backup.cancelled",
        )
        self.after = after


class RestoreFailed(BackupError):  # noqa: N818 (named for what happened)
    """A restore that stopped part way, and was rolled back: the state is as it was."""

    code = "restore.failed-rolled-back"

    def __init__(self, what: str, pre_restore: str) -> None:
        kept = f" The pre-restore backup is kept too: {pre_restore}." if pre_restore else ""
        super().__init__(
            f"{what} The restore was rolled back: the state folder is exactly as it was.{kept}",
            "fix the cause above, then run horkos restore again.",
            code="restore.failed-rolled-back",
        )


def fail(out: Console, error: BackupError, result: dict[str, JsonValue]) -> NoReturn:
    """End the command with `error`: in words, or with --json as one JSON document holding
    `result` too, such as the command's name, so a script always gets JSON."""
    if isinstance(error, VerifyFailed):
        result = result | {"check": error.check}
    stop(out, result, error.what, error.fix, error.exit_code, error_code=error.code)
