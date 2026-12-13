"""The state folder's lock across real, separate processes, started with sys.executable.

Each test is one rule. They pass on Linux, macOS and Windows: "killed hard" is Popen.kill(),
SIGKILL on POSIX and TerminateProcess on Windows.
"""

import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from horkos.ledger import LedgerStore
from horkos.output import ExitCode
from horkos.state import SERVER, StateLock, StateLocked, read_holder, running_server
from horkos.state.holder import HOLDER_NAME
from tests.ledger.helpers import event
from tests.server.kit import write_config
from tests.state.processes import (
    acquire_after_kill,
    alive,
    holding,
    horkos,
    kill_pid,
    serving,
)

REFUSAL = "error: Another Horkos server is already using this state folder."


def test_a_second_acquire_from_another_process_is_refused_with_the_first_holder(
    tmp_path: Path,
) -> None:
    """StateLock.acquire in this process, while another process holds the folder, raises
    StateLocked with that process's Holder."""
    with holding(tmp_path, SERVER) as holder:
        assert holder.line() == "held"
        with pytest.raises(StateLocked) as caught:
            StateLock.acquire(tmp_path, "ledger migrate")
    assert caught.value.holder is not None
    assert (caught.value.holder.pid, caught.value.holder.purpose) == (holder.pid, SERVER)


def test_a_second_serve_on_the_same_folder_is_refused_and_never_opens_the_ledger(
    tmp_path: Path,
) -> None:
    """Two horkos serve runs on one state folder: the second exits 4 with the refusal, naming
    the first's process and address, and opens no ledger: one it would create is never made,
    and the first's ledger is unchanged."""
    config = write_config(tmp_path)
    state = tmp_path / "state"
    with serving(config) as (first, url):
        ledger = hashlib.sha256((state / "ledger.db").read_bytes()).hexdigest()
        second = horkos("serve", "--config", str(config), "--port", "0")
        other = horkos(
            "serve", "--config", str(config), "--port", "0", "--ledger", str(state / "other.db")
        )
        assert hashlib.sha256((state / "ledger.db").read_bytes()).hexdigest() == ledger
    assert second.returncode == ExitCode.REFUSED
    lines = second.stderr.splitlines()
    assert REFUSAL in lines
    detail = lines[lines.index(REFUSAL) + 1]
    assert detail.startswith(f"  Process {first.pid} started at ")
    assert detail.endswith(f", listening on {url}.")
    assert "fix: stop that server (horkos stop, or Ctrl+C in its terminal)" in second.stderr
    assert "Migrated" not in second.stderr
    assert other.returncode == ExitCode.REFUSED
    assert not (state / "other.db").exists()


def test_a_holder_killed_hard_leaves_no_lock_and_its_server_json_is_overwritten(
    tmp_path: Path,
) -> None:
    """Killed with SIGKILL or TerminateProcess, the holder's lock goes with it: the next acquire
    succeeds, and overwrites the server.json the dead one left."""
    with holding(tmp_path, SERVER) as holder:
        assert holder.line() == "held"
        holder.kill()
        leftover = read_holder(tmp_path)
        assert leftover is not None
        assert leftover.pid == holder.pid
        with acquire_after_kill(tmp_path, "ledger migrate") as lock:
            assert read_holder(tmp_path) == lock.holder
            assert lock.holder.pid != holder.pid


def test_a_child_of_the_holder_never_keeps_the_lock(tmp_path: Path) -> None:
    """The holder starts a long sleep with close_fds=False, then is killed hard. The sleep still
    runs, and the lock is free: the lock's descriptor was never inherited."""
    with holding(tmp_path, SERVER, "--with-child") as holder:
        child = int(holder.line())
        try:
            assert holder.line() == "held"
            holder.kill()
            assert alive(child)
            acquire_after_kill(tmp_path, SERVER).release()
            assert alive(child)
        finally:
            kill_pid(child)


def test_running_server_believes_the_lock_not_server_json(tmp_path: Path) -> None:
    """running_server gives the Holder while a server runs, and None once it's killed hard,
    though its server.json is still there."""
    config = write_config(tmp_path)
    state = tmp_path / "state"
    with serving(config) as (server, url):
        holder = running_server(state)
        assert holder is not None
        assert (holder.pid, holder.purpose, holder.listening) == (server.pid, SERVER, (url,))
        server.kill()
    assert (state / HOLDER_NAME).is_file()
    acquire_after_kill(state, SERVER).release()  # On Windows, waits for the lock to go.
    (state / HOLDER_NAME).write_text(json.dumps(holder.data()), encoding="utf-8")
    assert running_server(state) is None


def test_ledger_migrate_is_refused_while_a_server_runs_and_works_after(tmp_path: Path) -> None:
    """horkos ledger migrate takes the same lock: refused, exit 4, while the server holds the
    folder, and runs once the server has stopped."""
    config = write_config(tmp_path)
    with serving(config) as (server, _):
        refused = horkos("ledger", "migrate", "--check", "--config", str(config), "--json")
        document = json.loads(refused.stdout)
        stopped = server.stop()
    assert refused.returncode == ExitCode.REFUSED
    assert document["error"] == "Another Horkos server is already using this state folder."
    assert document["holder"]["pid"] == server.pid
    assert stopped in (0, 1)  # 0 after SIGTERM's orderly stop; 1 after Windows' hard kill.
    acquire_after_kill(tmp_path / "state", SERVER).release()
    after = horkos("ledger", "migrate", "--check", "--config", str(config))
    assert after.returncode == ExitCode.OK, after.stderr
    assert "The ledger is already version" in after.stdout


def test_the_read_only_ledger_commands_work_beside_a_running_server(tmp_path: Path) -> None:
    """list, show, stats, export, path and check take no lock. Run all at once, beside it."""
    config = write_config(tmp_path)
    (tmp_path / "state").mkdir()
    with LedgerStore.create(tmp_path / "state" / "ledger.db") as store:
        store.append(event(1))
    commands = [["list"], ["show", "1"], ["stats"], ["export"], ["path"], ["check"]]

    def run(command: list[str]) -> subprocess.CompletedProcess[str]:
        return horkos("ledger", *command, "--config", str(config))

    with serving(config), ThreadPoolExecutor(len(commands)) as pool:
        results = list(pool.map(run, commands))
    for command, result in zip(commands, results, strict=True):
        assert result.returncode == ExitCode.OK, (command, result.stderr)


def test_two_state_folders_run_two_servers_side_by_side(tmp_path: Path) -> None:
    """One state folder, one server: two folders are two rooms, and both run."""
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    with serving(write_config(first)) as (one, url_one), serving(write_config(second)) as (two, _):
        assert url_one.startswith("http://127.0.0.1:")
        holders = running_server(first / "state"), running_server(second / "state")
        assert [each.pid if each else None for each in holders] == [one.pid, two.pid]
