"""horkos.yaml: the models it's checked against, and the loader that reads it.

The models check shape and rules only: they never read files, the environment or the clock.
load_config() finds and reads the file, layers the environment and flags over it, and checks
it against them. The document layer edits the file in place, keeping its comments, and the
migrations take a file of an older format to this one. Import from this package, never from its
modules. See "Adding a config section" and "Changing the config format" in CONTRIBUTING.md.
"""

from horkos.config.base import ConfigModel
from horkos.config.document import (
    ConfigDocument,
    EditError,
    Layout,
    WriteError,
    backup_path,
    delete_key,
    get_value,
    move_key,
    preview,
    rename_key,
    replace_file,
    set_value,
)
from horkos.config.loader import (
    CONFIG_NAME,
    CONFIG_VARIABLE,
    ConfigLoadError,
    ConfigProblem,
    KeyPath,
    LoadedConfig,
    Source,
    load_config,
    resolve_local_path,
    resolve_relative_file,
    variable_for,
)
from horkos.config.migrations import (
    CURRENT_VERSION,
    MIGRATIONS,
    FileVersion,
    Migration,
    check_registry,
    migrate,
    plan,
    read_version,
)
from horkos.config.root import HorkosConfig
from horkos.config.schema import (
    CANT_EXPRESS,
    SCHEMA_URL,
    KeyFacts,
    build_schema,
    config_facts,
    facts_pattern,
    find_facts,
    full_example,
    reference_page,
    schema_text,
    value_text,
)
from horkos.config.sections.agents import Agent, Agents
from horkos.config.sections.engine import (
    ClaudeCodeEngine,
    Engine,
    FakeEngine,
    ManagedAgentsEngine,
)
from horkos.config.sections.operator import OperatorSection
from horkos.config.sections.paths import PathsSection
from horkos.config.sections.project import ProjectSection
from horkos.config.sections.server import ServerSection
from horkos.config.types import DisplayName, Identifier

__all__ = [
    "CANT_EXPRESS",
    "CONFIG_NAME",
    "CONFIG_VARIABLE",
    "CURRENT_VERSION",
    "MIGRATIONS",
    "SCHEMA_URL",
    "Agent",
    "Agents",
    "ClaudeCodeEngine",
    "ConfigDocument",
    "ConfigLoadError",
    "ConfigModel",
    "ConfigProblem",
    "DisplayName",
    "EditError",
    "Engine",
    "FakeEngine",
    "FileVersion",
    "HorkosConfig",
    "Identifier",
    "KeyFacts",
    "KeyPath",
    "Layout",
    "LoadedConfig",
    "ManagedAgentsEngine",
    "Migration",
    "OperatorSection",
    "PathsSection",
    "ProjectSection",
    "ServerSection",
    "Source",
    "WriteError",
    "backup_path",
    "build_schema",
    "check_registry",
    "config_facts",
    "delete_key",
    "facts_pattern",
    "find_facts",
    "full_example",
    "get_value",
    "load_config",
    "migrate",
    "move_key",
    "plan",
    "preview",
    "read_version",
    "reference_page",
    "rename_key",
    "replace_file",
    "resolve_local_path",
    "resolve_relative_file",
    "schema_text",
    "set_value",
    "value_text",
    "variable_for",
]
