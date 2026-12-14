"""The version check: load_config reads the version first, on the file as it is on disk, and
refuses one of another version with the fix. read_version reads it for horkos config migrate."""

from pathlib import Path

import pytest

from horkos.config import CURRENT_VERSION, ConfigLoadError, HorkosConfig, load_config, read_version
from tests.config.examples import minimal
from tests.config.loader.files import MINIMAL, problems, write

BODY = MINIMAL.removeprefix("version: 2\n")
"""The minimal file without its version line."""


def test_this_horkos_reads_version_2() -> None:
    assert CURRENT_VERSION == 2


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            BODY,
            "horkos.yaml:1:1: version: horkos.yaml has no version. "
            "Add version: 2 as the first line.",
        ),
        (
            "# Acme.\n" + BODY + "version: one\n",
            "horkos.yaml:13:10: version: version is one, but it must be a whole number. "
            "Write it as version: 2, on the first line.",
        ),
        (
            "version: '2'\n" + BODY,
            'horkos.yaml:1:10: version: version is "2", in quotes, but it must be a whole '
            "number. Write it as version: 2, on the first line.",
        ),
        (
            "version: 2.0\n" + BODY,
            "horkos.yaml:1:10: version: version is 2.0, but it must be a whole number. "
            "Write it as version: 2, on the first line.",
        ),
        (
            "version: true\n" + BODY,
            "horkos.yaml:1:10: version: version is true, but it must be a whole number. "
            "Write it as version: 2, on the first line.",
        ),
        (
            "version:\n" + BODY,
            "horkos.yaml:1:1: version: version is empty, but it must be a whole number. "
            "Write it as version: 2, on the first line.",
        ),
        (
            "version: [2]\n" + BODY,
            "horkos.yaml:1:10: version: version is a list, but it must be a whole number. "
            "Write it as version: 2, on the first line.",
        ),
        (
            "version: 0\n" + BODY,
            "horkos.yaml:1:10: version: version is 0, but versions start at 1. "
            "Write it as version: 2, on the first line.",
        ),
    ],
    ids=["missing", "a word", "in quotes", "with a point", "true", "empty", "a list", "zero"],
)
def test_a_missing_or_broken_version_is_one_problem_among_the_rest(
    tmp_path: Path, text: str, expected: str
) -> None:
    found = problems(tmp_path, text.replace("handle: dana", "handle: Dana"))
    # The handle is still checked, and version isn't reported twice.
    assert len(found) == 2
    assert expected in found
    assert any("operator.handle: Dana isn't a valid id." in each for each in found)


def test_an_older_version_stops_loading_with_the_fix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("horkos.config.migrations.version.CURRENT_VERSION", 3)
    # Nothing past the version is checked: the bad handle isn't reported.
    found = problems(tmp_path, ("version: 2\n" + BODY).replace("dana", "Dana"))
    assert found == [
        "horkos.yaml:1:10: version: horkos.yaml is version 2; this Horkos reads version 3. "
        "Run horkos config migrate to update it."
    ]


def test_a_newer_version_stops_loading_with_the_fix(tmp_path: Path) -> None:
    found = problems(tmp_path, BODY + "version: 7\nbad: key\n")
    assert found == [
        "horkos.yaml:12:10: version: horkos.yaml is version 7, from a newer Horkos. Update Horkos."
    ]


def test_no_file_is_migrated_in_memory_while_loading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("horkos.config.migrations.version.CURRENT_VERSION", 3)
    write(tmp_path, MINIMAL)
    with pytest.raises(ConfigLoadError) as caught:
        load_config(environ={}, cwd=tmp_path)
    [problem] = caught.value.problems
    assert problem.code == "version_older"


def test_the_model_takes_only_the_current_version() -> None:
    assert HorkosConfig.model_validate(minimal()).version == 2
    for value in (1, 3, 0, True, 2.0, "2"):
        with pytest.raises(ValueError, match="version"):
            HorkosConfig.model_validate(minimal() | {"version": value})


def test_read_version_reads_an_older_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("horkos.config.migrations.version.CURRENT_VERSION", 3)
    write(tmp_path, "version: 1\nanything: goes\n")
    found = read_version(environ={}, cwd=tmp_path)
    assert (found.file, str(found.shown_as), found.version, found.current) == (
        tmp_path / "horkos.yaml",
        "horkos.yaml",
        1,
        3,
    )


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("name: Acme\n", "version_missing"),
        ("version: x\n", "version_not_whole"),
        ("version: {a: 1}\n", "version_not_whole"),
        ("version: -1\n", "version_below_1"),
        ("version: 3\n", "version_newer"),
        ("version: [\n", "yaml_syntax"),
    ],
)
def test_read_version_refuses_what_migrate_cant_start_from(
    tmp_path: Path, text: str, code: str
) -> None:
    write(tmp_path, text)
    with pytest.raises(ConfigLoadError) as caught:
        read_version(environ={}, cwd=tmp_path)
    assert [problem.code for problem in caught.value.problems] == [code]
