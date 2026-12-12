"""horkos.yaml: the models it's checked against, and the loader that reads it.

The models check shape and rules only: they never read files, the environment or the clock.
load_config() finds and reads the file, layers the environment and flags over it, and checks
it against them. Import from this package, never from its modules. See "Adding a config
section" in CONTRIBUTING.md.
"""

from horkos.config.base import ConfigModel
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
    "SCHEMA_URL",
    "Agent",
    "Agents",
    "ClaudeCodeEngine",
    "ConfigLoadError",
    "ConfigModel",
    "ConfigProblem",
    "DisplayName",
    "Engine",
    "FakeEngine",
    "HorkosConfig",
    "Identifier",
    "KeyFacts",
    "KeyPath",
    "LoadedConfig",
    "ManagedAgentsEngine",
    "OperatorSection",
    "PathsSection",
    "ProjectSection",
    "ServerSection",
    "Source",
    "build_schema",
    "config_facts",
    "facts_pattern",
    "find_facts",
    "full_example",
    "load_config",
    "reference_page",
    "resolve_local_path",
    "resolve_relative_file",
    "schema_text",
    "value_text",
    "variable_for",
]
