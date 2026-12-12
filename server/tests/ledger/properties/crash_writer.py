"""The writer the crash test kills: it appends batches of three keyed events, and after each
commit prints the batch's number on a line of its own, flushed, as its acknowledgement.

Run as a script, with the ledger's real settings: python crash_writer.py LEDGER. It writes until
it's killed, or for at most a minute, then exits.
"""

import sys
import time
from pathlib import Path

from horkos.ledger import LedgerStore, NewEvent

BATCH = 3
LIMIT_SECONDS = 60


def batch(number: int) -> list[NewEvent]:
    """Batch `number`: three events whose payloads say which batch and which of the three."""
    return [
        NewEvent(
            f"unit:U-{number % 7}",
            "unit.queued",
            "horkos",
            {"batch": number, "part": part, "text": "Acme " * (number % 50)},
            key=f"batch-{number}-{part}",
        )
        for part in range(BATCH)
    ]


def main(path: Path) -> None:
    stop = time.monotonic() + LIMIT_SECONDS
    with LedgerStore.create(path) as store:
        number = store.stats().count // BATCH
        while time.monotonic() < stop:
            number += 1
            store.append_many(batch(number))
            sys.stdout.write(f"{number}\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
