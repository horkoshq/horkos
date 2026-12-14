"""The rooms section: each field's values, each rule's exact message, and the environment."""

from pathlib import Path

import pytest

from horkos.config import RoomsSection
from tests.config.examples import errors
from tests.config.loader.files import MINIMAL, load, problems

PLACEHOLDER = (
    "The default title holds {found}, which isn't a placeholder. Use {number} for the room's "
    "number and {date} for the day it opened, and no other braces."
)


def test_every_field_has_its_default() -> None:
    """An absent section opens R-1, titled Room 1, one active at once, a reason to end."""
    rooms = RoomsSection()
    assert (rooms.id_prefix, rooms.default_title) == ("R", "Room {number}")
    assert (rooms.title_max_chars, rooms.reason_max_chars, rooms.max_active) == (80, 500, 1)
    assert rooms.start_with_one is True
    assert rooms.reason_required == ("end",)


@pytest.mark.parametrize("prefix", ["R", "ROOM", "A1", "Z99999"])
def test_a_prefix_of_capitals_and_digits_is_taken(prefix: str) -> None:
    """Prefixes are the start of every id, so the plain shapes must load."""
    assert RoomsSection(id_prefix=prefix).id_prefix == prefix


@pytest.mark.parametrize("prefix", ["r", "2R", "R-", "ROOMS42", "É"])
def test_a_prefix_of_another_shape_is_refused(prefix: str) -> None:
    """A prefix that could make an id another kind of reference is refused, saying the rule."""
    assert errors(RoomsSection, {"id_prefix": prefix}) == [
        ("id_prefix", f"{prefix} isn't a room id prefix. Use 1 to 6 capital letters or digits, "
         "starting with a letter, such as R or ROOM."),
    ]  # fmt: skip


@pytest.mark.parametrize("title", ["Work", "Room {number}", "{date}: Room {number}"])
def test_a_default_title_with_known_placeholders_is_taken(title: str) -> None:
    """{number} and {date} are the two placeholders."""
    assert RoomsSection(default_title=title).default_title == title


@pytest.mark.parametrize(
    ("title", "found"),
    [
        ("Room {n}", "{n}"),
        ("Room {Number}", "{Number}"),
        ("Room }", "}"),
        ("Room {number", "{number"),
    ],
)
def test_any_other_brace_is_refused(title: str, found: str) -> None:
    """An unknown placeholder would land in every title as written: refused at load."""
    message = PLACEHOLDER.format(found=found, number="{number}", date="{date}")
    assert errors(RoomsSection, {"default_title": title}) == [("default_title", message)]


def test_a_default_title_that_cant_fit_names_both_keys() -> None:
    """A default title that a 19-digit room number pushes past the limit would make rooms
    refuse their own default title."""
    data = {"default_title": "Room {number} " + "x" * 50, "title_max_chars": 60}
    assert errors(RoomsSection, data) == [
        ("", "default_title makes a title of 75 characters for a room with a 19-digit number, "
         "but title_max_chars is 60. Shorten default_title, or raise title_max_chars to 75."),
    ]  # fmt: skip


def test_a_default_title_past_the_most_says_only_to_shorten_it() -> None:
    """Raising title_max_chars past 200 isn't possible, so the fix doesn't offer it."""
    data = {"default_title": "{number}" * 11, "title_max_chars": 200}
    assert errors(RoomsSection, data) == [
        ("", "default_title makes a title of 209 characters for a room with a 19-digit number, "
         "but title_max_chars is 200. Shorten default_title."),
    ]  # fmt: skip


def test_a_default_title_fits_with_the_date_counted() -> None:
    """{date} counts as its 10 characters: a default that fits exactly loads."""
    assert RoomsSection(default_title="{date}", title_max_chars=10).title_max_chars == 10


def test_a_control_character_in_the_default_title_is_refused() -> None:
    """A bidi override in the default would hide in every room it titles."""
    assert errors(RoomsSection, {"default_title": "Room \u202e{number}"}) == [
        ("", "default_title holds U+202E, a control character no room title may hold. "
         "Remove it."),
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("title_max_chars", 9, "Input should be greater than or equal to 10"),
        ("title_max_chars", 201, "Input should be less than or equal to 200"),
        ("title_max_chars", "80", "Input should be a valid integer"),
        ("reason_max_chars", 19, "Input should be greater than or equal to 20"),
        ("reason_max_chars", 2001, "Input should be less than or equal to 2000"),
        ("max_active", 0, "Input should be greater than or equal to 1"),
        ("max_active", True, "Input should be a valid integer"),
        ("start_with_one", "yes", "Input should be a valid boolean"),
    ],
)
def test_numbers_and_switches_are_strict_and_bounded(key: str, value: object, message: str) -> None:
    """A quoted number or a yes is an error, never a silent change of limit."""
    assert errors(RoomsSection, {key: value}) == [(key, message)]


def test_reason_required_takes_each_change_once() -> None:
    """Listing a change twice is a typo, refused with the count."""
    assert RoomsSection(reason_required=("pause", "resume", "end")).reason_required[1] == "resume"
    assert RoomsSection(reason_required=()).reason_required == ()
    assert errors(RoomsSection, {"reason_required": ["end", "pause", "end"]}) == [
        ("reason_required", "reason_required lists end 2 times. List each change once."),
    ]


def test_reason_required_names_only_changes_of_status() -> None:
    """A rename never needs a reason, so it can't be listed."""
    found = errors(RoomsSection, {"reason_required": ["rename"]})
    assert found[0][0] == "reason_required.0"


def test_max_active_can_be_set_from_the_environment(tmp_path: Path) -> None:
    """HORKOS_ROOMS__MAX_ACTIVE=2 raises the limit for one run, as any single key can."""
    loaded = load(tmp_path, MINIMAL, environ={"HORKOS_ROOMS__MAX_ACTIVE": "2"})
    assert loaded.config.rooms.max_active == 2
    assert loaded.source_of("rooms.max_active").kind == "environment"


def test_reason_required_cant_be_set_from_the_environment(tmp_path: Path) -> None:
    """A list is edited in horkos.yaml, never half-set from a variable."""
    found = problems(tmp_path, MINIMAL, environ={"HORKOS_ROOMS__REASON_REQUIRED": "pause"})
    assert any("lists can't be set from the environment" in each for each in found)


def test_the_section_reads_from_yaml(tmp_path: Path) -> None:
    """The whole section, written in horkos.yaml, reaches the config."""
    text = MINIMAL + "rooms:\n  id_prefix: ROOM\n  reason_required: [pause]\n"
    rooms = load(tmp_path, text).config.rooms
    assert (rooms.id_prefix, rooms.reason_required) == ("ROOM", ("pause",))
