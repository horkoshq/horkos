"""What the commands that write horkos.yaml share: the problems that stop a change. --yes, the
question before writing, and stopping with nothing written are in the output kit."""

from collections.abc import Sequence

from horkos.config import ConfigProblem
from horkos.config.commands.validate import problem_data, problem_item
from horkos.output import Console, JsonValue


def list_problems(out: Console, problems: Sequence[ConfigProblem]) -> list[JsonValue]:
    """Print the problems that stop a change under a heading. Returns them as --json gives
    them."""
    if not out.json_mode:
        out.heading("Problems")
        out.items([problem_item(problem, out.width()) for problem in problems])
    return [problem_data(problem) for problem in problems]
