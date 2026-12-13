"""Role files: rendering an agent's role with its variables, and checking role files.

A role file is Markdown with YAML front matter that tells an agent what its job is. Its body
holds variables, `{{ name }}`, filled from the loaded config outside code only, so code samples
reach the agent as written. render_role() renders one agent's role: what that agent gets.
check_roles() checks every role file the config names, by the role lint, and returns each
problem placed as the config loader places its own. Both are pure: they read only the role
files LoadedConfig names, by the loader's safe path rules. VARIABLES lists every variable.

The room's system prompt is assembled from render_role() in a later release. No role text lives
in Python: the library is templates/roles/ at the repository root, copied into data/roles/.
"""

from pathlib import Path

from horkos.config import ConfigLoadError, ConfigProblem, LoadedConfig
from horkos.templates.files import read_role
from horkos.templates.front_matter import FrontMatter, Split, split_role
from horkos.templates.lint import SECTIONS, lint_role
from horkos.templates.render import RenderedRole, render_role
from horkos.templates.variables import VARIABLES, Variable


def check_roles(loaded: LoadedConfig, *, cwd: Path | None = None) -> tuple[ConfigProblem, ...]:
    """Every problem in the role files `loaded` names, each file once, in file order. Problems
    name files from `cwd`, the current folder when it's left out."""
    cwd = Path.cwd() if cwd is None else cwd
    problems: list[ConfigProblem] = []
    for role in dict.fromkeys(agent.role for agent in loaded.config.agents):
        text = read_role(loaded, role, cwd)
        if text.problem is not None:
            problems.append(text.problem)
        else:
            problems.extend(lint_role(text.text, text.shown_as))
    return ConfigLoadError(problems).problems


__all__ = [
    "SECTIONS",
    "VARIABLES",
    "FrontMatter",
    "RenderedRole",
    "Split",
    "Variable",
    "check_roles",
    "lint_role",
    "render_role",
    "split_role",
]
