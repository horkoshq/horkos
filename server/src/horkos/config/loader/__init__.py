"""The config loader: turns horkos.yaml on disk into a checked HorkosConfig.

It finds the file, reads it as YAML 1.2 plain data, layers the environment's and the flags'
overrides over it, validates the result, and remembers where every value came from. Every
problem is reported with its file, line and column, and a fix. Import from horkos.config.
"""

from horkos.config.loader.environment import variable_for
from horkos.config.loader.errors import ConfigLoadError, ConfigProblem
from horkos.config.loader.fake_script import read_fake_script
from horkos.config.loader.find import CONFIG_NAME, CONFIG_VARIABLE, find_config
from horkos.config.loader.keys import FILE_ONLY, VERSION_KEY
from horkos.config.loader.load import LoadedConfig, load_config
from horkos.config.loader.read_yaml import YamlValue, read_value, read_yaml_value
from horkos.config.loader.resolve import resolve_local_path, resolve_relative_file
from horkos.config.loader.role_files import FileProblem, file_problem
from horkos.config.loader.sources import KeyPath, Source

__all__ = [
    "CONFIG_NAME",
    "CONFIG_VARIABLE",
    "FILE_ONLY",
    "VERSION_KEY",
    "ConfigLoadError",
    "ConfigProblem",
    "FileProblem",
    "KeyPath",
    "LoadedConfig",
    "Source",
    "YamlValue",
    "file_problem",
    "find_config",
    "load_config",
    "read_fake_script",
    "read_value",
    "read_yaml_value",
    "resolve_local_path",
    "resolve_relative_file",
    "variable_for",
]
