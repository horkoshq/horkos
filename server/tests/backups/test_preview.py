"""preview.py: what horkos restore says before it asks and after it's done. A ledger's numbers and
a span of time in words, the difference and whether it loses events, whether the config snapshot
differs from the files now, and the facts after: config, an older schema, secrets not set here."""

import hashlib
import os
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from horkos.backups import preview
from horkos.backups.manifest import FORMAT, FileEntry, LedgerFacts, Manifest, ProjectFacts
from horkos.backups.preview import after, config_differs, difference, moment, span
from horkos.config import LoadedConfig
from horkos.ledger import SCHEMA_VERSION
from horkos.secrets import backends, keychain
from tests.config.loader.files import load

MINUTE, HOUR, DAY = 60_000_000, 3_600_000_000, 86_400_000_000
T = 1_797_175_740_000_000
"""2026-12-13 15:29:00 UTC, in microseconds."""


def facts(events: int, last_seq: int | None = None, last_time: int | None = T) -> LedgerFacts:
    return LedgerFacts(
        SCHEMA_VERSION, events, 1, events if last_seq is None else last_seq, last_time
    )


def manifest(*files: FileEntry, ledger: LedgerFacts | None = None) -> Manifest:
    return Manifest(FORMAT, "0.1.0", datetime(2026, 12, 13, 15, 30, tzinfo=UTC),
                    ProjectFacts("acme-0a1b2c", "Acme", "/p"), ledger or facts(3), bool(files),
                    False, (FileEntry("state/ledger.db", 10, "0" * 64), *files))  # fmt: skip


def entry(name: str, path: Path) -> FileEntry:
    data = path.read_bytes()
    return FileEntry(f"config/{name}", len(data), hashlib.sha256(data).hexdigest())


@pytest.fixture
def loaded(tmp_path: Path) -> LoadedConfig:
    return load(tmp_path)


@pytest.fixture
def snapshot(loaded: LoadedConfig) -> tuple[FileEntry, FileEntry]:
    return entry("horkos.yaml", loaded.file), entry(
        "roles/reviewer.md", loaded.folder / "roles" / "reviewer.md"
    )


@pytest.mark.parametrize(
    ("ledger", "words"),
    [
        (facts(1204), "1204 events, the last at 2026-12-13 15:29 UTC"),
        (facts(1), "1 event, the last at 2026-12-13 15:29 UTC"),
        (facts(0, 0, None), "0 events, none yet"),
    ],
)
def test_a_ledgers_numbers_in_words(ledger: LedgerFacts, words: str) -> None:
    assert moment(ledger) == words


@pytest.mark.parametrize(
    ("micros", "words"),
    [
        (2 * DAY + 5 * HOUR, "2 days"),
        (DAY, "1 day"),
        (DAY - 1, "23 hours"),
        (HOUR, "1 hour"),
        (5 * MINUTE + 59_999_999, "5 minutes"),
        (MINUTE, "1 minute"),
        (MINUTE - 1, "less than a minute"),
        (0, "less than a minute"),
    ],
)
def test_a_span_in_words(micros: int, words: str) -> None:
    assert span(micros) == words


@pytest.mark.parametrize(
    ("current", "words", "dangerous"),
    [
        (None, "This state folder has no events yet: nothing is lost.", False),
        (facts(0, 0, None), "This state folder has no events yet: nothing is lost.", False),
        (facts(421, 421, T + 2 * DAY),
         "This backup is 2 days older than your ledger: 418 events made since it will be replaced.",
         True),
        (facts(4, 4, T + 30 * MINUTE),
         "This backup is 30 minutes older than your ledger: 1 event made since it will be "
         "replaced.",
         True),
        (facts(1, 1, T - HOUR), "This backup has 2 more events than your ledger.", False),
        (facts(2, 2, T - HOUR), "This backup has 1 more event than your ledger.", False),
        (facts(3), "This backup ends at the same event as your ledger.", False),
    ],
    ids=["no-ledger", "empty", "days-older", "one-event-older", "newer", "one-newer", "same"],
)  # fmt: skip
def test_the_difference_and_whether_it_loses_events(
    current: LedgerFacts | None, words: str, dangerous: bool
) -> None:
    assert difference(facts(3), current) == (words, dangerous)


def test_an_empty_backup_older_than_the_ledger_has_no_last_time() -> None:
    assert difference(facts(0, 0, None), facts(2, 2, 3 * HOUR)) == (
        "This backup is 3 hours older than your ledger: 2 events made since it will be replaced.",
        True,
    )


def test_no_snapshot_or_no_config_has_nothing_to_compare(
    loaded: LoadedConfig, snapshot: tuple[FileEntry, ...]
) -> None:
    assert config_differs(manifest(), loaded) is None
    assert config_differs(manifest(*snapshot), None) is None


def test_the_same_config_doesnt_differ(
    loaded: LoadedConfig, snapshot: tuple[FileEntry, ...]
) -> None:
    assert config_differs(manifest(*snapshot), loaded) is False


def test_a_changed_role_differs(loaded: LoadedConfig, snapshot: tuple[FileEntry, ...]) -> None:
    (loaded.folder / "roles" / "reviewer.md").write_text("You review twice.\n", encoding="utf-8")
    assert config_differs(manifest(*snapshot), loaded) is True


def test_a_role_file_gone_now_differs(
    loaded: LoadedConfig, snapshot: tuple[FileEntry, ...]
) -> None:
    (loaded.folder / "roles" / "reviewer.md").unlink()
    assert config_differs(manifest(*snapshot), loaded) is True


def test_another_set_of_files_differs(
    loaded: LoadedConfig, snapshot: tuple[FileEntry, ...]
) -> None:
    assert config_differs(manifest(snapshot[0]), loaded) is True
    extra = FileEntry("config/roles/writer.md", 1, "0" * 64)
    assert config_differs(manifest(*snapshot, extra), loaded) is True


@pytest.fixture
def no_keychain(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.upper().startswith(("HORKOS_SECRET_", "PYTHON_KEYRING_BACKEND")):
            monkeypatch.delenv(name)
    monkeypatch.setattr(keychain, "ALLOWED", {})
    monkeypatch.setattr(backends, "ALLOWED", {})
    monkeypatch.setattr(backends, "ADMITTED_FOR_TESTS", {})


def test_nothing_to_say_after_a_restore_like_the_config_now(
    loaded: LoadedConfig, snapshot: tuple[FileEntry, ...], no_keychain: None
) -> None:
    assert after(manifest(*snapshot), loaded, Path("/b/acme.horkos-backup"), "acme-0a1b2c") == []
    assert after(manifest(), None, Path("/b/acme.horkos-backup"), None) == []


def test_after_a_restore_config_schema_and_secrets_are_named(
    loaded: LoadedConfig, snapshot: tuple[FileEntry, ...], monkeypatch: pytest.MonkeyPatch,
    no_keychain: None,
) -> None:  # fmt: skip
    names = {"backup-passphrase": None, "acme-key": None, "acme-token": None, "acme-hook": None}
    monkeypatch.setattr(preview, "KNOWN_SECRETS", names)
    monkeypatch.setenv("HORKOS_SECRET_ACME_TOKEN", os.urandom(8).hex())  # Set: not named.
    (loaded.folder / "horkos.yaml").write_text("version: 1\n", encoding="utf-8")
    old = manifest(*snapshot, ledger=replace(facts(3), schema_version=SCHEMA_VERSION - 1))
    backup = Path("/b/acme.horkos-backup")  # Backslashes on Windows.
    assert after(old, loaded, backup, "acme-0a1b2c") == [
        ("Config", "the backup's config snapshot differs from yours now, which wasn't changed. "
                   f"Compare: horkos backup show {backup} --config DIR"),
        ("Schema", f"version {SCHEMA_VERSION - 1}: horkos serve migrates it when it next starts, "
                   "with its own backup first."),
        ("Secrets", "backups never hold secrets. Not set here: acme-key, acme-hook. Set them with "
                    "horkos secret set."),
    ]  # fmt: skip
