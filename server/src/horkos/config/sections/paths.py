"""The paths section: where the project's code is, and where Horkos keeps its files."""

from typing import Annotated

from pydantic import Field, StringConstraints

from horkos.config.base import ConfigModel

LocalPath = Annotated[str, StringConstraints(min_length=1)]
"""A path on this machine, which may start with ~ for your home folder. Only its shape is checked
here: the loader resolves it."""


class PathsSection(ConfigModel):
    """Where the project's code is, and where Horkos keeps its own files."""

    checkout: LocalPath = Field(examples=["~/code/acme"])
    """The project's git checkout: the folder the agents work in."""

    state: LocalPath | None = Field(default=None, examples=["~/horkos-state/acme"])
    """The folder where Horkos keeps this project's state. When it's unset, Horkos uses the
    standard state folder for your operating system."""
