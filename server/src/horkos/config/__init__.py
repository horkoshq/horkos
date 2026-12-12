"""The models that horkos.yaml is checked against.

They check shape and rules only: they never read files, the environment or the clock. Import
from this package, never from its modules. See "Adding a config section" in CONTRIBUTING.md.
"""

from horkos.config.base import ConfigModel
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
    "ConfigModel",
    "DisplayName",
    "Engine",
    "FakeEngine",
    "HorkosConfig",
    "Identifier",
    "ManagedAgentsEngine",
    "OperatorSection",
    "PathsSection",
    "ProjectSection",
    "ServerSection",
]
