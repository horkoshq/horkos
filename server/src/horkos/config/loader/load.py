"""load_config(), the one way to load horkos.yaml: find it, read it, layer it, check it."""

import os
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePath
from types import MappingProxyType

from pydantic import ValidationError

from horkos.config.loader.environment import read_environment
from horkos.config.loader.errors import ConfigLoadError
from horkos.config.loader.fake_script import fake_script_problems
from horkos.config.loader.find import find_config
from horkos.config.loader.keys import VERSION_KEY, config_keys
from horkos.config.loader.layers import Flags, layer, sources_of
from horkos.config.loader.read_yaml import read_yaml
from horkos.config.loader.role_files import role_file_problems
from horkos.config.loader.secret_guard import secret_problems
from horkos.config.loader.sources import KeyPath, Source
from horkos.config.loader.validation import validation_problems
from horkos.config.root import HorkosConfig
from horkos.engines.fake import FakeScript


@dataclass(frozen=True)
class LoadedConfig:
    """A checked config, the file it came from, and where each of its values was set."""

    config: HorkosConfig
    file: Path
    """The absolute path of horkos.yaml."""
    folder: Path
    """The folder that holds horkos.yaml. Role files are read from it."""
    sources: Mapping[KeyPath, Source]
    """The source of every key path in `config`."""
    fake_script: FakeScript | None = None
    """The script engine.script names, read and checked, when the engine is fake and names one.
    The room passes it to the fake engine it starts."""

    def source_of(self, key: str | KeyPath) -> Source:
        """Where the value at `key`, such as "server.port" or "agents[1].role", was set.

        Raises KeyError when the config has no such key path.
        """
        path = KeyPath.parse(key) if isinstance(key, str) else key
        if path not in self.sources:
            raise KeyError(f"{path} isn't a key path in this config")
        return self.sources[path]


def load_config(
    path: str | os.PathLike[str] | None = None,
    *,
    flags: Flags | None = None,
    environ: Mapping[str, str] | None = None,
    cwd: str | os.PathLike[str] | None = None,
    text: str | None = None,
    files: Collection[str | os.PathLike[str]] = (),
) -> LoadedConfig:
    """Find, read and check horkos.yaml, with the environment's and the flags' overrides.

    `path` is the file to load, such as --config's value; without it, HORKOS_CONFIG or a
    search from `cwd` up finds it. `flags` maps key paths to (value, flag name). `environ` and
    `cwd` default to os.environ and the current folder; nothing below this reads either.
    `text`, when given, is checked in place of what the file holds, as if written there: a
    migration's result is checked this way before anything is written. `files` names role
    files about to be written with it: the role-file check takes each as a file that's there,
    so a new agent and its new role file pass together. A fake engine's script, when
    engine.script names one, is read and checked too, and each problem in it is placed in it.

    The file's version is checked first: an older or newer one stops loading, with the fix.
    Raises ConfigLoadError holding every problem found, in file order. A problem that makes
    the rest meaningless, such as a YAML syntax error, stops before validation.
    """
    environ = os.environ if environ is None else environ
    folder_now = Path.cwd() if cwd is None else Path(cwd).absolute()
    keys = config_keys()
    file = find_config(path, environ=environ, cwd=folder_now)
    # Imported here: horkos.config.migrations edits files through the document layer, which
    # reads them through this loader, so importing it at the top would import in a circle.
    from horkos.config.migrations.version import version_problems

    shown_as = _shown(file, folder_now)
    document = read_yaml(file, shown_as=shown_as, text=text)
    problems = version_problems(document, shown_as)
    # A version problem already says what's wrong with version: validation would repeat it.
    skip = {VERSION_KEY} if problems else set[KeyPath]()
    overrides, environment_problems = read_environment(environ, keys)
    problems.extend(environment_problems)
    layered = layer(document, overrides, flags or {}, keys)
    # A secret is a problem whatever else is wrong. Validation's own problem at the same key
    # could quote the value, so it's dropped (horkos.secrets.config_guard).
    secrets = secret_problems(layered.data, layered.origins)
    problems.extend(secrets)
    guarded = [problem.key for problem in secrets if problem.key is not None]
    config: HorkosConfig | None = None
    try:
        config = HorkosConfig.model_validate(layered.data)
    except ValidationError as error:
        found = validation_problems(error, layered, keys)
        problems.extend(
            problem
            for problem in found
            if problem.key not in skip and not _within(problem.key, guarded)
        )
    invalid = {problem.key for problem in problems if problem.key is not None}
    pending = {Path(each).resolve() for each in files}
    problems.extend(role_file_problems(layered, file.parent, invalid, pending))
    script_problems, script = fake_script_problems(layered, file.parent, invalid, folder_now)
    problems.extend(script_problems)
    if problems or config is None:
        raise ConfigLoadError(problems)
    sources = MappingProxyType(sources_of(config, layered.origins))
    return LoadedConfig(config, file, file.parent, sources, script)


def _within(key: KeyPath | None, guarded: list[KeyPath]) -> bool:
    return key is not None and any(key.is_within(each) for each in guarded)


def _shown(file: Path, cwd: Path) -> PurePath:
    """The file as problems name it: from the current folder when it's inside it."""
    return file.relative_to(cwd) if file.is_relative_to(cwd) else file
