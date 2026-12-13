"""Renders one agent's role: its role file's body with every variable filled in.

This is exactly what the agent gets from its role. The front matter describes the role to
people and to Horkos and is returned beside the body, never in it.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePath

from horkos.config import Agent, ConfigLoadError, LoadedConfig
from horkos.templates.files import read_role
from horkos.templates.front_matter import FrontMatter, split_role
from horkos.templates.syntax import scan
from horkos.templates.variables import VARIABLES, RoleContext, name_problems


@dataclass(frozen=True)
class RenderedRole:
    """One agent's role, rendered."""

    agent: str
    """The agent's id."""
    role: str
    """Its role file, as horkos.yaml writes it."""
    file: PurePath
    """The role file as problems and commands show it."""
    front_matter: FrontMatter
    body: str
    """The body, with every variable filled in, every escape written as `{{`, and the blank
    lines after the front matter left out."""
    variables: Mapping[str, str]
    """Each variable the body uses, in order of first use, with the value it rendered to."""


@dataclass(frozen=True)
class _Read:
    front_matter: FrontMatter
    body: str
    body_line: int
    file: PurePath


def _read(loaded: LoadedConfig, role: str, cwd: Path) -> _Read:
    """A role file's checked front matter and its body. Raises ConfigLoadError when it can't
    be read or its front matter isn't valid."""
    text = read_role(loaded, role, cwd)
    if text.problem is not None:
        raise ConfigLoadError([text.problem])
    split = split_role(text.text, text.shown_as)
    if split.front_matter is None:
        raise ConfigLoadError(split.problems)
    return _Read(split.front_matter, split.body, split.body_line, text.shown_as)


def render_role(loaded: LoadedConfig, agent_id: str, *, cwd: Path | None = None) -> RenderedRole:
    """Render the role of the agent `agent_id` in `loaded`.

    Problems name files from `cwd`, the current folder when it's left out. Raises KeyError for
    an agent the config doesn't have, and ConfigLoadError, with every problem found, when the
    role file, or a teammate's front matter that the team variable reads, isn't valid.
    """
    cwd = Path.cwd() if cwd is None else cwd
    agent = next((each for each in loaded.config.agents if each.id == agent_id), None)
    if agent is None:
        raise KeyError(agent_id)
    read = _read(loaded, agent.role, cwd)
    scanned = scan(read.body, first_line=read.body_line)
    problems = name_problems(scanned, read.file)
    if problems:
        raise ConfigLoadError(problems)

    def summary_of(teammate: Agent) -> str:
        return _read(loaded, teammate.role, cwd).front_matter.summary

    context = RoleContext(loaded, agent, summary_of)
    values: dict[str, str] = {}
    for placeholder in scanned.placeholders:
        if placeholder.name not in values:
            values[placeholder.name] = VARIABLES[placeholder.name].value(context)
    filled = (piece if isinstance(piece, str) else values[piece.name] for piece in scanned.pieces)
    body = "".join(filled).lstrip("\n")
    return RenderedRole(agent.id, agent.role, read.file, read.front_matter, body, values)
