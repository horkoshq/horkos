"""Finds horkos.yaml: the path given, then HORKOS_CONFIG, then the current folder and up."""

import os
from collections.abc import Mapping
from pathlib import Path

from horkos.config.loader.errors import ConfigLoadError, ConfigProblem

CONFIG_NAME = "horkos.yaml"
CONFIG_VARIABLE = "HORKOS_CONFIG"
"""The environment variable that names the config file. It's a tool setting, not an override."""


def find_config(
    given: str | os.PathLike[str] | None, *, environ: Mapping[str, str], cwd: Path
) -> Path:
    """The absolute path of the config file. The first of these wins:

    1. `given`, such as the path passed with --config;
    2. the path in HORKOS_CONFIG, when it's set and not empty;
    3. horkos.yaml in `cwd`, then in each folder above it, up to the top of the file system.

    A relative path is read from `cwd`. Raises ConfigLoadError when the file named isn't there,
    or when no folder holds horkos.yaml, naming every folder it looked in.
    """
    if given is not None:
        return _named(Path(given), cwd, None)
    if environ.get(CONFIG_VARIABLE):
        return _named(Path(environ[CONFIG_VARIABLE]), cwd, CONFIG_VARIABLE)
    looked: list[str] = []
    for folder in (cwd, *cwd.parents):
        if (folder / CONFIG_NAME).is_file():
            return folder / CONFIG_NAME
        looked.append(str(folder))
    message = f"No {CONFIG_NAME} found. Looked in {', '.join(looked)}."
    fix = (
        f"Pass its path with --config, set {CONFIG_VARIABLE} to its path, or create "
        f"{CONFIG_NAME} in your project's folder, by hand or with horkos init if your version "
        "has it."
    )
    raise ConfigLoadError([ConfigProblem(None, None, message, fix, "config_not_found")])


def _named(path: Path, cwd: Path, variable: str | None) -> Path:
    """The file at `path`, given directly or, when `variable` is set, by that variable."""
    file = Path(os.path.normpath(cwd / path))
    if file.is_file():
        return file
    named = f"{variable} names {file}" if variable else f"The config path {file}"
    if file.is_dir():
        message = f"{named}, which is a folder, not a file."
        fix = f"Name the file itself, such as {file / CONFIG_NAME}."
        code = "config_is_folder"
    else:
        message = f"{named}, but no file is there."
        fix = "Correct the path."
        if variable:
            fix = f"Correct {variable}, or unset it to look for {CONFIG_NAME} from this folder up."
        code = "config_missing"
    raise ConfigLoadError([ConfigProblem(None, None, message, fix, code)])
