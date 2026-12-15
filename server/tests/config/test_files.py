"""The files section: its defaults, each rule's exact message, and the environment."""

from pathlib import Path

import pytest

from horkos.config import FilesSection, HorkosConfig
from tests.config.examples import errors, minimal
from tests.config.loader.files import MINIMAL, load


def test_every_field_has_its_default() -> None:
    """An absent section keeps files up to 25 MiB, of every kind, with names up to 120, 1 GiB a
    room, shown as F-1042."""
    files = HorkosConfig.model_validate(minimal()).files
    assert files == FilesSection()
    assert (files.max_bytes, files.kinds, files.name_max_chars) == (
        26_214_400, ("image", "pdf", "text"), 120)  # fmt: skip
    assert (files.room_quota_bytes, files.id_prefix) == (1_073_741_824, "F")


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("max_bytes", 1023, "Input should be greater than or equal to 1024"),
        ("max_bytes", 1_073_741_825, "Input should be less than or equal to 1073741824"),
        ("max_bytes", "1024", "Input should be a valid integer"),
        ("name_max_chars", 15, "Input should be greater than or equal to 16"),
        ("name_max_chars", 256, "Input should be less than or equal to 255"),
        ("kinds", [], "kinds is empty, so no file could be kept. List at least one of image, pdf "
         "and text."),
        ("kinds", ["pdf", "image", "pdf"], "kinds lists pdf 2 times. List each kind once."),
        ("room_quota_bytes", 1_048_575, "Input should be greater than or equal to 1048576"),
        ("room_quota_bytes", 1_099_511_627_777, "Input should be less than or equal to "
         "1099511627776"),
        ("id_prefix", "f", "f isn't a file id prefix. Use 1 to 6 capital letters or digits, "
         "starting with a letter, such as F or FILE."),
    ],
)  # fmt: skip
def test_each_rule_is_refused_with_its_message(key: str, value: object, message: str) -> None:
    """A quoted number, an empty list or a kind twice is an error, never a silent change."""
    assert errors(FilesSection, {key: value}) == [(key, message)]


def test_a_kind_horkos_cant_name_is_refused() -> None:
    """html isn't a kind: Horkos never keeps anything a browser would run."""
    assert errors(FilesSection, {"kinds": ["text", "html"]}) == [
        ("kinds.1", "Input should be 'image', 'pdf' or 'text'"),
    ]


def test_the_bounds_are_kept(tmp_path: Path) -> None:
    """1 KiB to 1 GiB and 16 to 255 characters load, from the environment too."""
    assert FilesSection(max_bytes=1024, name_max_chars=16, kinds=("text",)).kinds == ("text",)
    environ = {"HORKOS_FILES__MAX_BYTES": "1073741824", "HORKOS_FILES__NAME_MAX_CHARS": "255"}
    files = load(tmp_path, MINIMAL, environ=environ).config.files
    assert (files.max_bytes, files.name_max_chars) == (1_073_741_824, 255)


def test_a_quota_must_hold_the_largest_file() -> None:
    """quota-holds-a-file: a quota below max_bytes would refuse the largest file in every room."""
    data = {"max_bytes": 2_097_152, "room_quota_bytes": 1_048_576}
    assert errors(FilesSection, data) == [
        ("", "room_quota_bytes is 1048576, below max_bytes, 2097152, so a file of the largest "
         "size could never fit in a room. Make room_quota_bytes at least max_bytes, or lower "
         "max_bytes."),
    ]  # fmt: skip
    data["room_quota_bytes"] = 2_097_152
    assert FilesSection.model_validate(data).room_quota_bytes == 2_097_152


@pytest.mark.parametrize(("section", "prefix"), [("rooms", "R"), ("messages", "M")])
def test_a_file_prefix_names_one_thing(section: str, prefix: str) -> None:
    """file-prefix-unique: F-3 must name a file, never a room or a message."""
    data = minimal() | {"files": {"id_prefix": prefix}}
    assert errors(HorkosConfig, data) == [
        ("", f"files.id_prefix and {section}.id_prefix are both {prefix}, so {prefix}-3 could "
         "name a file or something else. Give files another prefix, such as F."),
    ]  # fmt: skip
