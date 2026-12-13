"""The paths section: where the project's code is, and where Horkos keeps its files."""

from pydantic import Field

from horkos.config.base import ConfigModel
from horkos.config.types import LocalPath


class PathsSection(ConfigModel):
    """Where the project's code is, and where Horkos keeps its own files."""

    checkout: LocalPath = Field(examples=["~/code/acme"])
    """The project's git checkout: the folder the agents work in."""

    state: LocalPath | None = Field(default=None, examples=["~/horkos-state/acme"])
    """The folder where Horkos keeps this project's state: its ledger and its lock. When it's
    unset, the project has a folder of its own under the standard state root for your system,
    found by the folder holding horkos.yaml: ~/.local/state/horkos on Linux, ~/Library/Application
    Support/Horkos on macOS, %LOCALAPPDATA%\\Horkos\\State on Windows. horkos state path prints
    which folder a project uses."""
