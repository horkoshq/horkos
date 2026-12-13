"""horkos state attach <folder>: point a project's old state folder at it, after the project moved.

A standard state folder is found by the folder that holds horkos.yaml (horkos.state.projects), so
once a project moves, its old folder becomes an orphan, and the next command makes a new, empty
one. attach rewrites the old folder's project.json to name this config folder, so the project
finds its ledger again: its `attached` time is then the newest, so it wins over any folder made
since the move, which is kept, never deleted.

It asks first (--yes for scripts and --json), and rewrites project.json holding the folder's lock,
so it's refused, exit 4, while a server or a command uses that folder, or while a server runs on
this project's current folder. A folder with no project.json, or not under the standard root,
isn't a standard state folder, and is refused too.
"""

from pathlib import Path
from typing import Annotated

import typer

from horkos.output import Console, ExitCode, JsonValue, YesOption, ask, stop
from horkos.state.locate import ConfigOption, fail, load
from horkos.state.lock import StateLock, running_server
from horkos.state.projects import PROJECTS, attach, find_project, read_project, same_folder
from horkos.state.refusal import StateLocked
from horkos.state.standard import standard_root

FolderArgument = Annotated[
    Path,
    typer.Argument(
        help="The state folder to attach: its path, or its name as horkos state list shows it.",
        show_default=False,
    ),
]
PURPOSE = "state attach"


def attach_command(
    out: Console, folder: FolderArgument, config: ConfigOption = None, yes: YesOption = False
) -> None:
    loaded, root = load(out, config), standard_root()
    folder = root / PROJECTS / folder if len(folder.parts) == 1 and not folder.exists() else folder
    folder = folder.absolute()
    result: dict[str, JsonValue] = {
        "command": "horkos state attach", "folder": str(folder), "config_folder": str(loaded.folder)
    }  # fmt: skip
    project = read_project(folder)
    if project is None:
        fail(out, f"{folder} isn't a Horkos state folder: it has no project.json.",
             "name a folder that horkos state list shows.", ExitCode.USAGE)  # fmt: skip
    if not same_folder(folder.parent, root / PROJECTS):
        fail(out, f"{folder} isn't under the standard state root, {root}.",
             "name a folder that horkos state list shows. A folder elsewhere is used through "
             "paths.state.", ExitCode.USAGE)  # fmt: skip
    if same_folder(project.config_folder, loaded.folder):
        _done(out, result | {"ok": True, "applied": False}, f"{folder} is already this project's.")
        return
    current = find_project(root, loaded.folder)
    if current is not None and running_server(current.folder) is not None:
        stop(out, result, f"A server is running for this project, on {current.folder}.",
             "stop it with horkos stop, then attach.", ExitCode.REFUSED)  # fmt: skip
    if not out.json_mode:
        gone = " (gone)" if project.orphan else ""
        facts = [("Project", project.name), ("Was for", f"{project.config_folder}{gone}")]
        out.facts([*facts, ("Now for", str(loaded.folder))])
    if not yes:
        ask(out, result, f"Point {folder} at this project?", "Nothing changed.")
    try:
        with StateLock.acquire(folder, PURPOSE):
            attach(project, loaded.folder, loaded.config.project.name)
    except StateLocked as locked:
        detail = [locked.detail] if locked.detail else []
        holder: dict[str, JsonValue] = {"holder": locked.holder_data()}
        stop(out, result | holder, locked.what, locked.fix, ExitCode.REFUSED, detail)
    except OSError as error:
        stop(out, result, f"Can't rewrite {folder / 'project.json'}: {error.strerror or error}.",
             "check that you can write to the folder.")  # fmt: skip
    previous = str(current.folder) if current is not None else None
    summary = f"Attached {folder} to this project."
    if previous is not None:
        summary += f" The folder it used until now, {previous}, is kept: delete it once unneeded."
    _done(out, result | {"ok": True, "applied": True, "previous": previous}, summary)


def _done(out: Console, document: dict[str, JsonValue], summary: str) -> None:
    if out.json_mode:
        out.json(document)
    else:
        out.summary(summary)
