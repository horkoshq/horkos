"""horkos roles check and horkos roles show: the role files, checked and rendered.

`check` runs the role lint on every role file horkos.yaml names and prints each problem as
`horkos config validate` does, exiting 3 when there are any. `show` prints one agent's role
with its variables filled in, exactly what the agent gets from it.
"""

from typing import Annotated

import typer

from horkos.config import ConfigLoadError, LoadedConfig
from horkos.config.commands import ConfigOption, load, show_problems, shown
from horkos.output import (
    GET_STARTED,
    Console,
    ExitCode,
    JsonValue,
    ToneName,
    command,
    new_app,
    tone_item,
)
from horkos.templates import RenderedRole, check_roles, render_role

roles_app = new_app(
    "roles",
    "Check the role files horkos.yaml names, and show an agent's role with its variables filled.",
    no_args_is_help=True,
)

AgentArgument = Annotated[
    str, typer.Argument(help="The agent's id, as horkos.yaml names it.", show_default=False)
]


def _agents_by_role(loaded: LoadedConfig) -> dict[str, list[str]]:
    """Each role file, as horkos.yaml writes it, and the agents that follow it, in file order."""
    roles: dict[str, list[str]] = {}
    for agent in loaded.config.agents:
        roles.setdefault(agent.role, []).append(agent.id)
    return roles


def check_command(out: Console, config: ConfigOption = None) -> None:
    loaded = load(out, config)
    problems = check_roles(loaded)
    if problems:
        error = ConfigLoadError(problems)
        show_problems(out, error, what="The role files", check="horkos roles check")
    roles = _agents_by_role(loaded)
    if out.json_mode:
        listed: list[JsonValue] = [
            {"role": role, "agents": list(agents)} for role, agents in roles.items()
        ]
        out.json({"ok": True, "file": shown(loaded.file), "roles": listed, "problems": []})
        return
    out.items(
        [tone_item(ToneName.GO, role, title=", ".join(agents)) for role, agents in roles.items()]
    )
    count = f"{len(roles)} role file{'' if len(roles) == 1 else 's'}"
    out.summary(f"{count} in {shown(loaded.file)} {'is' if len(roles) == 1 else 'are'} valid.")


def show_command(out: Console, agent: AgentArgument, config: ConfigOption = None) -> None:
    loaded = load(out, config)
    try:
        rendered = render_role(loaded, agent)
    except KeyError:
        ids = ", ".join(each.id for each in loaded.config.agents)
        out.fail(
            f"{shown(loaded.file)} has no agent {agent}.",
            f"name one of its agents: {ids}.",
            ExitCode.USAGE,
            error_code="config.no-such-agent",
        )
    except ConfigLoadError as error:
        show_problems(out, error, what="The role file", check=f"horkos roles show {agent}")
    if out.json_mode:
        out.json(_rendered_data(rendered))
        return
    out.stream(rendered.body if rendered.body.endswith("\n") else rendered.body + "\n")


def _rendered_data(rendered: RenderedRole) -> dict[str, JsonValue]:
    front = rendered.front_matter
    return {
        "ok": True,
        "agent": rendered.agent,
        "role": rendered.role,
        "file": str(rendered.file),
        "front_matter": {
            "title": front.title,
            "summary": front.summary,
            "suggested_preset": front.suggested_preset,
            "reviews": front.reviews,
        },
        "variables": dict(rendered.variables),
        "body": rendered.body,
    }


command(
    roles_app,
    "check",
    help="Check every role file horkos.yaml names: its front matter, its sections, its words and "
    "its variables. Exits 3 when there is any problem.",
    group=GET_STARTED,
    description="Check the role files",
)(check_command)
command(
    roles_app,
    "show",
    help="Print an agent's role with its variables filled in: exactly what the agent gets from "
    "its role file.",
    group=GET_STARTED,
    description="Show an agent's role, filled in",
    usage="horkos roles show <agent>",
)(show_command)
