"""horkos.yaml: the models it's checked against, and the loader that reads it.

The models check shape and rules only: they never read files, the environment or the clock.
load_config() finds and reads the file, layers the environment and flags over it, and checks
it against them. Import from this package, never from its modules. See "Adding a config
section" in CONTRIBUTING.md.
"""

from horkos.config.base import ConfigModel
from horkos.config.loader import (
    ConfigLoadError,
    ConfigProblem,
    KeyPath,
    LoadedConfig,
    Source,
    load_config,
    resolve_local_path,
    resolve_relative_file,
)
from horkos.config.root import HorkosConfig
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
    "KeyPath",
    "LoadedConfig",
    "ManagedAgentsEngine",
    "OperatorSection",
    "PathsSection",
    "ProjectSection",
    "ServerSection",
    "Source",
    "load_config",
    "resolve_local_path",
    "resolve_relative_file",
]
