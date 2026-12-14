"""The conventions every config model follows, checked on every model HorkosConfig reaches.

A new section is held to them as soon as it's a field of HorkosConfig.
"""

import ast
import re
from pathlib import Path
from typing import Any, get_args

import pytest
from pydantic import BaseModel, Strict
from pydantic.fields import FieldInfo

import horkos.config
from horkos.config import ConfigModel, HorkosConfig
from tests.config.examples import minimal

SNAKE_CASE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
SECRET_WORDS = ("token", "key", "secret", "password", "credential")
IO_MODULES = {"os", "pathlib", "io", "socket", "subprocess", "time", "datetime", "shutil"}
SERVER = Path(__file__).resolve().parents[2]
PACKAGE = SERVER / "src" / "horkos" / "config"
LOADER = PACKAGE / "loader"
COMMANDS = "horkos.config.commands"


def models_in(annotation: Any) -> set[type[BaseModel]]:
    """Every model named in a field's type, including inside tuples, unions and Annotated."""
    found: set[type[BaseModel]] = set()
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        found.add(annotation)
    for argument in get_args(annotation):
        found |= models_in(argument)
    return found


def reachable_models() -> list[type[BaseModel]]:
    seen: list[type[BaseModel]] = []
    queue: list[type[BaseModel]] = [HorkosConfig]
    while queue:
        model = queue.pop()
        if model not in seen:
            seen.append(model)
            for field in model.model_fields.values():
                # Sorted, so every process, whatever its hash seed, collects the same tests.
                queue.extend(sorted(models_in(field.annotation), key=lambda model: model.__name__))
    return seen


MODELS = reachable_models()
FIELDS = [
    pytest.param(model, name, field, id=f"{model.__name__}.{name}")
    for model in MODELS
    for name, field in model.model_fields.items()
]


def test_the_walk_reaches_every_section() -> None:
    names = {model.__name__ for model in MODELS}
    assert {"HorkosConfig", "Agent", "RepoEntry", "FakeEngine", "ManagedAgentsEngine"} <= names
    assert len(MODELS) == 19


@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.__name__)
def test_every_model_is_a_strict_frozen_config_model(model: type[BaseModel]) -> None:
    assert issubclass(model, ConfigModel)
    assert model.model_config.get("extra") == "forbid"
    assert model.model_config.get("frozen") is True


@pytest.mark.parametrize("model", MODELS, ids=lambda model: model.__name__)
def test_every_model_has_its_own_docstring(model: type[BaseModel]) -> None:
    assert model.__doc__
    assert model.__doc__ != ConfigModel.__doc__


@pytest.mark.parametrize(("model", "name", "field"), FIELDS)
def test_every_field_is_described(model: type[BaseModel], name: str, field: FieldInfo) -> None:
    assert field.description, f"{model.__name__}.{name} has no docstring"


@pytest.mark.parametrize(("model", "name", "field"), FIELDS)
def test_every_key_is_snake_case_with_no_alias(
    model: type[BaseModel], name: str, field: FieldInfo
) -> None:
    # Single underscores only, so a key path maps to one environment variable name and back.
    assert SNAKE_CASE.fullmatch(name), f"{model.__name__}.{name} is not snake_case"
    assert field.alias is None
    assert field.validation_alias is None


# Fields named like a secret that hold the path to a file, never the secret itself, each with a
# field of the same model that holds a path too.
SECRET_FILE_PATHS = {("TlsFiles", "key"): "cert"}


@pytest.mark.parametrize(("model", "name", "field"), FIELDS)
def test_no_field_holds_a_secret(model: type[BaseModel], name: str, field: FieldInfo) -> None:
    if (model.__name__, name) in SECRET_FILE_PATHS:
        path_field = model.model_fields[SECRET_FILE_PATHS[model.__name__, name]]
        assert field.annotation == path_field.annotation, "it must hold a path, as its sibling"
        return
    assert not any(word in name for word in SECRET_WORDS), f"{model.__name__}.{name}"


@pytest.mark.parametrize(("model", "name", "field"), FIELDS)
def test_numbers_and_bools_are_strict(model: type[BaseModel], name: str, field: FieldInfo) -> None:
    # Lax mode would read true as 1 and "no" as False: the silent changes ADR-0003 rules out.
    if isinstance(field.annotation, type) and issubclass(field.annotation, int):  # bool too
        assert any(isinstance(item, Strict) for item in field.metadata), f"{model.__name__}.{name}"


def test_the_json_schema_builds() -> None:
    schema = HorkosConfig.model_json_schema()
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == set(HorkosConfig.model_fields)


def test_the_minimal_example_round_trips() -> None:
    config = HorkosConfig.model_validate(minimal())
    assert HorkosConfig.model_validate(config.model_dump()) == config
    again = HorkosConfig.model_validate(config.model_dump(mode="json"))
    assert again.model_dump() == config.model_dump()


def test_the_package_exports_exactly_its_api() -> None:
    # Sorted as ruff sorts it: constants, then classes, then functions, each alphabetically.
    names = horkos.config.__all__
    assert sorted(names, key=lambda n: (not n.isupper(), not n[:1].isupper(), n)) == names
    assert all(hasattr(horkos.config, name) for name in horkos.config.__all__)
    assert {model.__name__ for model in MODELS} <= set(horkos.config.__all__)


def imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


# The loader reads files, the schema package writes text, the commands print, the document layer
# and the config writer write horkos.yaml, and the migrations read its version: none are models.
NOT_MODELS = (
    LOADER,
    PACKAGE / "schema",
    PACKAGE / "commands",
    PACKAGE / "document",
    PACKAGE / "migrations",
    PACKAGE / "writer",
)
MODEL_FILES = sorted(
    path for path in PACKAGE.rglob("*.py") if not any(f in path.parents for f in NOT_MODELS)
)


@pytest.mark.parametrize("path", MODEL_FILES, ids=lambda path: path.name)
def test_the_models_do_no_io(path: Path) -> None:
    # The loader reads files and the environment; the models never do.
    used = {name.split(".")[0] for name in imports(path)}
    assert not used & IO_MODULES, f"{path.name} imports {used & IO_MODULES}"


def test_other_code_imports_only_from_horkos_config() -> None:
    outside = [
        path
        for folder in (SERVER / "src", SERVER / "tests")
        for path in folder.rglob("*.py")
        if PACKAGE not in path.parents
    ]
    offenders = {
        f"{path.relative_to(SERVER)}: {name}"
        for path in outside
        for name in imports(path)
        if name.startswith("horkos.config.")
        and not _tests_its_own_package(path, name)
        and name != COMMANDS  # The CLI adds the config commands to its root app.
    }
    assert not offenders


def _tests_its_own_package(path: Path, name: str) -> bool:
    """The loader's, the document layer's, the migrations', model_choice's and the writer's own
    tests test their modules one by one, so they import them."""
    return any(
        SERVER / "tests" / "config" / package in path.parents
        and name.startswith(f"horkos.config.{package}.")
        for package in ("loader", "document", "migrations", "model_choice", "writer")
    )
