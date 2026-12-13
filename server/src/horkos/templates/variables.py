"""The variables a role file can use, each with its docstring and the value it renders to.

This registry is the one list of them. Every value comes from the loaded config, through the
context render passes in, never from the environment or the clock, so one config renders the
same role on every machine. A unit that adds a config section adds its variables here, with
the section: delivery and review are next.
"""

import difflib
import inspect
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import PurePath
from types import MappingProxyType

from horkos.config import Agent, ConfigProblem, LoadedConfig, Source, resolve
from horkos.templates.syntax import Scanned


@dataclass(frozen=True)
class RoleContext:
    """What a role is rendered for: the config, the agent, and how to read a teammate's
    summary, which only the team variable needs, so role files are read only when it's used."""

    loaded: LoadedConfig
    agent: Agent
    summary_of: Callable[[Agent], str]


@dataclass(frozen=True)
class Variable:
    """One variable: its name, what it renders to in words, and its value for a context."""

    name: str
    about: str
    value: Callable[[RoleContext], str]


_REGISTRY: dict[str, Variable] = {}
VARIABLES: Mapping[str, Variable] = MappingProxyType(_REGISTRY)
"""Every variable, by name, in the order the docs list them."""


def _variable(name: str) -> Callable[[Callable[[RoleContext], str]], Callable[[RoleContext], str]]:
    def register(value: Callable[[RoleContext], str]) -> Callable[[RoleContext], str]:
        _REGISTRY[name] = Variable(name, inspect.cleandoc(value.__doc__ or ""), value)
        return value

    return register


@_variable("project.name")
def _project_name(context: RoleContext) -> str:
    """The project's name, from project.name, such as Acme Notes."""
    return context.loaded.config.project.name


@_variable("operator.name")
def _operator_name(context: RoleContext) -> str:
    """The operator's name, from operator.name: the one person who gives the GO."""
    return context.loaded.config.operator.name


@_variable("operator.handle")
def _operator_handle(context: RoleContext) -> str:
    """The operator's id in the room, from operator.handle, such as dana."""
    return context.loaded.config.operator.handle


@_variable("agent.id")
def _agent_id(context: RoleContext) -> str:
    """This agent's id, from its id in agents, such as reviewer."""
    return context.agent.id


@_variable("agent.name")
def _agent_name(context: RoleContext) -> str:
    """This agent's name, from its name in agents, or its id when it has none."""
    return context.agent.name


@_variable("agent.model")
def _agent_model(context: RoleContext) -> str:
    """The model this agent runs on, resolved through the default, its role and the agent, as
    horkos config models shows it."""
    return resolve(context.loaded.config, context.agent.id).model


@_variable("agent.effort")
def _agent_effort(context: RoleContext) -> str:
    """The effort level this agent runs at, resolved as agent.model is, or "the engine's
    default" when no layer sets one or the engine has no effort levels."""
    return resolve(context.loaded.config, context.agent.id).effort or "the engine's default"


@_variable("coordinator")
def _coordinator(context: RoleContext) -> str:
    """The coordinator's name and id, such as Coordinator (coordinator). When no agent
    coordinates, it names the operator and says so, such as "Dana Ortiz (dana), the operator,
    as no agent coordinates this room", so a sentence that uses it reads right either way."""
    found = next((each for each in context.loaded.config.agents if each.coordinator), None)
    if found is not None:
        return f"{found.name} ({found.id})"
    operator = context.loaded.config.operator
    return f"{operator.name} ({operator.handle}), the operator, as no agent coordinates this room"


@_variable("team")
def _team(context: RoleContext) -> str:
    """Every other agent in the room, as a Markdown list of "name (id): summary", in the order
    of agents, each summary read from that agent's role file's front matter."""
    others = [each for each in context.loaded.config.agents if each.id != context.agent.id]
    if not others:
        return "You are the only agent in this room."
    return "\n".join(f"- {each.name} ({each.id}): {context.summary_of(each)}" for each in others)


def name_problems(scanned: Scanned, shown_as: PurePath) -> list[ConfigProblem]:
    """A problem for each syntax problem in `scanned` and each name that isn't a variable."""
    problems = [
        ConfigProblem(None, Source.file(shown_as, p.line, p.column), p.message, p.fix, p.code)
        for p in scanned.problems
    ]
    for placeholder in scanned.placeholders:
        if placeholder.name in VARIABLES:
            continue
        close = difflib.get_close_matches(placeholder.name, list(VARIABLES), n=1)
        fix = f"Did you mean {close[0]}?" if close else None
        fix = fix or f"Use one of {', '.join(VARIABLES)}, or write \\{{{{ for a literal {{{{."
        message = f"{placeholder.name} isn't a variable."
        source = Source.file(shown_as, placeholder.line, placeholder.column)
        problems.append(ConfigProblem(None, source, message, fix, "unknown_variable"))
    return problems
