"""`.horkos/commits.toml`: the real file, every way it can be malformed, and CONTRIBUTING.md."""

import re
from pathlib import Path

import pytest

from horkos.checks.commit_rules import COMMIT_RULES, load_rules, parse_rules
from horkos.checks.files import ConfigError
from horkos.output import ExitCode

REPO_ROOT = Path(__file__).resolve().parents[3]

VALID = """\
scopes = ["web", "server"]
require-scope = false
exempt-commit-patterns = ['^Merge ']

[types]
feat = "A new feature"
fix = "A bug fix"

[header]
max-length = 50

[description]
lowercase-start = true
no-trailing-period = false

[breaking]
allow-bang = true
"""


def replaced(old: str, new: str) -> str:
    assert old in VALID
    return VALID.replace(old, new)


def config_error(text: str) -> str:
    with pytest.raises(ConfigError) as caught:
        parse_rules(text)
    assert caught.value.exit_code is ExitCode.CONFIG
    assert caught.value.fix == f"correct {COMMIT_RULES.as_posix()}, then run the check again."
    return str(caught.value)


def test_parses_every_key() -> None:
    rules = parse_rules(VALID)
    assert dict(rules.types) == {"feat": "A new feature", "fix": "A bug fix"}
    assert rules.scopes == ("web", "server")
    assert rules.require_scope is False
    assert rules.max_length == 50
    assert rules.lowercase_start is True
    assert rules.no_trailing_period is False
    assert rules.allow_bang is True
    assert [pattern.pattern for pattern in rules.exempt_commit_patterns] == ["^Merge "]


def test_the_repository_file_has_the_rules_contributing_describes() -> None:
    rules = load_rules(REPO_ROOT)
    assert list(rules.types) == [
        *("feat", "fix", "docs", "refactor", "perf", "test", "build", "ci", "chore", "revert")
    ]
    assert rules.scopes == (
        *("server", "web", "desktop", "docs", "adr", "design", "cli", "ci", "deps", "release"),
    )
    assert rules.require_scope is False
    assert rules.max_length == 72
    assert rules.lowercase_start is True
    assert rules.no_trailing_period is True
    assert rules.allow_bang is True
    assert len(rules.exempt_commit_patterns) == 3


def _contributing_section() -> str:
    text = (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    return text.split("\n## Commits\n", 1)[1].split("\n## ", 1)[0]


def test_the_contributing_types_table_matches_the_file() -> None:
    section = _contributing_section()
    table = section.split("These are the types we use:", 1)[1].split("\n\n", 2)[1]
    rows = re.findall(r"^\| `([^`]+)` \| (.+?) \|$", table, re.MULTILINE)
    assert rows, "no types table under 'These are the types we use:'"
    assert rows == list(load_rules(REPO_ROOT).types.items())


def test_the_contributing_scope_list_matches_the_file() -> None:
    line = next(line for line in _contributing_section().splitlines() if "must be one of:" in line)
    listed = re.findall(r"`([^`]+)`", line.split("must be one of:", 1)[1])
    assert tuple(listed) == load_rules(REPO_ROOT).scopes


def test_invalid_toml_is_a_config_error() -> None:
    assert config_error("types = [").startswith(".horkos/commits.toml is not valid TOML: ")


@pytest.mark.parametrize(
    ("text", "key"),
    [
        (replaced("scopes = [", "nope = 1\nscopes = ["), "nope"),
        (replaced("max-length = 50", "max-length = 50\nmax-lenght = 1"), "header.max-lenght"),
        (replaced('scopes = ["web", "server"]\n', ""), "scopes"),
        (replaced("require-scope = false\n", ""), "require-scope"),
        (replaced("exempt-commit-patterns = ['^Merge ']\n", ""), "exempt-commit-patterns"),
        (replaced('[types]\nfeat = "A new feature"\nfix = "A bug fix"\n', ""), "types"),
        (replaced("[header]\nmax-length = 50\n", ""), "header"),
        (replaced("max-length = 50\n", ""), "header.max-length"),
        (replaced("lowercase-start = true\n", ""), "description.lowercase-start"),
        (replaced("no-trailing-period = false\n", ""), "description.no-trailing-period"),
        (replaced("allow-bang = true\n", ""), "breaking.allow-bang"),
    ],
)
def test_a_missing_or_unknown_key_is_named(text: str, key: str) -> None:
    message = config_error(text)
    assert message.startswith(f".horkos/commits.toml: {key} ")
    assert message.endswith(("is missing", "is not a known key"))


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("require-scope = false", 'require-scope = "no"', "require-scope must be true or false"),
        ("allow-bang = true", "allow-bang = 1", "breaking.allow-bang must be true or false"),
        ("max-length = 50", "max-length = 0", "header.max-length must be a whole number"),
        ("max-length = 50", "max-length = true", "header.max-length must be a whole number"),
        ("max-length = 50", "max-length = 7.5", "header.max-length must be a whole number"),
        ('scopes = ["web", "server"]', "scopes = []", "scopes must be a non-empty list"),
        ('scopes = ["web", "server"]', 'scopes = "web"', "scopes must be a non-empty list"),
        ('scopes = ["web", "server"]', 'scopes = ["web", "Web"]', "scopes[1] must be a lowercase"),
        ('scopes = ["web", "server"]', 'scopes = ["web", 1]', "scopes[1] must be a lowercase"),
        ('scopes = ["web", "server"]', 'scopes = ["a b"]', "scopes[0] must be a lowercase"),
        ('scopes = ["web", "server"]', 'scopes = ["web", "web"]', "scopes lists a name twice"),
        ('feat = "A new feature"', '"Feat" = "A new feature"', "types.Feat is not a lowercase"),
        ('feat = "A new feature"', 'feat = ""', "types.feat must be a one-line meaning"),
        ('feat = "A new feature"', "feat = 1", "types.feat must be a one-line meaning"),
        ('feat = "A new feature"', 'feat = "a\\nb"', "types.feat must be one line"),
        ("['^Merge ']", "'^Merge '", "exempt-commit-patterns must be a list"),
        ("['^Merge ']", "['']", "exempt-commit-patterns[0] must be a non-empty"),
        ("['^Merge ']", "['^Merge ', 2]", "exempt-commit-patterns[1] must be a non-empty"),
        ("['^Merge ']", "['(']", "exempt-commit-patterns[0] is not a valid regular expression"),
    ],
)
def test_a_wrong_value_names_its_key(old: str, new: str, message: str) -> None:
    assert config_error(replaced(old, new)).startswith(f".horkos/commits.toml: {message}")


def test_a_table_key_with_a_plain_value_is_refused() -> None:
    text = replaced("[header]\nmax-length = 50\n", "").replace(
        "scopes = [", "header = 1\nscopes = ["
    )
    assert config_error(text) == ".horkos/commits.toml: header must be a table"


def test_an_empty_types_table_is_refused() -> None:
    text = replaced('feat = "A new feature"\nfix = "A bug fix"\n', "")
    assert "types must be a table of at least one type" in config_error(text)


def test_a_missing_file_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as caught:
        load_rules(tmp_path)
    assert str(caught.value).startswith("can't read .horkos/commits.toml: ")
    assert caught.value.exit_code is ExitCode.CONFIG


def test_a_file_that_is_not_utf8_is_a_config_error(tmp_path: Path) -> None:
    (tmp_path / ".horkos").mkdir()
    (tmp_path / COMMIT_RULES).write_bytes(b"\xff\xfe")
    with pytest.raises(ConfigError, match="is not valid UTF-8"):
        load_rules(tmp_path)
