from pathlib import PurePath

import pytest

from horkos.config import KeyPath, Source


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        ("", ()),
        ("server", ("server",)),
        ("server.port", ("server", "port")),
        ("agents[1].role", ("agents", 1, "role")),
        ("agents[0]", ("agents", 0)),
        ("a[1][2].b_c", ("a", 1, 2, "b_c")),
        ("models.presets.careful-2.model", ("models", "presets", "careful-2", "model")),
    ],
)
def test_a_key_path_reads_and_writes_the_same_text(text: str, parts: tuple[str | int]) -> None:
    path = KeyPath.parse(text)
    assert path.parts == parts
    assert str(path) == text


@pytest.mark.parametrize("text", ["Server.port", "server..port", "agents[x]", "[1]", "a b", "."])
def test_a_key_path_refuses_other_text(text: str) -> None:
    with pytest.raises(ValueError, match=r"isn't a key path, such as server\.port or agents"):
        KeyPath.parse(text)


def test_a_key_that_isnt_a_plain_name_is_shown_in_brackets() -> None:
    assert str(KeyPath(("server", "my key"))) == 'server["my key"]'
    assert str(KeyPath(("a.b",))) == '["a.b"]'
    assert str(KeyPath(("Port-2",))) == "Port-2"


def test_a_key_path_steps_up_and_down() -> None:
    path = KeyPath.parse("agents[1]")
    assert path.child("role") == KeyPath.parse("agents[1].role")
    assert path.parent == KeyPath.parse("agents")
    assert KeyPath().parent == KeyPath()


def test_a_key_path_is_within_itself_and_its_parents() -> None:
    role = KeyPath.parse("agents[1].role")
    assert role.is_within(KeyPath.parse("agents[1]"))
    assert role.is_within(role)
    assert role.is_within(KeyPath())
    assert not role.is_within(KeyPath.parse("agents[0]"))
    assert not KeyPath.parse("agents").is_within(role)


def test_each_kind_of_source_reads_as_its_place() -> None:
    assert str(Source.default()) == "default"
    assert str(Source.file(PurePath("horkos.yaml"), 12, 9)) == "horkos.yaml:12:9"
    assert str(Source.environment("HORKOS_SERVER__PORT")) == "HORKOS_SERVER__PORT"
    assert str(Source.flag("--port")) == "--port"


def test_a_source_holds_only_what_its_kind_needs() -> None:
    assert Source.file(PurePath("horkos.yaml"), 3, 9) == Source(
        "file", path=PurePath("horkos.yaml"), line=3, column=9
    )
    assert Source.environment("HORKOS_SERVER__PORT") == Source(
        "environment", name="HORKOS_SERVER__PORT"
    )
    assert Source.flag("--port") == Source("flag", name="--port")
    assert Source.default() == Source("default")
