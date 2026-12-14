"""The paths section: where Horkos keeps its own files. Your code's clones are under repos."""

from pydantic import Field

from horkos.config.base import ConfigModel
from horkos.config.types import LocalPath


class PathsSection(ConfigModel):
    """Where Horkos keeps its own files. The clones of your code are listed under repos."""

    state: LocalPath | None = Field(default=None, examples=["~/horkos-state/acme"])
    """The folder where Horkos keeps this project's state: its ledger and its lock. When it's
    unset, the project has a folder of its own under the standard state root for your system,
    found by the folder holding horkos.yaml: ~/.local/state/horkos on Linux, ~/Library/Application
    Support/Horkos on macOS, %LOCALAPPDATA%\\Horkos\\State on Windows. horkos state path prints
    which folder a project uses."""
