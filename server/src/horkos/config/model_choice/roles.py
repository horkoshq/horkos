"""Roles by name: the name of the role in a role file, and the rules on models.roles."""

from typing import TYPE_CHECKING

from horkos.config.model_choice.problems import fail, join

if TYPE_CHECKING:
    from horkos.config.root import HorkosConfig


def role_name(role_file: str) -> str:
    """The name of the role in a role file: its file name without .md. The role in
    roles/reviewer.md is reviewer."""
    return role_file.rsplit("/", 1)[-1].removesuffix(".md")


def check_roles(config: "HorkosConfig") -> None:
    """Each name under models.roles is a role an agent follows, through one role file only.

    Two role files may share a name, such as roles/reviewer.md and team/reviewer.md, until
    models.roles names it: only then is it unclear which one it means.
    """
    files: dict[str, list[tuple[int, str]]] = {}
    for index, agent in enumerate(config.agents):
        files.setdefault(role_name(agent.role), []).append((index, agent.role))
    for name in config.models.roles:
        if name not in files:
            fail(
                "unknown_role",
                "No agent follows a role file named {role}.md, so this sets nothing. "
                "The roles in use are {roles}. Use one of them, or remove it.",
                f"models.roles.{name}",
                role=name,
                roles=join(sorted(files)),
            )
        different = list(dict.fromkeys(role for _, role in files[name]))
        if len(different) > 1:
            index = next(index for index, role in files[name] if role == different[1])
            fail(
                "role_name_twice",
                "Two role files are named {role}: {first} and {second}, so models.roles.{role} "
                "can't tell which one it means. Rename one of them.",
                f"agents[{index}].role",
                role=name,
                first=different[0],
                second=different[1],
            )
