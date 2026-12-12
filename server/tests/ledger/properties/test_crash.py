"""A crash loses nothing committed: a writer process acknowledges each commit, and is killed at
a random point. Then every acknowledged event is there and intact, no batch is there in part,
the quick check passes, and replay works. Twenty runs, with different timings, side by side.
Each line of output says what a run found, and how many tries opening the ledger took if more
than one.

Popen.kill sends SIGKILL on Linux and macOS and calls TerminateProcess on Windows: the writer
gets no chance to finish anything, as in a crash.
"""

import os
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from horkos.ledger import LedgerError, LedgerStore, full_check, iter_events
from horkos.ledger.errors import DamagedError
from tests.ledger.properties.crash_writer import BATCH, batch

WRITER = Path(__file__).with_name("crash_writer.py")
RUNS = 20
SEED = 20261212
WORKERS = max(1, min(8, (os.cpu_count() or 2) - 1))
"""Runs side by side, each a process writing its own ledger: bounded, leaving a core free."""
TIMEOUT = 60
OPEN_WAIT = 10


def crash_once(run: int) -> str:
    """One run: wait for a random number of acknowledgements, maybe a moment more, then kill.
    Returns a line saying what it found; raises AssertionError when something was lost."""
    chance = random.Random(SEED + run)  # noqa: S311 - timings, not secrets
    wanted = chance.randint(1, 40)
    linger = chance.choice([0.0, 0.0, 0.001, 0.005, 0.02])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = Path(folder) / "ledger.db"
        writer = subprocess.Popen(  # noqa: S603 - our own script, with this Python
            [sys.executable, str(WRITER), str(path)],
            stdout=subprocess.PIPE,
            text=True,
        )
        assert writer.stdout is not None
        acknowledged = 0
        try:
            deadline = time.monotonic() + TIMEOUT
            while acknowledged < wanted and time.monotonic() < deadline:
                line = writer.stdout.readline()
                if not line:
                    break
                acknowledged = int(line)
            time.sleep(linger)
        finally:
            writer.kill()
            rest, _ = writer.communicate(timeout=TIMEOUT)
        acknowledged = max([acknowledged, *(int(line) for line in rest.split())])
        assert acknowledged >= 1, f"run {run}: the writer acknowledged nothing"
        return f"run {run}: " + check(path, acknowledged)


def opened(path: Path) -> tuple[LedgerStore, int]:
    """The ledger, opened as soon as it can be, and how many tries that took.

    A killed process's files can stay held for a moment after it's gone, on Windows above all,
    and SQLite then can't read them yet. That isn't damage, which raises DamagedError at once,
    so it's tried again, for at most OPEN_WAIT seconds.
    """
    deadline = time.monotonic() + OPEN_WAIT
    tries = 1
    while True:
        try:
            return LedgerStore.open(path), tries  # Opening runs the quick check.
        except DamagedError:
            raise
        except LedgerError:
            if time.monotonic() > deadline:
                raise
        time.sleep(0.05 * tries)
        tries += 1


def check(path: Path, acknowledged: int) -> str:
    store, tries = opened(path)
    with store:
        events = list(iter_events(store))
    assert [event.seq for event in events] == list(range(1, len(events) + 1))
    assert len(events) % BATCH == 0, f"a batch is there in part: {len(events)} events"
    batches = len(events) // BATCH
    assert batches >= acknowledged, f"{acknowledged} acknowledged, {batches} found"
    for number in range(1, batches + 1):
        found = events[(number - 1) * BATCH : number * BATCH]
        for event, expected in zip(found, batch(number), strict=True):
            assert (event.stream, event.key, dict(event.payload)) == (
                expected.stream,
                expected.key,
                dict(expected.payload),
            )
    assert full_check(path) == []
    waited = f", opened on try {tries}" if tries > 1 else ""
    return f"{acknowledged} acknowledged, {batches} found{waited}"


def test_a_crash_loses_nothing_committed(capsys: pytest.CaptureFixture[str]) -> None:
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(crash_once, range(RUNS)))
    with capsys.disabled():  # Shown on a pass too, so CI's log has each system's runs.
        print("\n" + "\n".join(results))
    assert len(results) == RUNS
