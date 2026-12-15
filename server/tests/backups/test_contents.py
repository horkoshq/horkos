"""What a backup holds and never holds: the member names a backup may carry, INCLUDED with a
reader for each entry, and EXCLUDED naming every file of the state folder no backup may hold."""

import fnmatch
import posixpath
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from horkos.access.formats import ACCESS_TOKEN
from horkos.backups import contents as c
from horkos.backups.disk import work_folder
from horkos.backups.excluded import EXCLUDED
from horkos.backups.journal import PREFIX as RESTORE_PREFIX
from horkos.backups.lock import LOCK as BACKUP_LOCK
from horkos.backups.readers import READERS
from horkos.state import LEDGER_NAME
from horkos.state.holder import HOLDER_NAME
from horkos.state.lock import LOCK_NAME


@pytest.mark.parametrize(
    "name",
    [
        c.MANIFEST,
        c.DIGEST,
        c.LEDGER,
        c.PROJECT,
        "config/horkos.yaml",
        "config/roles/a.md",
        "logs/horkos.log",
        "logs/horkos-2026-12-13.jsonl",
        "state/files/sha256/9f/9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
    ],
)
def test_the_names_horkos_writes_are_members(name: str) -> None:
    assert c.member_problem(name) is None


@pytest.mark.parametrize(
    ("name", "problem"),
    [
        ("state/other.db", "it isn't a name a backup holds"),
        ("/etc/passwd", "it isn't a name a backup holds"),
        ("../evil", "it isn't a name a backup holds"),
        ("logs", "it isn't a name a backup holds"),
        ("config/" + "a" * c.MAX_NAME, "it isn't a name a backup holds"),
        ("config/", "a part of it isn't a plain file name"),
        ("config/../../evil", "a part of it isn't a plain file name"),
        ("config/./a.md", "a part of it isn't a plain file name"),
        ("config//a.md", "a part of it isn't a plain file name"),
        ("config/a\\..\\b", "a part of it isn't a plain file name"),
        ("config/CON.md", "a part of it isn't a plain file name"),
        ("logs/old/horkos.log", "a log file is never in a folder of its own"),
        *(
            (f"state/files/{name}", "it isn't a stored file's name")
            for name in (
                "incoming/0a1b2c3d4e5f.part",
                f"sha256/9f/{'9f' * 32}.part",
                f"sha256/zz/zz{'0' * 62}",
                f"sha256/ab/{'9f' * 32}",
                f"sha256/9F/9F{'0' * 62}",
                f"sha256/../{'9f' * 32}",
            )
        ),
    ],
)
def test_any_other_name_is_refused_with_its_reason(name: str, problem: str) -> None:
    assert c.member_problem(name) == problem


@given(st.lists(st.sampled_from(["config", "logs", "..", ".", "", "a.md", "b", "/"]), min_size=1,
                max_size=5))  # fmt: skip
def test_an_accepted_name_always_stays_inside_the_folder_it_is_written_to(parts: list[str]) -> None:
    name = "/".join(parts)
    if c.member_problem(name) is None:
        written = posixpath.normpath(posixpath.join("/where", name))
        assert written.startswith("/where/")
        assert ".." not in name.split("/")


def test_every_included_entry_has_its_reader_in_order_and_a_reason() -> None:
    assert [each.name for each in c.INCLUDED] == list(READERS)
    assert [each.name for each in c.INCLUDED] == [
        c.LEDGER,
        c.PROJECT,
        c.FILES,
        c.CONFIG,
        c.LOGS_PREFIX,
    ]
    assert all(each.reason.endswith(".") for each in c.INCLUDED)


def excluded(name: str) -> bool:
    return any(fnmatch.fnmatch(name, p) for each in EXCLUDED for p in each.patterns)


def test_secrets_top_the_excluded_list_with_where_they_live_instead() -> None:
    first = EXCLUDED[0]
    assert first.what == "Secrets"
    assert first.patterns == ()
    assert "keychain" in first.reason


@pytest.mark.parametrize(
    "name",
    [
        LOCK_NAME,
        BACKUP_LOCK,
        HOLDER_NAME,
        ACCESS_TOKEN,
        f"{LEDGER_NAME}-wal",
        f"{LEDGER_NAME}-shm",
        f"{LEDGER_NAME}.v1.bak",
        f"{LEDGER_NAME}.v1-2.bak",
        "backups",
        f"{RESTORE_PREFIX}abc123",
        c.AUTO_STATUS,
    ],
)
def test_every_file_of_the_state_folder_no_backup_holds_is_named_excluded(name: str) -> None:
    assert excluded(name)


def test_a_backups_own_work_folder_is_named_excluded(tmp_path: Path) -> None:
    assert excluded(work_folder(tmp_path).name)


def test_nothing_a_backup_holds_is_excluded() -> None:
    assert not excluded(LEDGER_NAME)
    assert not excluded(c.PROJECT.split("/")[1])
    assert all(each.reason.endswith(".") for each in EXCLUDED)
