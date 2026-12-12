from pathlib import Path

import pytest

from horkos.config import KeyPath, Source
from horkos.config.loader.core_schema import Scalar
from horkos.config.loader.environment import Override
from horkos.config.loader.keys import config_keys
from horkos.config.loader.layers import layer
from tests.config.loader.files import SHOWN, read

FILE = """\
base: &base
  host: ::1
  port: 1
server: *base
agents:
  - id: lead
"""


def env(path: str, value: Scalar, variable: str) -> Override:
    return Override(KeyPath.parse(path), value, variable, None)


def test_the_environment_then_the_flags_go_over_the_file(tmp_path: Path) -> None:
    document = read(tmp_path, FILE)
    layered = layer(
        document,
        [
            env("server.port", 2, "HORKOS_SERVER__PORT"),
            env("project.name", "Acme", "HORKOS_PROJECT__NAME"),
        ],
        {"server.port": (3, "--port")},
        config_keys(),
    )
    assert layered.data["server"] == {"host": "::1", "port": 3}
    assert layered.data["project"] == {"name": "Acme"}
    assert layered.origins[KeyPath.parse("server.port")].key == Source.flag("--port")
    assert layered.origins[KeyPath.parse("server.host")].key == Source.file(SHOWN, 2, 3)
    assert layered.origins[KeyPath.parse("project")].key == Source.environment(
        "HORKOS_PROJECT__NAME"
    )


def test_layers_change_no_shared_value(tmp_path: Path) -> None:
    document = read(tmp_path, FILE)
    layer(document, [env("server.port", 2, "HORKOS_SERVER__PORT")], {}, config_keys())
    assert document.data["server"] == {"host": "::1", "port": 1}
    assert document.data["base"] == {"host": "::1", "port": 1}


def test_a_value_replaces_whatever_the_file_had_there(tmp_path: Path) -> None:
    document = read(tmp_path, "server: 8800\npaths:\n  checkout: {a: 1}\n")
    layered = layer(
        document,
        [
            env("server.port", 1, "HORKOS_SERVER__PORT"),
            env("paths.checkout", "x", "HORKOS_PATHS__CHECKOUT"),
        ],
        {},
        config_keys(),
    )
    assert layered.data["server"] == {"port": 1}
    assert layered.data["paths"] == {"checkout": "x"}
    assert KeyPath.parse("paths.checkout.a") not in layered.origins
    assert layered.origins[KeyPath.parse("server")].key == Source.environment("HORKOS_SERVER__PORT")


def test_a_flag_can_set_a_whole_list(tmp_path: Path) -> None:
    agents = [{"id": "a", "role": "roles/a.md"}]
    layered = layer(read(tmp_path, FILE), [], {"agents": (agents, "--agent")}, config_keys())
    assert layered.data["agents"] == agents
    for path in ("agents", "agents[0]", "agents[0].id", "agents[0].role"):
        assert layered.origins[KeyPath.parse(path)].key == Source.flag("--agent")
    assert KeyPath.parse("agents[0].name") not in layered.origins


@pytest.mark.parametrize(
    ("key", "error"),
    [
        ("server.prot", "--x sets 'server.prot', which isn't a key path in horkos.yaml"),
        ("Server.Port", "--x sets 'Server.Port', which isn't a key path in horkos.yaml"),
        ("server", "--x sets 'server': a flag sets one setting or a whole list"),
        ("agents[0].role", "--x sets 'agents[0].role': a flag sets one setting or a whole list"),
        ("version", "--x sets 'version', which only horkos.yaml itself can set"),
    ],
)
def test_a_flag_for_no_setting_is_a_programming_error(tmp_path: Path, key: str, error: str) -> None:
    with pytest.raises(ValueError, match=error.replace("[", r"\[").replace("]", r"\]")):
        layer(read(tmp_path, FILE), [], {key: (1, "--x")}, config_keys())
