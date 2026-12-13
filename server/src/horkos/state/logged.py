"""logged: log a command that changes state to its project's log files, when it has a project.

horkos ledger migrate, horkos state attach, horkos secret set and unset, and horkos config set
and unset each write their own segment in the state folder's logs folder: command.started with
the start-up facts, what they changed, and the failure they end with, once, with its id shown.
A command run with no project to log to, such as horkos secret set --user outside one, logs
nothing: it never makes a state folder only to log.
"""

from collections.abc import Generator
from contextlib import ExitStack, contextmanager
from pathlib import Path

from horkos.config import LoadedConfig
from horkos.logs import BadLogLevel, logged_command
from horkos.output import Console, ExitCode
from horkos.state.location import LEDGER_NAME, StateLocation, state_folder_for
from horkos.state.paths import PathTooLong, state_path
from horkos.state.projects import find_project
from horkos.state.standard import standard_root


def existing_state(loaded: LoadedConfig | None) -> StateLocation | None:
    """The project's state folder when it's there already, or None: never made here."""
    if loaded is None:
        return None
    try:
        if loaded.config.paths.state is not None:
            return state_folder_for(loaded, None, home=Path.home())  # Names it; makes nothing.
        root = standard_root(home=Path.home())
        found = find_project(root, loaded.folder)
    except (OSError, PathTooLong):
        return None
    if found is None:
        return None
    return StateLocation(found.folder, state_path(found.folder, LEDGER_NAME), "standard", str(root))


@contextmanager
def logged(
    out: Console, where: StateLocation | None, loaded: LoadedConfig | None = None
) -> Generator[None]:
    """Log the block as `out`'s command to `where`'s logs folder; nothing when `where` is None.
    A bad HORKOS_LOG_LEVEL ends the command, as it ends horkos serve."""
    if where is None or not where.folder.is_dir():
        yield
        return
    with ExitStack() as stack:
        try:
            stack.enter_context(logged_command(
                out.command, where.folder, section=loaded.config.logging if loaded else None,
                config=loaded.file if loaded else None, chosen_by=where.chosen_by,
                environ=out.environ,
            ))  # fmt: skip
        except BadLogLevel as error:
            out.fail(error.what, error.fix, ExitCode.USAGE, error_code=error.code)
        yield
