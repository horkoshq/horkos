"""Two processes: a live backup's .partial, while another process holds backup.lock, is never
touched; and the server's scheduler and horkos backup auto run started together never make two
backups at once, nor tear the status file."""

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from horkos.backups.automatic.run import run_scheduled
from horkos.backups.contents import AUTO_STATUS
from horkos.backups.errors import BackupError
from tests.backups.automatic.kit import Clock, automatic, clock, job_of
from tests.backups.automatic.other_process import PARTIAL
from tests.backups.kit import Built, build

__all__ = ["clock"]
SERVER = Path(__file__).parents[3]


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path)


def other(mode: str, built: Built, out: Path, *extra: str) -> subprocess.Popen[str]:
    command = [sys.executable, "-m", "tests.backups.automatic.other_process", mode,
               str(built.state), str(built.config), str(out), *extra]  # fmt: skip
    return subprocess.Popen(command, cwd=SERVER, stdin=subprocess.PIPE, stdout=subprocess.PIPE,  # noqa: S603
                            stderr=subprocess.PIPE, text=True)  # fmt: skip


def test_a_live_backups_partial_is_never_touched_while_another_process_holds_the_lock(
    built: Built, clock: Clock
) -> None:
    """The danger: the leftover clean-up deleting the file another backup is writing."""
    out = built.root / "out"
    out.mkdir()
    holder = other("hold", built, out)
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "holding"
        with pytest.raises(BackupError) as raised:
            run_scheduled(job_of(built, out), now=clock, wait=0.3)
        assert raised.value.code == "backup.busy"
        assert raised.value.exit_code == 4
        assert (out / PARTIAL).read_bytes() == b"a live backup, half written"
    finally:
        holder.communicate("\n", timeout=30)
    assert holder.returncode == 0
    assert run_scheduled(job_of(built, out), now=clock).outcome == "made"
    assert not (out / PARTIAL).exists(), "once the lock is free, the leftover is removed"


def test_a_same_named_projects_live_partial_in_a_shared_folder_is_never_touched(
    built: Built, clock: Clock, tmp_path: Path
) -> None:
    """The danger: two projects named Acme sharing a backup disk. Their locks are their own, so
    while one writes, the other's run must not take its .partial for a leftover."""
    out = built.root / "out"
    out.mkdir()
    twin = build(tmp_path / "desktop", name="acme-9b21c3")  # Same slug, another project.
    holder = other("hold", twin, out)
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "holding"
        assert run_scheduled(job_of(built, out), now=clock).outcome == "made"
        assert (out / PARTIAL).read_bytes() == b"a live backup, half written"
    finally:
        holder.communicate("\n", timeout=30)
    assert holder.returncode == 0


def test_two_processes_never_make_two_backups_at_once_nor_tear_the_status_file(
    built: Built, clock: Clock
) -> None:
    """The danger: the server and a cron job writing two backups, or the status file, at once."""
    out = built.root / "out"
    out.mkdir()
    status, reading = built.state / AUTO_STATUS, threading.Event()
    torn: list[str] = []

    def read() -> None:
        while not reading.is_set():
            try:
                text = status.read_text(encoding="utf-8")
            except OSError:
                continue  # Missing at first, or, on Windows, being replaced.
            try:
                json.loads(text)
            except ValueError:
                torn.append(text)
            time.sleep(0.002)  # Leave Windows, whose replace waits for readers, a gap.

    reader = threading.Thread(target=read)
    reader.start()
    first, second = other("runs", built, out, "6"), other("runs", built, out, "6")
    try:
        results = [each.communicate(timeout=120) for each in (first, second)]
    finally:
        reading.set()
        reader.join(10)
    assert [each.returncode for each in (first, second)] == [0, 0], results
    assert not (built.root / "overlap").exists(), "two backups ran at once"
    assert torn == []
    said = [line for out_, _ in results for line in out_.split()]
    # A backup that took in the other process's new event leaves it nothing new: unchanged.
    assert sorted(set(said)) <= ["made", "unchanged"]
    assert len(said) == 12
    assert len(automatic(out)) == said.count("made")
    json.loads(status.read_text(encoding="utf-8"))
