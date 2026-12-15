"""The threads and messages sections: each field's values, each rule's exact message, the rule
across sections, and the environment."""

from pathlib import Path

import pytest

from horkos.config import HorkosConfig, MessagesSection, ThreadsSection
from tests.config.examples import errors, minimal
from tests.config.loader.files import MINIMAL, load, problems


def test_every_field_has_its_default() -> None:
    """An absent section gives main the title Main, 50 open threads, any tag, no reasons."""
    threads, messages = ThreadsSection(), MessagesSection()
    assert (threads.main_title, threads.title_max_chars, threads.id_max_chars) == ("Main", 80, 40)
    assert (threads.max_open, threads.tags, threads.max_tags) == (50, (), 8)
    assert (threads.reason_max_chars, threads.reason_required) == (500, ())
    assert (messages.id_prefix, messages.max_chars, messages.max_files) == ("M", 20_000, 10)


def test_a_main_title_that_cant_fit_names_both_keys() -> None:
    """A main title past the limit would be a title no thread may have."""
    assert errors(ThreadsSection, {"main_title": "The whole room", "title_max_chars": 10}) == [
        ("", "main_title has 14 characters, but title_max_chars is 10. Shorten main_title, or "
         "raise title_max_chars."),
    ]  # fmt: skip


def test_a_main_title_counts_its_whitespace_collapsed() -> None:
    """Spaces inside collapse as in every title, so a title that fits once collapsed loads."""
    assert ThreadsSection(main_title="Room   talk", title_max_chars=10).main_title == "Room   talk"


@pytest.mark.parametrize(("title", "point"), [("Main\x1b[2J", "U+001B"), ("Ma\u202ein", "U+202E")])
def test_a_control_character_in_the_main_title_is_refused(title: str, point: str) -> None:
    """main's title is shown in every room: an escape or a bidi override would hide in all."""
    assert errors(ThreadsSection, {"main_title": title}) == [
        ("", f"main_title holds {point}, a control character no thread title may hold. "
         "Remove it."),
    ]  # fmt: skip


@pytest.mark.parametrize("tag", ["Backend", "back end", "back--end", "-x", "x" * 25, "café"])
def test_a_tag_of_another_shape_is_refused(tag: str) -> None:
    """The vocabulary holds only tags a thread could carry."""
    assert errors(ThreadsSection, {"tags": [tag]}) == [
        ("tags.0", f"{tag} isn't a tag. Use lowercase letters and digits in words joined by "
         "single hyphens, 1 to 24 characters, such as backend or release-2."),
    ]  # fmt: skip


TWICE = [("tags", ["ops", "ops"]), ("reason_required", ["reopen", "reopen"])]


@pytest.mark.parametrize(("key", "values"), TWICE)
def test_lists_take_each_value_once(key: str, values: list[str]) -> None:
    """Listing a value twice is a typo, refused with the count."""
    assert errors(ThreadsSection, {key: values}) == [
        (key, f"{values[0]} is listed 2 times. List each one once."),
    ]


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("id_max_chars", 7, "Input should be greater than or equal to 8"),
        ("id_max_chars", 65, "Input should be less than or equal to 64"),
        ("max_open", 0, "Input should be greater than or equal to 1"),
        ("max_tags", 33, "Input should be less than or equal to 32"),
        ("max_tags", "8", "Input should be a valid integer"),
        ("title_max_chars", 201, "Input should be less than or equal to 200"),
        ("reason_max_chars", 19, "Input should be greater than or equal to 20"),
    ],
)
def test_numbers_are_strict_and_bounded(key: str, value: object, message: str) -> None:
    """A quoted number is an error, never a silent change of limit."""
    assert errors(ThreadsSection, {key: value}) == [(key, message)]


def test_reason_required_names_only_complete_and_reopen() -> None:
    """A rename or a retag never needs a reason, so neither can be listed."""
    assert ThreadsSection(reason_required=("complete", "reopen")).reason_required[1] == "reopen"
    assert errors(ThreadsSection, {"reason_required": ["rename"]})[0][0] == "reason_required.0"


@pytest.mark.parametrize("prefix", ["m", "1M", "MESSAGE", "M-"])
def test_a_message_prefix_of_another_shape_is_refused(prefix: str) -> None:
    assert errors(MessagesSection, {"id_prefix": prefix}) == [
        ("id_prefix", f"{prefix} isn't a message id prefix. Use 1 to 6 capital letters or "
         "digits, starting with a letter, such as M or MSG."),
    ]  # fmt: skip


@pytest.mark.parametrize(("value", "message"), [
    (99, "Input should be greater than or equal to 100"),
    (200_001, "Input should be less than or equal to 200000"),
    (True, "Input should be a valid integer"),
])  # fmt: skip
def test_message_length_is_strict_and_bounded(value: object, message: str) -> None:
    """The upper bound keeps a message's payload well under the ledger's 1 MiB."""
    assert errors(MessagesSection, {"max_chars": value}) == [("max_chars", message)]


@pytest.mark.parametrize(("value", "message"), [
    (51, "Input should be less than or equal to 50"),
    ("10", "Input should be a valid integer"),
])  # fmt: skip
def test_attachments_are_strict_and_bounded(value: object, message: str) -> None:
    """A message is read whole, so a page of them stays readable; 0 and 50 load."""
    assert errors(MessagesSection, {"max_files": value}) == [("max_files", message)]
    assert (MessagesSection(max_files=0).max_files, MessagesSection(max_files=50).max_files) == (
        0, 50)  # fmt: skip


def test_messages_cant_take_the_rooms_prefix() -> None:
    """R-3 must name one thing: a room or a message, never either."""
    data = minimal() | {"rooms": {"id_prefix": "ROOM"}, "messages": {"id_prefix": "ROOM"}}
    assert errors(HorkosConfig, data) == [
        ("", "messages.id_prefix and rooms.id_prefix are both ROOM, so ROOM-3 could name a room "
         "or a message. Give messages another prefix, such as M."),
    ]  # fmt: skip
    data["messages"] = {"id_prefix": "R"}
    assert HorkosConfig.model_validate(data).messages.id_prefix == "R"


def test_single_keys_can_be_set_from_the_environment(tmp_path: Path) -> None:
    """HORKOS_THREADS__MAX_OPEN and HORKOS_MESSAGES__MAX_CHARS change one run, as any key can."""
    environ = {"HORKOS_THREADS__MAX_OPEN": "5", "HORKOS_MESSAGES__MAX_CHARS": "500"}
    loaded = load(tmp_path, MINIMAL, environ=environ)
    assert (loaded.config.threads.max_open, loaded.config.messages.max_chars) == (5, 500)
    assert loaded.source_of("threads.max_open").kind == "environment"


def test_tags_cant_be_set_from_the_environment(tmp_path: Path) -> None:
    """A vocabulary is edited in horkos.yaml, never half-set from a variable."""
    found = problems(tmp_path, MINIMAL, environ={"HORKOS_THREADS__TAGS": "ops"})
    assert any("lists can't be set from the environment" in each for each in found)


def test_the_sections_read_from_yaml(tmp_path: Path) -> None:
    """Both sections, written in horkos.yaml, reach the config."""
    text = MINIMAL + "threads:\n  tags: [backend, release]\nmessages:\n  id_prefix: MSG\n"
    config = load(tmp_path, text).config
    assert (config.threads.tags, config.messages.id_prefix) == (("backend", "release"), "MSG")
