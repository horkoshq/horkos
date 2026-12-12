"""Opening an older ledger: refused by default, backed up and migrated with migrate="auto",
refused by readers, and a newer one always refused. With fake versions 2 and 3."""

import os
from pathlib import Path

import pytest

from horkos.ledger import LedgerError, LedgerReader, LedgerStore, MigrationError, fold
from horkos.ledger.migrations.registry import read_migration
from tests.ledger.helpers import event
from tests.ledger.migrations.fakes import (
    FAKE_MIGRATIONS,
    event_rows,
    make_v1_ledger,
    use_fake_versions,
    version_of,
)

READER_FIX = (
    "run horkos ledger migrate, which backs it up first. Once the room server writes the ledger, "
    "it does the same when it starts."
)


@pytest.fixture(autouse=True)
def fake_versions(monkeypatch: pytest.MonkeyPatch) -> None:
    use_fake_versions(monkeypatch)


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    return make_v1_ledger(tmp_path / "ledger.db", 12)


def test_an_older_ledger_is_refused_by_default(ledger: Path) -> None:
    with pytest.raises(LedgerError) as caught:
        LedgerStore.open(ledger)
    assert caught.value.what == (
        f"This ledger is version 1, and this Horkos reads version 3: {ledger}."
    )
    assert caught.value.fix == "run horkos ledger migrate, which backs it up first."
    assert version_of(ledger) == 1
    assert not list(ledger.parent.glob("*.bak"))


def test_auto_backs_up_then_migrates_then_opens(ledger: Path) -> None:
    before = event_rows(ledger)
    with LedgerStore.open(ledger, migrate="auto") as store:
        done = store.migrated
        assert done is not None
        assert (done.from_version, done.to_version) == (1, 3)
        assert done.backup == ledger.with_name("ledger.db.v1.bak")
        assert done.steps == FAKE_MIGRATIONS
        assert store.stats().user_version == 3
        stored = store.append(event(13))
        assert stored.seq == 13
        assert fold(store, 0, lambda count, _: count + 1) == 13
    assert version_of(ledger) == 3
    assert event_rows(ledger)[:12] == before
    assert version_of(done.backup) == 1
    assert event_rows(done.backup) == before


def test_auto_on_an_up_to_date_ledger_does_nothing(ledger: Path) -> None:
    with LedgerStore.open(ledger, migrate="auto") as store:
        assert store.migrated is not None
    with LedgerStore.open(ledger, migrate="auto") as store:
        assert store.migrated is None
    assert [each.name for each in ledger.parent.glob("*.bak")] == ["ledger.db.v1.bak"]


def test_create_migrates_an_existing_ledger_too(ledger: Path) -> None:
    with pytest.raises(LedgerError, match="version 1"):
        LedgerStore.create(ledger)
    with LedgerStore.create(ledger, migrate="auto") as store:
        assert store.migrated is not None


def test_a_new_ledger_is_made_at_the_current_version(tmp_path: Path) -> None:
    with LedgerStore.create(tmp_path / "ledger.db") as store:
        assert store.migrated is None
        assert store.stats().user_version == 3


def test_a_second_backup_never_overwrites_the_first(ledger: Path) -> None:
    first = ledger.with_name("ledger.db.v1.bak")
    first.write_bytes(b"an older backup")
    with LedgerStore.open(ledger, migrate="auto") as store:
        assert store.migrated is not None
        assert store.migrated.backup == ledger.with_name("ledger.db.v1-2.bak")
    assert first.read_bytes() == b"an older backup"


def test_a_failed_step_leaves_the_last_good_version_and_names_the_backup(
    ledger: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = read_migration(
        "0003_index_streams_and_types.sql", "-- Break\nCREATE INDEX i ON no_such_table (a);\n"
    )
    monkeypatch.setattr("horkos.ledger.migrations.SCHEMA_MIGRATIONS", (FAKE_MIGRATIONS[0], broken))
    with pytest.raises(MigrationError) as caught:
        LedgerStore.open(ledger, migrate="auto")
    backup = ledger.with_name("ledger.db.v1.bak")
    assert caught.value.backup == backup
    assert caught.value.what.endswith("The ledger was left at version 2.")
    assert caught.value.fix.startswith(f"the backup made first is {backup}. Report the error at")
    assert version_of(ledger) == 2
    assert version_of(backup) == 1


def test_a_failed_backup_changes_nothing(ledger: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def full(*_: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("horkos.ledger.backup._copy", full)
    with pytest.raises(LedgerError) as caught:
        LedgerStore.open(ledger, migrate="auto")
    assert caught.value.what == f"Couldn't back up the ledger at {ledger}: No space left on device."
    assert caught.value.fix.endswith("The ledger wasn't changed.")
    assert version_of(ledger) == 1
    assert not list(ledger.parent.glob("*.bak"))


def test_a_newer_ledger_is_always_refused_naming_the_newest_backup(
    ledger: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with LedgerStore.open(ledger, migrate="auto"):
        pass
    older = ledger.with_name("ledger.db.v0.bak")
    older.write_bytes(b"")
    os.utime(older, ns=(1, 1))  # Made long before the migration's backup.
    monkeypatch.setattr("horkos.ledger.layout.SCHEMA_VERSION", 2)  # An older Horkos.
    for migrate in ("refuse", "auto"):
        with pytest.raises(LedgerError) as caught:
            LedgerStore.open(ledger, migrate=migrate)
        assert caught.value.what == (
            f"This ledger is version 3, from a newer Horkos: {ledger}. This one reads version 2."
        )
        backup = ledger.with_name("ledger.db.v1.bak")
        assert caught.value.fix == f"update Horkos, or restore the backup it made: {backup}."


def test_a_reader_never_migrates(ledger: Path) -> None:
    with pytest.raises(LedgerError) as caught:
        LedgerReader.open(ledger)
    assert caught.value.fix == READER_FIX
    assert version_of(ledger) == 1
    assert not list(ledger.parent.glob("*.bak"))
