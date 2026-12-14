"""automatic_status() and the screen of horkos backup auto: whether the server's scheduler is
running, needs a restart or isn't there; the first line when something's wrong; the same-disk
warning; and the status file's last backup, next backup and what's kept."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from horkos.backups.automatic import status as status_module
from horkos.backups.automatic.commands import status_data
from horkos.backups.automatic.run import run_scheduled
from horkos.backups.automatic.screen import due_words, every_words, screen
from horkos.backups.automatic.status import automatic_status
from horkos.backups.automatic.status_file import Attempt, Status, read_status, write_status
from horkos.config import LoadedConfig, load_config
from horkos.state.holder import Holder
from tests.backups.automatic.kit import Clock, clock, job_of
from tests.backups.kit import Built, build

__all__ = ["clock"]
ROLES = (
    "operator:\n  name: Dana Ortiz\n  handle: dana\nrepos:\n  - id: acme\n    path: ~/code/acme\n"
)


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path)


def configured(built: Built, automatic: str) -> LoadedConfig:
    """`built`'s project with `automatic` as its backups.automatic section."""
    text = (f"version: 2\nproject:\n  name: Acme\n{ROLES}agents:\n  - id: a\n    role: roles/a.md\n"
            f"backups:\n  automatic:\n{automatic}")  # fmt: skip
    file = built.config / "horkos.yaml"
    file.write_text(text, encoding="utf-8")
    return load_config(file, environ={}, cwd=built.config)


def server(monkeypatch: pytest.MonkeyPatch, found: Holder | None) -> None:
    """Make `found` the state folder's lock holder, or no one when None."""

    def running(_: Path) -> Holder | None:
        return found

    monkeypatch.setattr(status_module, "running_server", running)


def no_server(monkeypatch: pytest.MonkeyPatch) -> None:
    server(monkeypatch, None)


def holder(started: datetime, purpose: str = "server") -> Holder:
    return Holder(purpose, os.getpid(), started, "1.0", "here")


def test_the_scheduler_is_running_needs_a_restart_or_is_stopped(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: horkos backup auto saying backups happen while no server runs to make them."""
    loaded = configured(built, "    enabled: true\n")
    changed = datetime.fromtimestamp((built.config / "horkos.yaml").stat().st_mtime, UTC)
    servers = {
        "running": holder(changed + timedelta(seconds=5)),
        "restart": holder(changed - timedelta(hours=1)),
        "stopped": holder(changed, purpose="ledger migrate"),
    }
    for expected, found in servers.items():
        server(monkeypatch, found)
        assert automatic_status(loaded, built.state).scheduler == expected
    no_server(monkeypatch)
    assert automatic_status(loaded, built.state).scheduler == "stopped"
    server(monkeypatch, servers["running"])
    (built.config / "horkos.yaml").unlink()
    assert automatic_status(loaded, built.state).scheduler == "running"


def test_the_screen_shows_on_the_schedule_the_last_and_next_backup_and_whats_kept(
    built: Built, clock: Clock, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    usb = tmp_path / "usb"
    usb.mkdir()
    no_server(monkeypatch)
    loaded = configured(built, f"    enabled: true\n    folder: '{usb}'\n    at: '03:30'\n")
    run_scheduled(job_of(built, usb, at="03:30"), now=clock)
    found = automatic_status(loaded, built.state, clock.now)
    lines = screen(found, clock.now)
    assert lines[0] == f"Automatic backups: on, every day at 03:30, in {usb} (another disk)" or (
        lines[0].endswith("(the same disk as the state folder)"))  # fmt: skip
    assert lines[1] == "Not encrypted. Keeping the newest 7."
    assert lines[-4].startswith("Last backup:   just now, 5 events, ")
    assert lines[-4].endswith(", verified")
    assert lines[-3].startswith("Next backup:   ")
    assert lines[-2].startswith("Kept:          1 automatic backup, ")
    assert lines[-1] == "Scheduler:     the server isn't running, so none is made until it is, " \
        "or until the OS scheduler runs horkos backup auto run --if-due"  # fmt: skip
    data = status_data(found)
    assert data["last_backup"]["events"] == 5  # type: ignore[index,call-overload]
    assert data["problem"] is None


def test_failures_come_first_with_the_latest_error_and_its_id(
    built: Built, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The danger: a backup failing for a week with nothing on the screen anyone reads."""
    no_server(monkeypatch)
    loaded = configured(built, "    enabled: true\n")
    when = datetime(2026, 12, 1, tzinfo=UTC)
    attempt = Attempt(when, "failed", "failed", "c69fd0de", "backup.failed", "The disk said no.", 1)
    write_status(built.state, Status(last_attempt=attempt, failures=3))
    found = automatic_status(loaded, built.state, when)
    assert screen(found, when)[0] == (
        "! The last 3 automatic backups failed. The latest error: The disk said no. Run horkos "
        "logs --error c69fd0de."
    )
    write_status(built.state, Status(last_attempt=attempt, failures=1))
    assert automatic_status(loaded, built.state, when).problem.startswith(
        "! The last automatic backup failed. The latest error: ")  # fmt: skip


def test_a_missing_folder_comes_first_and_is_never_created(
    built: Built, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    no_server(monkeypatch)
    missing = tmp_path / "usb" / "horkos"
    loaded = configured(built, f"    enabled: true\n    folder: '{missing}'\n")
    found = automatic_status(loaded, built.state)
    assert found.problem == (
        f"! The backup folder {missing} isn't there. Is the disk plugged in and mounted?"
    )
    assert not missing.exists()


def test_the_same_disk_is_warned_about_on_the_screen(
    built: Built, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_server(monkeypatch)
    found = automatic_status(configured(built, "    enabled: true\n"), built.state)
    lines = screen(found, datetime.now(UTC))
    assert lines[0].endswith("(the same disk as the state folder)")
    assert lines[2] == ("These backups won't survive that disk failing: set "
                        "backups.automatic.folder to a folder on another disk.")  # fmt: skip


def test_without_a_state_folder_the_status_is_empty_and_off(built: Built) -> None:
    found = automatic_status(configured(built, "    enabled: false\n"), None)
    assert (found.scheduler, found.next_due, found.kept, found.problem) == ("stopped", None, (), "")
    assert read_status(built.state) is None


def test_the_words_for_how_often_and_when() -> None:
    now = datetime(2026, 12, 1, 12, tzinfo=UTC)
    cases = [("1h", None), ("6h", None), ("1d", "03:30"), ("7d", None)]
    words = ["every hour", "every 6 hours", "every day at 03:30", "every 7 days"]
    assert [every_words(*each) for each in cases] == words
    assert due_words(now, now) == "now, at the next check"
    assert due_words(now + timedelta(minutes=40), now) == "in 40 minutes"
    local = (now + timedelta(days=9)).astimezone()
    assert due_words(now + timedelta(days=9), now) == f"{local:%Y-%m-%d} at {local:%H:%M}"


def test_an_unplugged_disks_folder_is_on_no_disk_and_gets_no_same_disk_warning(
    built: Built, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The danger: telling the user an unplugged USB disk is the state folder's own disk."""
    no_server(monkeypatch)
    missing = tmp_path / "media" / "usb" / "horkos"
    found = automatic_status(configured(built, f"    enabled: true\n    folder: '{missing}'\n"),
                             built.state)  # fmt: skip
    lines = screen(found, datetime.now(UTC))
    assert lines[1].endswith(f"in {missing} (not there now)")
    assert not any("won't survive" in line for line in lines)
