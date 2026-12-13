"""Retention: only this project's own expired automatic backups are ever deleted, the newest never,
the rules keep the union of keep_last and keep_days, and a dry run deletes nothing."""

import os
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from horkos.backups.automatic import retention
from horkos.backups.automatic.retention import Ours, expired, ours, prune
from tests.backups.kit import Built, backup, build
from tests.log_kit import Logs

NOW = datetime(2026, 12, 13, 12, tzinfo=UTC)
ID = "acme-0a1b2c"


def stamp(days_ago: float) -> str:
    return f"{NOW - timedelta(days=days_ago):%Y%m%dT%H%M%SZ}"


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path)


def plain(built: Built, folder: Path, name: str) -> Path:
    """A real, plain backup of `built`, renamed to `name` in `folder`."""
    made = backup(built, folder=folder).path
    return made.rename(folder / name)


def test_a_folder_of_everything_loses_only_this_projects_expired_automatic_backups(
    built: Built, tmp_path: Path, logs: Logs
) -> None:
    """The danger: retention deleting a backup Horkos didn't make as automatic for this project."""
    folder = tmp_path / "shared"
    folder.mkdir()
    keep = {
        f"acme-{stamp(400)}.horkos-backup",  # Manual.
        f"pre-restore-{stamp(400)}.horkos-backup",  # Pre-restore.
        f"other-auto-{stamp(400)}.horkos-backup.age",  # Another project's automatic.
        f".acme-auto-{stamp(0)}.horkos-backup.partial",  # A backup in progress.
        f"acme-auto-{stamp(400)}.horkos-backup.bak",  # Named almost like ours.
        "notes.txt",
    }
    for name in keep:
        (folder / name).write_bytes(b"not ours to touch")
    other_project = backup(build(tmp_path / "beta", name="beta-0a1b2c"), folder=tmp_path / "b")
    shutil.copy(other_project.path, folder / f"acme-auto-{stamp(300)}.horkos-backup")
    target = folder / f"acme-{stamp(500)}.horkos-backup"
    target.write_bytes(b"x")
    link = folder / f"acme-auto-{stamp(200)}.horkos-backup.age"
    try:
        os.symlink(target, link)
        linked = True
    except OSError:  # Windows refuses a link to a user without the right.
        linked = False
    ours_kept = [plain(built, folder, f"acme-auto-{stamp(days)}.horkos-backup") for days in (1, 0)]
    expired_ones = [plain(built, folder, f"acme-auto-{stamp(days)}.horkos-backup")
                    for days in (40, 30)]  # fmt: skip
    (folder / f"acme-auto-{stamp(50)}.horkos-backup.age").write_bytes(b"age-encryption.org/v1")
    sealed = f"acme-auto-{stamp(50)}.horkos-backup.age"  # On this project's record of its own.
    gone = prune(
        folder, "acme", ID, keep_last=2, keep_days=None, now=NOW, owned=frozenset([sealed])
    )
    assert [each.path.name for each in gone] == [
        f"acme-auto-{stamp(50)}.horkos-backup.age",
        *(each.name for each in expired_ones),
    ]
    left = {each.name for each in folder.iterdir()}
    assert keep | {each.name for each in ours_kept} <= left
    assert f"acme-auto-{stamp(300)}.horkos-backup" in left  # Another project's manifest.
    assert os.path.lexists(link) == linked  # A link is never ours, so never deleted.
    pruned = [record["fields"] for record in logs.events("backup.auto_pruned")]
    assert [each["path"] for each in pruned] == [str(each.path) for each in gone]  # type: ignore[index]
    assert pruned[0]["rule"] == "not among the newest 2"  # type: ignore[index]


def test_the_newest_is_never_deleted_whatever_the_rules_say() -> None:
    """The danger: the only good copy deleted because it's old."""
    one = [Ours(Path(f"acme-auto-{stamp(900)}.horkos-backup"), NOW - timedelta(days=900), 1, 1)]
    assert expired(one, 1, 1, NOW) == []
    two = [Ours(Path("a"), NOW - timedelta(days=900), 1, 1), *one]
    assert [each.path for each in expired(sorted(two, key=lambda e: e.created), 1, 1, NOW)] == [
        Path("a")]  # fmt: skip


@pytest.mark.parametrize(
    ("keep_last", "keep_days", "kept"),
    [
        (7, None, [0, 1, 2, 3, 4, 5, 6]),
        (3, None, [0, 1, 2]),
        (3, 30, list(range(30))),  # keep_days keeps more than keep_last.
        (40, 7, list(range(40))),  # keep_last keeps more than keep_days.
        (1, 1, [0]),
        (1, 2, [0, 1]),
        (5, 3, [0, 1, 2, 3, 4]),
        (1000, 3650, list(range(60))),
    ],
)
def test_a_backup_is_kept_when_either_rule_keeps_it(keep_last: int, keep_days: int | None,
                                                    kept: list[int]) -> None:  # fmt: skip
    """Daily backups 0 to 59 days old: kept is the union of the two rules, nothing else."""
    found = [Ours(Path(str(days)), NOW - timedelta(days=days, minutes=1), 1, 1)
             for days in reversed(range(60))]  # fmt: skip
    gone = {int(each.path.name) for each in expired(found, keep_last, keep_days, NOW)}
    assert sorted(set(range(60)) - gone) == kept
    order = [int(each.path.name) for each in expired(found, keep_last, keep_days, NOW)]
    assert order == sorted(order, reverse=True), "deleted oldest first"


def test_a_dry_run_deletes_nothing(built: Built, tmp_path: Path) -> None:
    folder = tmp_path / "f"
    folder.mkdir()
    made = [plain(built, folder, f"acme-auto-{stamp(days)}.horkos-backup") for days in (3, 2, 1)]
    gone = prune(folder, "acme", ID, keep_last=1, keep_days=None, now=NOW, dry_run=True)
    assert [each.path for each in gone] == made[:2]
    assert all(each.exists() for each in made)


def test_ours_reads_nothing_from_a_missing_folder_and_orders_by_time_then_number(
    built: Built, tmp_path: Path
) -> None:
    assert ours(tmp_path / "missing", "acme", ID) == []
    folder = tmp_path / "f"
    folder.mkdir()
    for name in (f"acme-auto-{stamp(1)}-2.horkos-backup", f"acme-auto-{stamp(1)}.horkos-backup"):
        plain(built, folder, name)
    assert [each.number for each in ours(folder, "acme", ID)] == [1, 2]


def test_a_backup_that_cannot_be_deleted_is_kept_and_not_reported(
    built: Built, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "f"
    folder.mkdir()
    for days in (2, 1):
        plain(built, folder, f"acme-auto-{stamp(days)}.horkos-backup")

    def refuse(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError("in use")

    monkeypatch.setattr(Path, "unlink", refuse)
    assert prune(folder, "acme", ID, keep_last=1, keep_days=None, now=NOW) == []
    assert len(list(folder.iterdir())) == 2


def test_the_project_ids_remembered_are_bounded(
    built: Built, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: a server running for a year growing its memory with every backup it saw."""
    folder = tmp_path / "f"
    folder.mkdir()
    for days in (2, 1, 0):
        plain(built, folder, f"acme-auto-{stamp(days)}.horkos-backup")
    monkeypatch.setattr(retention, "SEEN_MAX", 2)
    monkeypatch.setattr(retention, "_seen", {})
    assert len(ours(folder, "acme", ID)) == 3
    assert len(retention._seen) <= 2  # pyright: ignore[reportPrivateUsage]


def test_a_same_named_projects_encrypted_backups_are_never_deleted(tmp_path: Path) -> None:
    """The danger: two projects named Acme, a laptop's and a desktop's, sharing one backup disk.
    Their backups share the slug, and an encrypted one's manifest can't say whose it is."""
    folder = tmp_path / "shared"
    folder.mkdir()
    mine = [f"acme-auto-{stamp(days)}.horkos-backup.age" for days in (9, 5, 1)]
    theirs = [f"acme-auto-{stamp(days)}.horkos-backup.age" for days in (8, 4, 0)]
    for name in mine + theirs:
        (folder / name).write_bytes(b"age-encryption.org/v1")
    owned = frozenset(mine)
    assert [each.path.name for each in ours(folder, "acme", ID, owned)] == mine
    gone = prune(folder, "acme", ID, keep_last=1, keep_days=None, now=NOW, owned=owned)
    assert [each.path.name for each in gone] == mine[:2]
    assert sorted(each.name for each in folder.iterdir()) == sorted([mine[2], *theirs])
    assert prune(folder, "acme", ID, keep_last=1, keep_days=None, now=NOW) == []
