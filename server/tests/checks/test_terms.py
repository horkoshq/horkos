"""The private term list: its format, where it is found, and how entries match.

Every term here is invented. The tests never read a real list: the environment is cleared and
git's global config points at an empty file.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from horkos.checks.files import CheckError, ConfigError, UsageError
from horkos.checks.terms import (
    DEFAULT_CONFIG,
    TermsConfig,
    find_list,
    find_matches,
    load_config,
    load_list,
    mask,
    parse_list,
    redact,
)
from horkos.checks.terms_sources import (
    _parse_batch,  # pyright: ignore[reportPrivateUsage]
    _read_blobs,  # pyright: ignore[reportPrivateUsage]
)

LIST = b"# invented terms\n\nacme-internal\nre:\\bZZ-\\d+\\b\nwidget co.\npath/to thing\n"


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No real list reaches a test: not by the variable, nor by any git config."""
    monkeypatch.delenv("HORKOS_PRIVATE_TERMS", raising=False)
    empty = tmp_path / "gitconfig"
    empty.write_bytes(b"")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    # Path.home() reads USERPROFILE on Windows and HOME elsewhere.
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))


def spots(text: str, data: bytes = LIST) -> list[tuple[int, int, str]]:
    return [(m.line, m.column, m.masked) for m in find_matches(text, parse_list(data))]


# The list format.


def test_comments_and_blank_lines_are_skipped() -> None:
    terms = parse_list(LIST)
    assert [term.line for term in terms] == [3, 4, 5, 6]


def test_whitespace_around_an_entry_is_ignored() -> None:
    assert spots("an acme-internal note", b"   acme-internal  \r\n") == [(1, 4, "a****")]


def test_a_plain_entry_matches_ignoring_case() -> None:
    assert spots("ACME-Internal") == [(1, 1, "A****")]


@pytest.mark.parametrize(
    "text",
    [
        "acme-internal",
        "(acme-internal)",
        "x.acme-internal.y",
        "acme-internal-db",
        "'acme-internal'",
    ],
)
def test_a_plain_entry_matches_as_a_whole_word(text: str) -> None:
    assert len(spots(text)) == 1


@pytest.mark.parametrize("text", ["xacme-internal", "acme-internals", "acme-internal_db", "acme"])
def test_a_plain_entry_does_not_match_inside_a_word(text: str) -> None:
    assert spots(text) == []


def test_a_plain_entry_may_hold_spaces_dots_and_slashes() -> None:
    assert spots("by Widget Co. and path/to thing") == [(1, 4, "W****"), (1, 19, "p****")]
    # The dot is literal, not any character.
    assert spots("widget cox") == []


def test_a_regex_entry_matches_ignoring_case() -> None:
    assert spots("see zz-1042 and ZZ-7, not ZZ-x or AZZ-1") == [(1, 5, "z****"), (1, 17, "Z****")]


def test_lines_and_columns_count_from_one_across_lines() -> None:
    text = "first\r\nsecond acme-internal\nZZ-3"
    assert spots(text) == [(2, 8, "a****"), (3, 1, "Z****")]


def test_two_entries_at_one_place_are_one_match_credited_to_the_first() -> None:
    matches = find_matches("acme-internal", parse_list(b"re:acme\nacme-internal\n"))
    assert [(m.column, m.entry_line) for m in matches] == [(1, 1)]


def test_an_empty_match_is_not_a_match() -> None:
    assert spots("anything", b"re:q*\n") == []


def test_redact_masks_every_match_in_a_name() -> None:
    terms = parse_list(b"acme-internal\nre:acme\nre:\\bZZ-\\d+\\b\n")
    assert redact("docs/acme-internal/zz-4.md", terms) == "docs/a****/z****.md"
    assert redact("nothing", terms) == "nothing"


def test_mask_keeps_only_the_first_character() -> None:
    assert mask("acme-internal") == "a****"
    assert mask("Z") == "Z****"


def test_a_malformed_regex_names_its_line_but_not_the_entry() -> None:
    with pytest.raises(ConfigError) as caught:
        parse_list(b"# x\nacme-internal\nre:(secret-ish\n")
    message = str(caught.value)
    assert message.startswith("line 3 of the private term list is not a valid regular expression")
    assert "secret-ish" not in message
    assert "acme" not in message
    assert caught.value.exit_code == 3


@pytest.mark.parametrize(
    "entry",
    [rb"re:(?P<grp>x)(?P=hiddenname)", rb"re:\qhidden", rb"re:(?P<hidden-name>x)", rb"re:[hidden"],
)
def test_a_regex_error_never_quotes_any_part_of_the_entry(entry: bytes) -> None:
    with pytest.raises(ConfigError) as caught:
        parse_list(b"acme-internal\n" + entry + b"\n")
    message = str(caught.value)
    assert message.startswith("line 2 of the private term list is not a valid regular expression")
    assert "hidden" not in message
    assert "\\q" not in message


def test_an_empty_regex_is_a_config_error() -> None:
    with pytest.raises(ConfigError, match=r"line 2 .* empty regular expression"):
        parse_list(b"acme-internal\nre:\n")


@pytest.mark.parametrize("data", [b"", b"# only comments\n\n   \n"])
def test_an_empty_list_is_a_config_error(data: bytes) -> None:
    with pytest.raises(ConfigError, match="has no entries"):
        parse_list(data)


def test_a_line_that_is_not_utf8_is_a_config_error() -> None:
    with pytest.raises(ConfigError, match="line 2 of the private term list is not valid UTF-8"):
        parse_list(b"acme-internal\n\xff\xfe\n")


def test_load_list_reads_the_file(tmp_path: Path) -> None:
    path = tmp_path / "terms.txt"
    path.write_bytes(LIST)
    source = find_list(str(path), {}, DEFAULT_CONFIG, tmp_path)
    assert source is not None
    assert len(load_list(source, DEFAULT_CONFIG)) == 4


def test_a_missing_list_is_a_usage_error_that_hides_the_path(tmp_path: Path) -> None:
    path = tmp_path / "hidden-name" / "terms.txt"
    source = find_list(None, {"HORKOS_PRIVATE_TERMS": str(path)}, DEFAULT_CONFIG, tmp_path)
    assert source is not None
    with pytest.raises(UsageError) as caught:
        load_list(source, DEFAULT_CONFIG)
    assert "HORKOS_PRIVATE_TERMS environment variable" in str(caught.value)
    assert "hidden-name" not in str(caught.value) + caught.value.fix
    assert caught.value.exit_code == 2


# Where the list is found.


def test_no_setting_means_no_list(tmp_path: Path) -> None:
    assert find_list(None, {}, DEFAULT_CONFIG, tmp_path) is None
    assert find_list("", {"HORKOS_PRIVATE_TERMS": ""}, DEFAULT_CONFIG, tmp_path) is None


def test_the_option_wins_then_the_variable_then_git_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "gitconfig"
    config.write_text("[horkos]\n\tprivateTerms = ~/from-git.txt\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    environ = {"HORKOS_PRIVATE_TERMS": "~/from-env.txt"}

    chosen = find_list("~/from-option.txt", environ, DEFAULT_CONFIG, tmp_path)
    assert chosen is not None
    assert (chosen.path, chosen.setting) == (tmp_path / "from-option.txt", "--list")

    chosen = find_list(None, environ, DEFAULT_CONFIG, tmp_path)
    assert chosen is not None
    assert chosen.path == tmp_path / "from-env.txt"
    assert chosen.setting == "the HORKOS_PRIVATE_TERMS environment variable"

    chosen = find_list(None, {}, DEFAULT_CONFIG, tmp_path)
    assert chosen is not None
    # The same ~ rule as the option and the variable: see test_terms_home.py.
    assert chosen.path == tmp_path / "from-git.txt"
    assert chosen.setting == "git config horkos.privateTerms"


def test_the_names_come_from_the_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "gitconfig"
    config.write_text("[other]\n\tlist = /elsewhere.txt\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    custom = TermsConfig("OTHER_LIST", "other.list")
    chosen = find_list(None, {"HORKOS_PRIVATE_TERMS": "/x"}, custom, tmp_path)
    assert chosen is not None
    assert chosen.setting == "git config other.list"
    chosen = find_list(None, {"OTHER_LIST": "/y"}, custom, tmp_path)
    assert chosen is not None
    assert chosen.setting == "the OTHER_LIST environment variable"


def test_load_config_reads_terms_toml(tmp_path: Path) -> None:
    assert load_config(None) == DEFAULT_CONFIG
    assert load_config(tmp_path) == DEFAULT_CONFIG
    (tmp_path / ".horkos").mkdir()
    toml = tmp_path / ".horkos" / "terms.toml"
    toml.write_text('[list]\nenvironment-variable = "A_LIST"\ngit-config-key = "a.list"\n')
    assert load_config(tmp_path) == TermsConfig("A_LIST", "a.list")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("[list\n", "is not valid TOML"),
        ('[list]\nenvironment-variable = "A"\n', r"needs a \[list\] table"),
        ('list = "x"\n', r"needs a \[list\] table"),
        ('[list]\nenvironment-variable = ""\ngit-config-key = "a.b"\n', r"needs a \[list\] table"),
    ],
)
def test_a_malformed_terms_toml_is_a_config_error(tmp_path: Path, text: str, message: str) -> None:
    (tmp_path / ".horkos").mkdir()
    (tmp_path / ".horkos" / "terms.toml").write_text(text)
    with pytest.raises(ConfigError, match=message):
        load_config(tmp_path)


def test_the_repository_config_names_the_documented_settings() -> None:
    root = Path(__file__).resolve().parents[3]
    assert load_config(root) == TermsConfig("HORKOS_PRIVATE_TERMS", "horkos.privateTerms")


# Reading blobs in bulk.


def test_parse_batch_skips_missing_objects_and_non_blobs() -> None:
    stream = io.BytesIO(b"aaa missing\nbbb tree 3\nxyz\nccc blob 5\nhello\nddd blob 0\n\n")
    assert list(_parse_batch(stream)) == [("ccc", b"hello"), ("ddd", b"")]


def test_read_blobs_fails_when_git_does(tmp_path: Path) -> None:
    # Not a repository: git cat-file exits 128.
    with pytest.raises(CheckError, match="git cat-file --batch failed"):
        list(_read_blobs(tmp_path, ["0" * 40]))
