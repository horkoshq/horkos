"""config_guard.py and the loader: no secret in horkos.yaml, nor through an override.

Every token-shaped value is built at run time (tests.secrets.kit), so no file holds one."""

from pathlib import Path

import pytest
from ruamel.yaml import YAML

from horkos.config import ConfigLoadError
from horkos.secrets.config_guard import FIX, looks_like_token, scan, secret_key
from tests.config.loader.files import MINIMAL, load
from tests.config.schema.cases import CASES
from tests.secrets.kit import PREFIXES, assert_hidden, token

EXAMPLES = Path(__file__).resolve().parents[3] / "examples"


@pytest.mark.parametrize("kind", sorted(PREFIXES))
def test_every_documented_format_is_found(kind: str) -> None:
    value = token(kind)
    assert looks_like_token(value)
    assert looks_like_token(f"https://acme.example/hook?key={value}")
    assert looks_like_token(f"Bearer {value}")


@pytest.mark.parametrize(
    "text",
    [
        "sk-ant-",  # A prefix alone, as in docs.
        "github_pat_",
        "ghp_short",
        "xoxb-",
        "Acme Platform",
        "ghost_writer_of_the_platform_team",  # gh + o, then an underscore, inside a word.
        "the gho_ prefix marks an OAuth token",
        "roles/reviewer.md",
        "claude-sonnet-4-5",
        "~/code/acme",
        "box-xoxb-in-a-word",
        "a" * 200,
    ],
)
def test_ordinary_text_isnt_a_token(text: str) -> None:
    assert not looks_like_token(text)


@pytest.mark.parametrize(
    ("key", "flagged"),
    [
        ("token", True),
        ("api_token", True),
        ("api_key", True),
        ("API-Key", True),
        ("apikey", True),
        ("password", True),
        ("client_secret", True),
        ("key", False),  # server.tls.key holds a path.
        ("max_turns", False),
        ("name", False),
    ],
)
def test_secret_key_names(key: str, flagged: bool) -> None:
    assert secret_key(key) is flagged


def test_a_flagged_key_isnt_scanned_twice() -> None:
    found = scan({"engine": {"api_token": token("github-classic")}})
    assert [(each.path, each.on_key) for each in found] == [(("engine", "api_token"), True)]


def test_values_in_lists_are_scanned() -> None:
    found = scan({"agents": [{"id": "a"}, {"role": token("slack-bot")}]})
    assert [each.path for each in found] == [("agents", 1, "role")]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_no_false_positive_on_the_conformance_corpus(case: object) -> None:
    assert scan(case.data) == []  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "file", sorted(EXAMPLES.glob("*/horkos.yaml")), ids=lambda path: path.parent.name
)
def test_no_false_positive_on_the_examples(file: Path) -> None:
    data: dict[str, object] = YAML(typ="safe").load(file.read_text(encoding="utf-8"))  # pyright: ignore[reportUnknownMemberType]
    assert scan(data) == []


def test_a_token_in_the_file_is_a_problem_at_its_line(tmp_path: Path) -> None:
    value = token("github-fine-grained")
    with pytest.raises(ConfigLoadError) as caught:
        load(tmp_path, MINIMAL.replace("name: Acme", f"name: {value}"))
    [problem] = caught.value.problems
    assert problem.code == "secret_in_config"
    assert str(problem) == (
        "horkos.yaml:3:9: project.name: This looks like a secret. Secrets don't belong in "
        f"horkos.yaml. {FIX}"
    )
    assert_hidden(value, str(caught.value))


def test_a_secret_named_key_is_refused_and_validation_cant_echo_it(tmp_path: Path) -> None:
    value = token("anthropic")
    text = MINIMAL.replace("  name: Acme\n", f"  name: Acme\n  api_key: {value}\n")
    with pytest.raises(ConfigLoadError) as caught:
        load(tmp_path, text)
    [problem] = caught.value.problems  # Not also "extra key not allowed".
    assert str(problem).startswith("horkos.yaml:4:3: project.api_key: This key's name says")
    assert_hidden(value, str(caught.value))


def test_a_token_in_a_number_field_is_never_quoted_back(tmp_path: Path) -> None:
    value = token("slack-user")
    with pytest.raises(ConfigLoadError) as caught:
        load(tmp_path, MINIMAL + f"server:\n  port: {value}\n")
    assert [p.code for p in caught.value.problems] == ["secret_in_config"]
    assert_hidden(value, str(caught.value))


def test_a_token_from_an_override_is_placed_at_its_variable(tmp_path: Path) -> None:
    value = token("github-app", 520)
    with pytest.raises(ConfigLoadError) as caught:
        load(tmp_path, environ={"HORKOS_PROJECT__NAME": value})
    [problem] = caught.value.problems
    assert str(problem).startswith("HORKOS_PROJECT__NAME: project.name: This looks like a secret")
    assert_hidden(value, str(caught.value))


def test_a_secret_named_override_is_refused_without_its_value(tmp_path: Path) -> None:
    value = token("github-classic")
    with pytest.raises(ConfigLoadError) as caught:
        load(tmp_path, environ={"HORKOS_PROJECT__API_TOKEN": value})
    assert [p.code for p in caught.value.problems] == ["environment_unknown_key"]
    assert_hidden(value, str(caught.value))
