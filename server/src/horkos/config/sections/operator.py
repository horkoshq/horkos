"""The operator section: the one person who gives the GO."""

from pydantic import Field

from horkos.config.base import ConfigModel
from horkos.config.types import DisplayName, Identifier


class OperatorSection(ConfigModel):
    """The one person who gives the GO. Nothing lands without it."""

    name: DisplayName = Field(examples=["Dana Ortiz"])
    """Your name, as the room shows it."""

    handle: Identifier = Field(examples=["dana"])
    """Your id in the room, such as dana. It can't also be an agent's id."""
