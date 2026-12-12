"""The project section: what the room works on."""

from pydantic import Field

from horkos.config.base import ConfigModel
from horkos.config.types import DisplayName


class ProjectSection(ConfigModel):
    """The project this room works on."""

    name: DisplayName = Field(examples=["Acme"])
    """The project's name, shown in the UI and in the agents' rules."""
