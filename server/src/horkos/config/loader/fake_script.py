"""Reads the fake engine's script, when engine.script names one.

The script is checked as a role file is: it must be a file inside the folder that holds
horkos.yaml, even through a link. It's read by horkos.yaml's YAML rules, then parsed with
parse_script(), and each problem the parser finds by its key path is placed at that key's line
and column in the script, so a mistake reads `fake.yaml:14:9: rules[2].then[0]: ...`.
"""

from collections.abc import Collection, Mapping
from pathlib import Path, PurePath
from typing import cast

from horkos.config.loader.errors import ConfigLoadError, ConfigProblem
from horkos.config.loader.layers import Layered
from horkos.config.loader.read_yaml import read_yaml_value
from horkos.config.loader.resolve import resolve_relative_file
from horkos.config.loader.role_files import FileProblem, file_problem
from horkos.config.loader.sources import KeyPath, Origin, Source
from horkos.engines.fake import FakeScript, ScriptError, parse_script

SCRIPT_KEY = KeyPath(("engine", "script"))


def read_fake_script(file: Path, *, shown_as: PurePath) -> FakeScript:
    """The script in `file`, whose problems name it as `shown_as`. Raises ConfigLoadError with
    every problem, each at its place in the file."""
    value = read_yaml_value(file, shown_as=shown_as, subject=shown_as.name)
    try:
        return parse_script(value.root)
    except ScriptError as error:
        problems = [
            ConfigProblem(
                KeyPath(problem.path),
                _place(KeyPath(problem.path), value.origins, shown_as),
                problem.message,
                None,
                "fake_script_invalid",
            )
            for problem in error.problems
        ]
        raise ConfigLoadError(problems) from None


def _place(path: KeyPath, origins: Mapping[KeyPath, Origin], shown_as: PurePath) -> Source:
    """Where `path` is written, or the nearest key above it that is, such as the rule a missing
    then belongs in."""
    while path not in origins and path.parts:
        path = path.parent
    origin = origins.get(path)
    return origin.value if origin is not None else Source.file(shown_as, 1, 1)


def fake_script_problems(
    layered: Layered, folder: Path, invalid: Collection[KeyPath], cwd: Path
) -> tuple[list[ConfigProblem], FakeScript | None]:
    """The problems with the fake engine's script, and the script when it has none. Nothing to
    check, and no script, when the engine isn't fake, names no script, or already has a problem
    in `invalid`. `cwd` is the folder the script's path is shown from."""
    engine: object = layered.data.get("engine")
    data = cast(dict[str, object], engine) if isinstance(engine, dict) else {}
    script = data.get("script")
    engine_key = SCRIPT_KEY.parent
    if (
        data.get("kind") != "fake"
        or not isinstance(script, str)
        or any(engine_key.is_within(key) or key.is_within(engine_key) for key in invalid)
    ):
        return [], None
    name = script.strip()
    found = file_problem(name, folder)
    if found is not None:
        return [_config_problem(layered, name, found, folder)], None
    file = resolve_relative_file(name, folder=folder)
    shown = file.relative_to(cwd) if file.is_relative_to(cwd) else file
    try:
        return [], read_fake_script(file, shown_as=shown)
    except ConfigLoadError as error:
        return list(error.problems), None


def _config_problem(layered: Layered, name: str, found: FileProblem, folder: Path) -> ConfigProblem:
    """The problem `found` with the script file `name`, placed where engine.script is set."""
    source = layered.origins[SCRIPT_KEY].value
    if found == "missing":
        message = f"The fake engine script {name} doesn't exist. It's read from {folder}."
        code, fix = "fake_script_missing", "Create it, or correct the path."
    elif found == "outside":
        real = resolve_relative_file(name, folder=folder).resolve()
        message = f"{name} is a link to {real}, outside the folder that holds horkos.yaml."
        code, fix = "fake_script_outside", "Copy the file into that folder, or link inside it."
    else:
        message = (
            f"{name} is a folder, not a file." if found == "folder" else f"{name} isn't a file."
        )
        code, fix = "fake_script_not_file", "Point script at a YAML file."
    return ConfigProblem(SCRIPT_KEY, source, message, fix, code)
