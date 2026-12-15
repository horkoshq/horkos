"""The manifest: written as sorted JSON with a Z time, read back exactly, its digest line as
sha256sum writes it, and parse() refusing anything not exactly as written, a newer format apart."""

import hashlib
import json
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from horkos.backups.manifest import (
    FORMAT,
    FileEntry,
    HeldFiles,
    LedgerFacts,
    Manifest,
    ManifestError,
    ProjectFacts,
    digest_line,
)
from horkos.backups.manifest_read import parse

SHA = "ab" * 32
MADE = Manifest(
    FORMAT,
    "1.2.3",
    datetime(2026, 12, 13, 15, 30, tzinfo=UTC),
    ProjectFacts("acme-0a1b2c", "Acmé", "/home/dana/acme"),
    LedgerFacts(1, 5, 1, 5, 1_796_893_200_000_000),
    includes_config=True,
    includes_logs=False,
    files=(FileEntry("state/ledger.db", 4096, SHA), FileEntry("config/horkos.yaml", 30, "cd" * 32)),
    held_files=HeldFiles(12, 50_540_544, ("3f" * 32,), ()),
)


def document() -> dict[str, Any]:
    return json.loads(MADE.to_bytes())


def refused(data: dict[str, Any] | bytes) -> ManifestError:
    with pytest.raises(ManifestError) as caught:
        parse(data if isinstance(data, bytes) else json.dumps(data).encode())
    return caught.value


def test_the_manifest_is_written_as_sorted_utf8_json_with_a_z_time_and_one_newline() -> None:
    data = MADE.to_bytes()
    assert data.endswith(b"}\n")
    assert not data.endswith(b"\n\n")
    assert "Acmé".encode() in data  # Not escaped.
    found = json.loads(data)
    assert list(found) == sorted(found)
    assert found["created"] == "2026-12-13T15:30:00Z"
    assert found["files"][0] == {"path": "state/ledger.db", "size": 4096, "sha256": SHA}


def test_a_manifest_reads_back_exactly_as_it_was_written() -> None:
    """Format 2's held_files must come back whole: a restore and verify trust its hashes."""
    assert document()["held_files"] == {"count": 12, "bytes": 50_540_544, "missing": ["3f" * 32],
                                        "damaged": []}  # fmt: skip
    assert parse(MADE.to_bytes()) == MADE


def test_a_format_1_manifest_reads_as_made_before_backups_held_files() -> None:
    """Backups made before this Horkos must still verify and restore, holding no files."""
    old = {k: v for k, v in document().items() if k != "held_files"} | {"format": 1}
    found = parse(json.dumps(old).encode())
    assert found.format == 1
    assert found.held_files is None
    assert found.files == MADE.files


@given(
    st.integers(0, 2**40),
    st.one_of(st.none(), st.text(max_size=8)),
    st.one_of(st.none(), st.integers(0, 2**62)),
    st.datetimes(timezones=st.just(UTC)).map(lambda when: when.replace(microsecond=0)),
)
def test_any_manifest_reads_back_exactly(
    size: int, name: str | None, last_time: int | None, created: datetime
) -> None:
    made = Manifest(
        FORMAT, "9.9", created, ProjectFacts(None, name, None),
        LedgerFacts(1, size, 0, size, last_time), False, True, (FileEntry("logs/a", size, SHA),),
        HeldFiles(0, 0),
    )  # fmt: skip
    assert parse(made.to_bytes()) == made


def test_a_time_in_another_zone_is_read_as_utc() -> None:
    data = document() | {"created": "2026-12-13T16:30:00+01:00"}
    found = parse(json.dumps(data).encode()).created
    assert found == datetime(2026, 12, 13, 15, 30, tzinfo=UTC)
    assert found.tzinfo is UTC
    assert found.astimezone(timezone(timedelta(hours=1))).hour == 16


def test_entry_finds_a_file_by_its_path_or_none() -> None:
    assert MADE.entry("config/horkos.yaml") == FileEntry("config/horkos.yaml", 30, "cd" * 32)
    assert MADE.entry("logs/x") is None


def test_the_digest_line_is_what_sha256sum_writes() -> None:
    data = MADE.to_bytes()
    assert digest_line(data) == f"{hashlib.sha256(data).hexdigest()}  manifest.json\n".encode()
    assert len(digest_line(b"")) == 64 + len("  manifest.json\n")


def test_a_newer_format_is_told_apart_so_the_refusal_can_say_to_update() -> None:
    error = refused(document() | {"format": FORMAT + 1})
    assert error.newer
    assert FORMAT + 1 == 3
    assert str(error) == "it's format 3; this Horkos reads 1 to 2."


@pytest.mark.parametrize(
    ("data", "said"),
    [
        (b"\xff\xfe", "it isn't valid JSON"),
        (b"{", "it isn't valid JSON"),
        (b"[]", "the manifest isn't a JSON object."),
        (b"[" * 100_000 + b"]" * 100_000, "it isn't valid JSON"),
        (document() | {"format": 0}, "format 0 isn't a backup format."),
        (document() | {"format": True}, "format is missing or isn't a number, 0 or more."),
        (document() | {"format": "1"}, "format is missing or isn't a number, 0 or more."),
        ({k: v for k, v in document().items() if k != "format"}, "format is missing"),
        (document() | {"created": "2026-12-13T15:30:00"}, "its created time has no time zone."),
        (document() | {"created": "yesterday"}, "its created time isn't a time: Invalid isoformat"),
        (document() | {"project": list[str]()}, "project is missing or isn't an object."),
        (document() | {"ledger": None}, "ledger is missing or isn't an object."),
        (document() | {"files": dict[str, str]()}, "files is missing or isn't a list."),
        (document() | {"files": ["state/ledger.db"]}, "an entry of files isn't a JSON object."),
        (document() | {"horkos_version": 1}, "horkos_version is missing or isn't a string."),
        (document() | {"includes_logs": 0}, "includes_logs is missing or isn't true or false."),
        (document() | {"includes_config": None}, "includes_config is missing"),
        (
            document() | {"held_files": {"count": 1, "bytes": 1, "missing": ["F"], "damaged": []}},
            "held_files.missing holds something that isn't a SHA-256.",
        ),
    ],
)
def test_anything_not_exactly_as_written_is_refused(
    data: dict[str, Any] | bytes, said: str
) -> None:
    error = refused(data)
    assert str(error).startswith(said)
    assert not error.newer


@pytest.mark.parametrize(
    ("part", "key", "value", "said"),
    [
        ("ledger", "events", -1, "events is missing or isn't a number, 0 or more."),
        (
            "ledger",
            "schema_version",
            1.0,
            "schema_version is missing or isn't a number, 0 or more.",
        ),
        ("ledger", "last_seq", None, "last_seq is missing or isn't a number, 0 or more."),
        ("ledger", "first_seq", False, "first_seq is missing or isn't a number, 0 or more."),
        ("project", "name", 7, "name is missing or isn't a string."),
    ],
)
def test_a_wrong_type_or_a_value_out_of_range_is_refused(
    part: str, key: str, value: object, said: str
) -> None:
    data = document()
    data[part][key] = value
    assert str(refused(data)) == said


def test_a_value_that_may_be_unknown_is_null_but_never_left_out() -> None:
    data = document()
    data["project"] = dict[str, str | None](id=None, name=None, config_folder=None)
    data["ledger"]["last_time"] = None
    found = parse(json.dumps(data).encode())
    assert found.project == ProjectFacts(None, None, None)
    assert found.ledger.last_time is None
    del data["project"]["id"]
    assert str(refused(data)) == "id is missing or isn't a string."
    del data["ledger"]["last_time"]
    data["project"]["id"] = "acme-0a1b2c"
    assert str(refused(data)) == "last_time is missing or isn't a number, 0 or more."


@pytest.mark.parametrize("sha", ["AB" * 32, "ab" * 31, "zz" * 32, "ab" * 32 + "\n"])
def test_a_file_hash_that_isnt_64_lowercase_hex_digits_is_refused(sha: str) -> None:
    data = document()
    data["files"][1]["sha256"] = sha
    assert str(refused(data)) == "the SHA-256 of config/horkos.yaml isn't 64 lowercase hex digits."


@pytest.mark.parametrize(("key", "value"), [("path", None), ("size", -4), ("size", "4")])
def test_a_file_entry_with_a_wrong_field_is_refused(key: str, value: object) -> None:
    data = document()
    data["files"][0][key] = value
    assert str(refused(data)).startswith(f"{key} is missing")
