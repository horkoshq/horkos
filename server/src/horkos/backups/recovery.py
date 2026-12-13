"""Recovery after a crash: every restore the machine stopped part way is rolled back.

recover_restore runs whenever the state lock is taken (horkos.state.lock), before anything else
reads the folder: horkos serve, ledger migrate, state attach and restore. For each .restore-<id>
folder whose journal isn't done, it rolls the swap back (journal.roll_back), checks the ledger
put back, and logs restore.recovered with what it did. Then it removes every leftover: a done
journal, a rolled-back one, and a folder whose journal was never written, since nothing was moved
before the first journal write. When a rollback can't finish, RecoveryFailed stops whoever took
the lock, and the folder is left as it is, for the next try.
"""

from pathlib import Path

from horkos.backups.disk import remove_tree
from horkos.backups.journal import PREFIX, Journal, read_journal, roll_back
from horkos.ledger import LedgerError, quick_check
from horkos.ledger.connect import open_reader
from horkos.logs import event
from horkos.state import LEDGER_NAME


class RecoveryFailed(OSError):  # noqa: N818 (named for what happened)
    """A restore that stopped part way and can't be rolled back. An OSError, so whoever takes the
    lock refuses as for any folder it can't use, with this message, and nothing reads the folder."""

    code = "state.cant-lock"


def recover_restore(state: Path) -> list[str]:
    """Roll back every restore in `state` that didn't finish, then remove the leftovers of all of
    them. Returns a line for each. Runs holding the state lock."""
    lines: list[str] = []
    for folder in sorted(state.glob(f"{PREFIX}*")):
        journal = read_journal(folder) if folder.is_dir() else None
        if journal is not None and journal.status == "swapping":
            did = _roll_back_checked(journal, state)
            line = (
                f"Rolled back the restore of {journal.backup}, which stopped part way: "
                + (", ".join(did) or "nothing had been moved yet")
                + f". The pre-restore backup is {journal.pre_restore or 'not needed'}."
            )
            event(
                "restore.recovered",
                line,
                backup=journal.backup,
                restore_id=journal.id,
                pre_restore=journal.pre_restore,
                actions=did,
                folder=state,
            )
            lines.append(line)
        if folder.is_dir():
            remove_tree(folder)
    return lines


def _roll_back_checked(journal: Journal, state: Path) -> list[str]:
    try:
        did = roll_back(journal, state)
        if (ledger := state / LEDGER_NAME).is_file():
            connection = open_reader(ledger)
            try:
                quick_check(connection, ledger)
            finally:
                connection.close()
    except (OSError, LedgerError) as error:
        raise RecoveryFailed(
            f"a restore stopped part way and couldn't be rolled back ({error}). Its files are in "
            f"{journal.folder}; the pre-restore backup is {journal.pre_restore or 'not needed'}"
        ) from error
    return did
