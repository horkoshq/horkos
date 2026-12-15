"""Pydantic's errors, worded for people and placed at the key or value at fault."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from horkos.config import HorkosConfig, KeyPath, Source
from horkos.config.loader.keys import config_keys
from horkos.config.loader.layers import Layered
from horkos.config.loader.sources import Origin
from horkos.config.loader.validation import validation_problems
from tests.config.loader.files import MINIMAL, SHOWN, problems

AGENTS = "agents:\n  - id: reviewer\n    role: roles/reviewer.md\n"


def config(**sections: str) -> str:
    """MINIMAL with each named section replaced, or added, as the YAML given."""
    parts = {
        "version": "version: 2\n",
        "project": "project:\n  name: Acme\n",
        "operator": "operator:\n  name: Dana Ortiz\n  handle: dana\n",
        "repos": "repos:\n  - id: acme\n    path: ~/code/acme\n",
        "agents": AGENTS,
    }
    return "".join((parts | sections).values())


def one(tmp_path: Path, text: str, **environ: str) -> str:
    [found] = problems(tmp_path, text, environ=environ)
    return found


def test_the_minimal_config_has_no_problems() -> None:
    assert config() == MINIMAL


def test_a_missing_section_points_at_line_1(tmp_path: Path) -> None:
    text = "# Acme\n\n" + config(operator="")
    assert one(tmp_path, text) == (
        "horkos.yaml:1:1: operator: This section is required, but it's missing. "
        "Add operator: at the top level."
    )


def test_a_bad_name_points_at_the_name(tmp_path: Path) -> None:
    text = MINIMAL + "models:\n  presets:\n    Careful: {model: opus, effort: high}\n"
    assert one(tmp_path, text) == (
        "horkos.yaml:15:5: models.presets.Careful: Careful isn't a valid id. Use lowercase "
        "letters, digits and single hyphens, starting with a letter, such as dana or reviewer-2."
    )


def test_an_unknown_key_in_a_named_section(tmp_path: Path) -> None:
    text = MINIMAL + "models:\n  presets:\n    careful: {model: opus, efort: high}\n"
    assert one(tmp_path, text) == (
        "horkos.yaml:15:28: models.presets.careful.efort: models.presets.careful has no key "
        "efort. Did you mean effort? Rename it, or remove it."
    )


def test_a_missing_key_points_at_its_parent(tmp_path: Path) -> None:
    assert one(tmp_path, config(operator="operator:\n  name: Dana\n")) == (
        "horkos.yaml:4:1: operator.handle: This key is required, but it's missing. "
        "Add handle: under operator."
    )


def test_a_missing_key_in_a_list_item_points_at_the_item(tmp_path: Path) -> None:
    # Pydantic also says the name couldn't default to the missing id; that adds nothing.
    assert one(tmp_path, config(agents="agents:\n  - role: roles/reviewer.md\n")) == (
        "horkos.yaml:11:5: agents[0].id: This key is required, but it's missing. "
        "Add id: under agents[0]."
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            config(server="server:\n  prot: 8800\n"),
            "horkos.yaml:14:3: server.prot: server has no key prot. "
            "Did you mean port? Rename it, or remove it.",
        ),
        (
            config(server="server:\n  colour: red\n"),
            "horkos.yaml:14:3: server.colour: server has no key colour. "
            "Remove it. Its keys are host, port, socket, tls, allowed_hosts, allowed_origins, "
            "trusted_proxies, trust_socket_proxy, max_request_bytes, shutdown_timeout and "
            "session_idle_hours.",
        ),
        (
            config(agnets="agnets: []\n"),
            "horkos.yaml:13:1: agnets: horkos.yaml has no section agnets. "
            "Did you mean agents? Rename it, or remove it.",
        ),
        (
            config(review="review: {}\n"),
            "horkos.yaml:13:1: review: horkos.yaml has no section review. Remove it. The sections "
            "are project, operator, repos, paths, server, logging, backups, rooms, threads, "
            "messages, files, agents, engine and models.",
        ),
        (
            config(agents=AGENTS + "    Role: x\n"),
            "horkos.yaml:13:5: agents[0].Role: agents[0] has no key Role. "
            "Did you mean role? Rename it, or remove it.",
        ),
    ],
)
def test_an_unknown_key_points_at_the_key(tmp_path: Path, text: str, expected: str) -> None:
    assert one(tmp_path, text) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("3.10", "Must be text, got the number 3.10. Put it in quotes: '3.10'."),
        ("0x1F", "Must be text, got the number 0x1F. Put it in quotes: '0x1F'."),
        ("true", "Must be text, got true. Put it in quotes: 'true'."),
        ("~", "Must be text, got no value. Put it in quotes: '~'."),
        ("", "Must be text, got no value. Give it a value."),
        ("[a]", "Must be text, got a list."),
        ("{a: 1}", "Must be text, got a mapping."),
        ("''", "Can't be empty. Give it a value."),
        ("x" * 65, "Must be at most 64 characters, but it has 65."),
    ],
)
def test_a_project_name_of_the_wrong_kind(tmp_path: Path, value: str, expected: str) -> None:
    found = one(tmp_path, config(project=f"project:\n  name: {value}\n"))
    assert found == f"horkos.yaml:3:{9 if value else 3}: project.name: {expected}"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ('"8800"', 'Must be a whole number, got the text "8800". Remove the quotes: 8800.'),
        ("'true'", 'Must be a whole number, got the text "true".'),
        ("eighty", 'Must be a whole number, got the text "eighty".'),
        ("80.5", "Must be a whole number, got the number 80.5."),
        ("true", "Must be a whole number, got true."),
        ("-1", "Must be at least 0, got -1."),
        ("70000", "Must be at most 65535, got 70000."),
    ],
)
def test_a_port_of_the_wrong_kind_or_out_of_range(
    tmp_path: Path, value: str, expected: str
) -> None:
    found = one(tmp_path, config(server=f"server:\n  port: {value}\n"))
    assert found == f"horkos.yaml:14:9: server.port: {expected}"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("yes", 'Must be true or false, got the text "yes". YAML 1.2 reads yes as text. Write '
         "true or false."),
        ("Off", 'Must be true or false, got the text "Off". YAML 1.2 reads Off as text. Write '
         "true or false."),
        ("'true'", 'Must be true or false, got the text "true". Remove the quotes: true.'),
        ("1", "Must be true or false, got the number 1."),
        ("maybe", 'Must be true or false, got the text "maybe".'),
    ],
)  # fmt: skip
def test_a_bool_of_the_wrong_kind(tmp_path: Path, value: str, expected: str) -> None:
    found = one(tmp_path, config(agents=AGENTS + f"    coordinator: {value}\n"))
    assert found == f"horkos.yaml:13:18: agents[0].coordinator: {expected}"


@pytest.mark.parametrize(
    ("section", "expected"),
    [
        ("repos: ~/code\n", 'horkos.yaml:7:8: repos: Must be a list, got the text "~/code".'),
        (
            "agents: reviewer\n",
            'horkos.yaml:10:9: agents: Must be a list, got the text "reviewer".',
        ),
        ("engine: 5\n", "horkos.yaml:13:9: engine: Must be a mapping, got the number 5."),
    ],
)
def test_a_section_of_the_wrong_kind(tmp_path: Path, section: str, expected: str) -> None:
    name = section.split(":")[0]
    assert one(tmp_path, config(**{name: section})) == expected


def test_a_choice_names_the_choices(tmp_path: Path) -> None:
    text = config(engine="engine:\n  auth: oauth\n")
    assert one(tmp_path, text) == (
        'horkos.yaml:14:9: engine.auth: Must be subscription or api-key, got the text "oauth".'
    )


def test_an_unknown_engine_kind_names_the_kinds(tmp_path: Path) -> None:
    assert one(tmp_path, config(engine="engine:\n  kind: bogus\n")) == (
        "horkos.yaml:14:9: engine.kind: Must be fake, claude-code or managed-agents, "
        'got the text "bogus".'
    )


def test_a_setting_of_another_engine_points_at_its_key(tmp_path: Path) -> None:
    assert one(tmp_path, config(engine="engine:\n  kind: fake\n  runtime: docker\n")) == (
        "horkos.yaml:15:3: engine.runtime: runtime is a setting of the claude-code engine, "
        "not fake. Set kind: claude-code, or remove runtime."
    )


def test_a_models_own_message_is_kept(tmp_path: Path) -> None:
    assert one(tmp_path, config(operator="operator:\n  name: Dana\n  handle: Dana O\n")) == (
        "horkos.yaml:6:11: operator.handle: Dana O isn't a valid id. Use lowercase letters, "
        "digits and single hyphens, starting with a letter, such as dana or reviewer-2."
    )


def agents(*rows: str) -> str:
    return "agents:\n" + "".join(f"  - {{{row}}}\n" for row in rows)


@pytest.mark.parametrize(
    ("section", "expected"),
    [
        (
            agents("id: lead, role: roles/reviewer.md", "id: room, role: roles/reviewer.md"),
            "horkos.yaml:12:10: agents[1].id: Agent id room is reserved: it means the room "
            "itself. Choose another id.",
        ),
        (
            agents(*["id: lead, role: roles/reviewer.md"] * 3),
            "horkos.yaml:12:10: agents[1].id: Agent id lead is used by 3 agents. "
            "Give each agent its own id.",
        ),
        (
            agents(
                "id: a, role: roles/reviewer.md, coordinator: true",
                "id: b, role: roles/reviewer.md",
                "id: c, role: roles/reviewer.md, coordinator: true",
            ),
            "horkos.yaml:13:51: agents[2].coordinator: Only one agent can be the coordinator, but "
            "coordinator is true for a, c. Keep it on one agent.",
        ),
        (
            agents("id: dana, role: roles/reviewer.md"),
            "horkos.yaml:6:11: operator.handle: The operator's handle dana is also an agent id. "
            "Give the operator or the agent another one.",
        ),
    ],
)
def test_a_rule_across_sections_points_at_the_key_at_fault(
    tmp_path: Path, section: str, expected: str
) -> None:
    assert one(tmp_path, config(agents=section)) == expected


def test_every_problem_is_reported_at_once(tmp_path: Path) -> None:
    text = config(project="project:\n  name: 3.10\n", server="server:\n  port: -1\n  hst: x\n")
    assert problems(tmp_path, text, environ={"HORKOS_ENGINE__AUTH": "oauth"}) == [
        "horkos.yaml:3:9: project.name: Must be text, got the number 3.10. "
        "Put it in quotes: '3.10'.",
        "horkos.yaml:14:9: server.port: Must be at least 0, got -1.",
        "horkos.yaml:15:3: server.hst: server has no key hst. "
        "Did you mean host? Rename it, or remove it.",
        'HORKOS_ENGINE__AUTH: engine.auth: Must be subscription or api-key, got the text "oauth".',
    ]


@pytest.mark.parametrize(
    ("variable", "value", "expected"),
    [
        ("HORKOS_SERVER__PORT", "eighty", 'Must be a whole number, got the text "eighty".'),
        ("HORKOS_SERVER__PORT", "'8800'", 'Must be a whole number, got the text "8800". '
         "Remove the quotes: 8800."),
        ("HORKOS_PROJECT__NAME", "3.10", "Must be text, got the number 3.10. "
         "Put it in quotes: '3.10'."),
    ],
)  # fmt: skip
def test_a_bad_environment_value_names_its_variable(
    tmp_path: Path, variable: str, value: str, expected: str
) -> None:
    path = variable.removeprefix("HORKOS_").replace("__", ".").lower()
    assert one(tmp_path, MINIMAL, **{variable: value}) == f"{variable}: {path}: {expected}"


def test_a_bad_flag_value_names_its_flag(tmp_path: Path) -> None:
    assert problems(tmp_path, flags={"server.port": ("8800", "--port")}) == [
        '--port: server.port: Must be a whole number, got the text "8800".'
    ]


def test_long_text_is_shortened(tmp_path: Path) -> None:
    text = config(engine=f"engine:\n  auth: {'x' * 50}\n")
    shortened = "x" * 37 + "..."
    assert one(tmp_path, text) == (
        "horkos.yaml:14:9: engine.auth: Must be subscription or api-key, "
        f'got the text "{shortened}".'
    )


def test_a_value_from_a_secret_looking_variable_is_never_shown() -> None:
    root = Source.file(SHOWN, 1, 1)
    secret = Source.environment("HORKOS_SERVER__TOKEN")
    data = {"server": {"port": "sk-secret"}}
    origins = {KeyPath(): Origin(root, root), KeyPath.parse("server.port"): Origin(secret, secret)}
    with pytest.raises(ValidationError) as caught:
        HorkosConfig.model_validate(data)
    found = validation_problems(caught.value, Layered(data, origins), config_keys())
    [port] = [problem for problem in found if problem.key == KeyPath.parse("server.port")]
    assert str(port) == (
        "HORKOS_SERVER__TOKEN: server.port: This value isn't valid here. "
        "It isn't shown: the variable's name suggests a secret."
    )
    assert port.code == "int_type"


def test_a_value_with_no_origin_of_its_own_is_placed_at_its_nearest_parent() -> None:
    root = Source.file(SHOWN, 1, 1)
    server = Source.file(SHOWN, 4, 1)
    data = {"server": {"port": "x"}}
    origins = {KeyPath(): Origin(root, root), KeyPath.parse("server"): Origin(server, server)}
    with pytest.raises(ValidationError) as caught:
        HorkosConfig.model_validate(data)
    found = validation_problems(caught.value, Layered(data, origins), config_keys())
    [port] = [problem for problem in found if problem.key == KeyPath.parse("server.port")]
    assert port.source == server
