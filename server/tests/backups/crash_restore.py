"""The restore the crash tests kill: it restores a backup, and right after journal write number
STEP it prints "written STEP" and waits to be killed, holding the state lock, as a machine that
loses power there would leave it.

Run from the server folder: python -m tests.backups.crash_restore STATE CONFIG BACKUP STEP. It
waits at most a minute, then exits without finishing, so a test that fails never leaves it behind.
"""

import sys
import time
from pathlib import Path

from horkos.backups import journal
from horkos.backups.contents import Sources
from horkos.backups.manifest import ProjectFacts
from horkos.backups.prepare import Request
from horkos.backups.restore import restore

WAIT_SECONDS = 60


def main(state: Path, config: Path, backup: Path, step: int) -> None:
    written = 0

    def after_write(_: journal.Journal) -> None:
        nonlocal written
        written += 1
        if written == step:
            print(f"written {step}", flush=True)
            time.sleep(WAIT_SECONDS)
            raise SystemExit(3)  # Never reached in the tests: they kill it first.

    journal.AFTER_WRITE = after_write
    sources = Sources(state, state / "ledger.db", config / "horkos.yaml", ("roles/a.md",))
    project = ProjectFacts(state.name, "Acme", str(config))
    restore(Request(backup, None, sources, project), lambda _: None)
    print("finished", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
