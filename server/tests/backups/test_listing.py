"""The backups in some folders, newest first, read without decrypting anything: a plain one by its
manifest, an encrypted one by its name; and, when asked, each verified, in a word or two."""

import tempfile
from pathlib import Path

import pytest

from horkos.backups import Keys
from horkos.backups import contents as c
from horkos.backups.listing import check, found_backups, from_name, list_backups, peek
from horkos.backups.manifest import digest_line
from horkos.secrets import SecretValue
from tests.backups.kit import Built, backup, build, members, rebuilt, regular, write_archive

AGE = b"age-encryption.org/v1\n-> scrypt abc 18\n"


@pytest.fixture
def built(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Built:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))  # check's work folders.
    return build(tmp_path, events=3)


@pytest.fixture
def made(built: Built) -> Path:
    return backup(built, folder=built.root / "b").path


def test_each_backup_is_listed_newest_first_with_what_its_manifest_or_name_says(
    built: Built, made: Path
) -> None:
    folder = made.parent
    (folder / "acme-20201213T153000Z.horkos-backup.age").write_bytes(AGE)
    (folder / "other-20991213T153000Z-2.horkos-backup.age").write_bytes(AGE)
    (folder / "renamed.horkos-backup").write_bytes(b"not a backup")
    (folder / "notes.txt").write_text("not listed", encoding="utf-8")
    rows = list_backups([folder])
    assert [Path(str(row["path"])).name for row in rows] == [
        "other-20991213T153000Z-2.horkos-backup.age",
        made.name,
        "acme-20201213T153000Z.horkos-backup.age",
        "renamed.horkos-backup",
    ]
    newest, plain, old, unknown = rows
    assert newest == {
        "path": str(folder / "other-20991213T153000Z-2.horkos-backup.age"),
        "created": "2099-12-13T15:30:00+00:00", "project": "other", "kind": "manual",
        "project_id": None,
        "events": None, "size": len(AGE), "encrypted": True, "verified": None,
    }  # fmt: skip
    assert (plain["project"], plain["project_id"]) == ("acme", built.state.name)
    assert (plain["events"], plain["encrypted"]) == (3, False)
    assert plain["size"] == made.stat().st_size
    assert old["project"] == "acme"
    assert old["created"] == "2020-12-13T15:30:00+00:00"
    assert (unknown["created"], unknown["project"], unknown["project_id"]) == (
        None,
        "renamed",
        None,
    )


def test_the_kind_comes_from_the_name_and_the_project_is_the_slug_for_all_three(
    made: Path,
) -> None:
    """The danger: an automatic backup listed under a project acme-auto, or as a manual one."""
    folder = made.parent
    for name in ("acme-auto-20261213T033000Z.horkos-backup.age",
                 "acme-auto-20261213T033000Z-2.horkos-backup.age",
                 "pre-restore-20261213T033000Z.horkos-backup.age"):  # fmt: skip
        (folder / name).write_bytes(AGE)
    rows = {Path(str(row["path"])).name: row for row in list_backups([folder])}
    found = {name: (row["kind"], row["project"]) for name, row in rows.items()}
    assert found == {
        made.name: ("manual", "acme"),
        "acme-auto-20261213T033000Z.horkos-backup.age": ("automatic", "acme"),
        "acme-auto-20261213T033000Z-2.horkos-backup.age": ("automatic", "acme"),
        "pre-restore-20261213T033000Z.horkos-backup.age": ("pre-restore", "pre-restore"),
    }


def test_the_project_is_always_the_names_and_the_id_the_manifests(made: Path) -> None:
    def no_id(document: dict[str, object]) -> None:
        document["project"] = {"id": None, "name": None, "config_folder": None}

    target = rebuilt(made, made.with_name("beta-20261213T153000Z.horkos-backup"), manifest=no_id)
    [row] = [each for each in list_backups([made.parent]) if each["path"] == str(target)]
    assert (row["project"], row["project_id"]) == ("beta", None)
    assert row["events"] == 3
    assert row["created"] != "2026-12-13T15:30:00+00:00"  # The manifest's time, not the name's.


def test_each_backup_is_found_once_across_folders(made: Path, tmp_path: Path) -> None:
    (made.parent / "folder.horkos-backup").mkdir()
    another_way = made.parent / ".." / made.parent.name
    found = found_backups([made.parent, tmp_path / "missing", made.parent, another_way])
    assert found == [made.resolve()]


@pytest.mark.parametrize(
    ("name", "when", "project"),
    [
        ("acme-0a1b2c-20261213T153000Z.horkos-backup", "2026-12-13T15:30:00+00:00", "acme-0a1b2c"),
        (
            "pre-restore-20261213T153000Z-12.horkos-backup.age",
            "2026-12-13T15:30:00+00:00",
            "pre-restore",
        ),
        ("my-backup.horkos-backup", None, "my-backup.horkos-backup".removesuffix(".horkos-backup")),
        ("20261213T153000Z.horkos-backup", "2026-12-13T15:30:00+00:00", ""),
    ],
)
def test_the_time_and_project_a_name_gives(name: str, when: str | None, project: str) -> None:
    found, said = from_name(Path(name))
    assert (found.isoformat() if found else None, said) == (when, project)


def test_peek_reads_only_a_plain_backups_manifest(made: Path, tmp_path: Path) -> None:
    manifest = peek(made)
    assert manifest is not None
    assert manifest.ledger.events == 3
    found = members(made)
    empty = regular(c.MANIFEST, b"")
    cases = {
        "not gzip": tmp_path / "peek-a",
        "empty tar": write_archive(tmp_path / "peek-b", []),
        "ledger first": write_archive(tmp_path / "peek-c", found[1:]),
        "empty manifest": write_archive(
            tmp_path / "peek-d", [empty, regular(c.DIGEST, digest_line(b""))]
        ),
        "bad manifest": write_archive(tmp_path / "peek-e", [regular(c.MANIFEST, b"{}")]),
        "gone": tmp_path / "gone",
    }
    cases["not gzip"].write_bytes(b"plain")
    assert {what: peek(path) for what, path in cases.items()} == dict.fromkeys(cases)


def test_peek_stops_at_the_header_budget(made: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("horkos.backups.listing.HEADER_BUDGET", 0)
    monkeypatch.setattr("horkos.backups.listing.MAX_MANIFEST", 100)
    assert peek(made) is None


def test_a_manifest_that_is_no_file_is_not_read(tmp_path: Path) -> None:
    folder = regular(c.MANIFEST, b"")[0]
    folder.type, folder.size = b"5", 10  # A folder, with a size in its header.
    assert peek(write_archive(tmp_path / "x", [(folder, b"")])) is None


def test_listing_can_verify_each_backup_in_a_word_or_two(
    made: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = made.parent
    (folder / "acme-20201213T153000Z.horkos-backup.age").write_bytes(AGE)
    damaged = rebuilt(made, folder / "damaged.horkos-backup", change={c.LEDGER: b"x"})
    rows = list_backups([folder], keys_for=lambda path: None)
    assert {Path(str(row["path"])).name: row["verified"] for row in rows} == {
        made.name: "passed",
        damaged.name: "failed members",
        "acme-20201213T153000Z.horkos-backup.age": "needs its key",
    }
    monkeypatch.setenv("PATH", str(tmp_path / "no-tools"))  # age isn't installed.
    with_key = Keys(passphrase=SecretValue("unused"))
    assert check(folder / "acme-20201213T153000Z.horkos-backup.age", lambda _: with_key) == (
        "backup.age-missing"
    )
    assert not list((tmp_path / "tmp").iterdir())  # Each check's work folder is removed.
