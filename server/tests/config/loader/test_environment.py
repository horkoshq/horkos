import re
from pathlib import Path

import pytest

from horkos.config import KeyPath, Source, find_facts
from horkos.config.loader.environment import (
    Override,
    is_override,
    looks_secret,
    read_environment,
    variable_for,
)
from horkos.config.loader.keys import Keys, ListOf, config_keys

SERVER = Path(__file__).resolve().parents[3]

TOOL_SETTINGS = {
    "HORKOS_CONFIG": "names the config file",
    "HORKOS_NO_BANNER": "drops the art from the home screen",
    "HORKOS_PRIVATE_TERMS": "names the private term list",
    "HORKOS_UPDATE_SNAPSHOTS": "rewrites the home screen snapshots in the tests",
    "HORKOS_BENCHMARK": "runs the ledger benchmark in the tests",
    "HORKOS_STATE_HOME": "moves the root of the standard state folders",
    "HORKOS_KEYCHAIN_TESTS": "set to require, makes the real keychain tests fail, not skip",
    "HORKOS_AGE_TESTS": "set to require, makes the age encryption tests fail, not skip",
    "HORKOS_LOG_LEVEL": "sets the files' and the console's log level for one run",
    "HORKOS_LOG_STRICT": "set to 1 by the tests, makes a logging mistake raise",
    "HORKOS_TEST_AUTO_BACKUP_DELAY": "shortens the scheduler's first wait, for tests and trials",
}
"""Every HORKOS_ variable that is one of the tool's settings, not a key of horkos.yaml."""

LEFT_ALONE = {
    "HORKOS_VERSION": "has single underscores, so it's a tool setting by its name, and no "
    "variable can set version",
}
"""HORKOS_ names the tests use to prove the loader leaves them alone. The tool reads none."""

SECRET_FAMILY = "HORKOS_SECRET_"  # noqa: S105 - a name prefix, no secret
"""HORKOS_SECRET_<NAME> and HORKOS_SECRET_<NAME>_FILE hold secrets (horkos.secrets), one pair
per secret name, so they're a family rather than a list."""


def overrides(**environ: str) -> list[tuple[str, object, str | None]]:
    found, problems = read_environment(environ, config_keys())
    assert not problems, problems
    return [(str(each.path), each.value, each.plain) for each in found]


def problems(**environ: str) -> list[str]:
    return [str(problem) for problem in read_environment(environ, config_keys())[1]]


def test_a_double_underscore_names_a_section_and_a_key() -> None:
    assert overrides(HORKOS_SERVER__PORT="8800", HORKOS_PROJECT__NAME="Acme") == [
        ("project.name", "Acme", "Acme"),
        ("server.port", 8800, "8800"),
    ]


@pytest.mark.parametrize(
    "name", ["horkos_server__port", "Horkos_Server__Port", "HORKOS_server__PORT"]
)
def test_names_match_in_any_case(name: str) -> None:
    found, _ = read_environment({name: "1"}, config_keys())
    assert found == [Override(KeyPath(("server", "port")), 1, name, "1")]


@pytest.mark.parametrize(
    ("text", "value", "plain"),
    [
        ("8800", 8800, "8800"),
        ("true", True, "true"),
        ("yes", "yes", "yes"),
        ("010", 10, "010"),
        ("3.10", 3.1, "3.10"),
        ("~", None, "~"),
        ("", None, ""),
        ("  Acme  ", "Acme", "Acme"),
        ("Acme: west # 1", "Acme: west # 1", "Acme: west # 1"),
        ("'3.10'", "3.10", None),
        ('"8800"', "8800", None),
        ("'it''s'", "it's", None),
        ('"tab\\there"', "tab\there", None),
    ],
)
def test_a_value_reads_like_one_yaml_1_2_value(text: str, value: object, plain: str | None) -> None:
    assert overrides(HORKOS_PROJECT__NAME=text) == [("project.name", value, plain)]


@pytest.mark.parametrize("text", ["'open", "'a' 'b'", '"a" x', "'a\nb", '"\\q"', "'a': 1"])
def test_a_broken_quoted_value_is_a_problem(text: str) -> None:
    assert problems(HORKOS_PROJECT__NAME=text) == [
        "HORKOS_PROJECT__NAME: project.name: The value starts with a quote, but isn't one "
        "quoted value. Close the quote, or remove it to read the value as written."
    ]


def test_tool_settings_are_left_alone() -> None:
    environ = dict.fromkeys(TOOL_SETTINGS, "x") | {"HORKOS_": "x", "PATH": "x", "MY__VAR": "x"}
    assert read_environment(environ, config_keys()) == ([], [])
    assert not any(is_override(name) for name in TOOL_SETTINGS)


def test_no_variable_sets_the_version() -> None:
    # HORKOS_VERSION has single underscores, so it's a tool setting and never an override.
    assert not is_override("HORKOS_VERSION")
    assert read_environment({"HORKOS_VERSION": "2"}, config_keys()) == ([], [])
    unknown = "This variable names no setting in horkos.yaml."
    [problem] = read_environment({"HORKOS_VERSION__X": "2"}, config_keys())[1]
    assert problem.message == unknown
    assert "version" not in (problem.fix or "")
    facts = find_facts("version")
    assert facts is not None
    assert facts.environment is None


def test_every_horkos_variable_in_the_code_is_a_known_tool_setting() -> None:
    names: set[str] = set()
    for folder in (SERVER / "src", SERVER / "tests", SERVER.parent / "scripts"):
        for path in folder.rglob("*.py"):
            names |= set(re.findall(r"\bHORKOS_[A-Z0-9_]*[A-Z0-9]\b", path.read_text("utf-8")))
    secrets = {name for name in names if name.startswith(SECRET_FAMILY) and not is_override(name)}
    assert secrets, "the secrets store's variables are in the code"
    settings = {name for name in names - secrets if not is_override(name)}
    assert settings <= set(TOOL_SETTINGS) | set(LEFT_ALONE)


def test_an_unknown_key_suggests_the_closest_variable() -> None:
    assert problems(HORKOS_SERVER__PROT="1", HORKOS_PROJECT__NAEM="x") == [
        "HORKOS_PROJECT__NAEM: This variable names no setting in horkos.yaml. "
        "Did you mean HORKOS_PROJECT__NAME, which sets project.name?",
        "HORKOS_SERVER__PROT: This variable names no setting in horkos.yaml. "
        "Did you mean HORKOS_SERVER__PORT, which sets server.port?",
    ]


@pytest.mark.parametrize(
    ("name", "closest"),
    [
        ("HORKOS_SERVER__PORT__X", "HORKOS_SERVER__PORT, which sets server.port"),
        ("HORKOS_SERVER____PORT", "HORKOS_SERVER__PORT, which sets server.port"),
        ("HORKOS_PATH__CHECKOUT", "HORKOS_PATHS__CHECKOUT, which sets paths.checkout"),
    ],
)
def test_an_unknown_key_suggests_a_close_one(name: str, closest: str) -> None:
    assert problems(**{name: "1"}) == [
        f"{name}: This variable names no setting in horkos.yaml. Did you mean {closest}?"
    ]


@pytest.mark.parametrize("name", ["HORKOS_REVIEW__RULES", "HORKOS_X__Y"])
def test_an_unknown_key_with_nothing_close_shows_the_pattern(name: str) -> None:
    assert problems(**{name: "1"}) == [
        f"{name}: This variable names no setting in horkos.yaml. Name a setting as "
        "HORKOS_<SECTION>__<KEY>, such as HORKOS_SERVER__PORT for server.port."
    ]


@pytest.mark.parametrize("name", ["HORKOS_AGENTS__0__ROLE", "HORKOS_AGENTS__ROLE"])
def test_a_list_cant_be_set(name: str) -> None:
    assert problems(**{name: "roles/a.md"}) == [
        f"{name}: agents: This is a list, and lists can't be set from the environment. "
        "Edit agents in horkos.yaml instead."
    ]


@pytest.mark.parametrize(
    ("name", "path"),
    [
        ("HORKOS_MODELS__PRESETS", "models.presets"),
        ("HORKOS_MODELS__PRESETS__CAREFUL__MODEL", "models.presets"),
        ("HORKOS_MODELS__ROLES__REVIEWER__EFFORT", "models.roles"),
    ],
)
def test_settings_by_name_cant_be_set(name: str, path: str) -> None:
    assert problems(**{name: "opus"}) == [
        f"{name}: {path}: This holds settings by names you chose, which can't be set from the "
        f"environment. Edit {path} in horkos.yaml instead."
    ]


def test_the_default_choice_can_be_set() -> None:
    overrides, found = read_environment({"HORKOS_MODELS__DEFAULT__EFFORT": "high"}, config_keys())
    assert not found
    assert [str(each.path) for each in overrides] == ["models.default.effort"]


def test_a_group_of_settings_or_a_nested_list_cant_be_set() -> None:
    keys: Keys = {"review": {"limits": {"max_units": None}, "rules": ListOf(None)}}
    environ = {"HORKOS_REVIEW__LIMITS": "3", "HORKOS_REVIEW__RULES": "x"}
    _, found = read_environment(environ, keys)
    assert [str(problem) for problem in found] == [
        "HORKOS_REVIEW__LIMITS: review.limits: This is a group of settings, not one setting. "
        "Set one of them, such as HORKOS_REVIEW__LIMITS__MAX_UNITS.",
        "HORKOS_REVIEW__RULES: review.rules: This is a list, and lists can't be set from the "
        "environment. Edit review.rules in horkos.yaml instead.",
    ]


def test_two_variables_for_one_key_is_a_problem() -> None:
    assert problems(HORKOS_SERVER__PORT="1", horkos_server__port="2") == [
        "horkos_server__port: server.port: HORKOS_SERVER__PORT sets it too. Unset one of them."
    ]


def test_problems_name_the_variable_not_its_value() -> None:
    _, found = read_environment({"HORKOS_ENGINE__API_TOKEN": "sk-secret"}, config_keys())
    assert [problem.source for problem in found] == [Source.environment("HORKOS_ENGINE__API_TOKEN")]
    assert "sk-secret" not in str(found[0])


@pytest.mark.parametrize(
    ("name", "secret"),
    [
        ("HORKOS_ENGINE__API_KEY", True),
        ("HORKOS_X__TOKEN", True),
        ("horkos_x__password", True),
        ("HORKOS_X__CLIENT_SECRET", True),
        ("HORKOS_SERVER__PORT", False),
    ],
)
def test_a_secret_looking_name_is_spotted(name: str, secret: bool) -> None:
    assert looks_secret(name) is secret


def test_each_key_path_has_one_variable() -> None:
    assert variable_for(KeyPath.parse("server.port")) == "HORKOS_SERVER__PORT"
    assert variable_for(KeyPath.parse("paths.checkout")) == "HORKOS_PATHS__CHECKOUT"
