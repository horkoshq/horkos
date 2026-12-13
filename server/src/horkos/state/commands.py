"""horkos state: path, list and attach, the commands about the folders where projects keep state.

`horkos state path` prints the folder a config uses and which rule chose it: --ledger, paths.state
where it's set, or the standard folder. `horkos state list` lists every project folder under the
standard root, with its project, config folder, last use (the ledger's modification time), size,
and marks for a running server and an orphan. `horkos state attach`, in horkos.state.attach, points
a folder at a project that moved. Each prints with the output kit and --json, and every failure
says what to do (horkos.state.locate). cli.py adds state_app to the root app.
"""

from datetime import datetime

from horkos.ledger.commands.stats import file_size
from horkos.output import HISTORY, Console, Item, JsonValue, ToneName, command, new_app, tone_item
from horkos.state.attach import attach_command
from horkos.state.holder import SERVER
from horkos.state.locate import ConfigOption, LedgerOption, locate
from horkos.state.location import LEDGER_NAME, StateLocation
from horkos.state.lock import running_server
from horkos.state.projects import Project, all_projects
from horkos.state.standard import standard_root


def path_command(out: Console, config: ConfigOption = None, ledger: LedgerOption = None) -> None:
    where = locate(out, config, ledger)
    if out.json_mode:
        out.json(
            {"command": "horkos state path", "ok": True, "folder": str(where.folder),
             "ledger": str(where.ledger), "chosen_by": where.chosen_by, "where": where.where}
        )  # fmt: skip
        return
    out.emit(out.accent(str(where.folder)))
    out.facts([("Chosen by", chosen_by(where))])


def chosen_by(where: StateLocation) -> str:
    """Which rule chose the folder, in words."""
    if where.chosen_by == "--ledger":
        return "--ledger, the folder of the ledger file given"
    if where.chosen_by == "paths.state":
        return f"paths.state, set at {where.where}"
    return f"the standard state folder for this project, under {where.where}"


def list_command(out: Console) -> None:
    root = standard_root()
    projects = all_projects(root)
    facts = [(project, project_facts(project)) for project in projects]
    if out.json_mode:
        documents = [
            project.data() | {"folder": str(project.folder)} | more for project, more in facts
        ]
        out.json(
            {"command": "horkos state list", "ok": True, "root": str(root), "projects": documents}
        )
        return
    out.items([project_item(project, more) for project, more in facts])
    count = f"{len(projects)} project folder{'' if len(projects) == 1 else 's'}"
    out.summary(f"{count} under {root}.")


def project_facts(project: Project) -> dict[str, JsonValue]:
    """What the folder holds now: the ledger's last change, the size, a server, an orphan."""
    try:
        changed = (project.folder / LEDGER_NAME).stat().st_mtime
        last_used: str | None = (
            datetime.fromtimestamp(changed).astimezone().isoformat("T", "seconds")
        )
    except OSError:
        last_used = None
    size = sum(each.stat().st_size for each in project.folder.rglob("*") if each.is_file())
    holder = running_server(project.folder)
    running = holder is not None and holder.purpose == SERVER
    return {"last_used": last_used, "size": size, "running": running, "orphan": project.orphan}


def project_item(project: Project, facts: dict[str, JsonValue]) -> Item:
    """One line of horkos state list."""
    marks = [mark for mark in ("running", "orphan") if facts[mark]]
    tone = (
        ToneName.GO
        if facts["running"]
        else ToneName.ATTENTION
        if facts["orphan"]
        else ToneName.NEUTRAL
    )
    used = str(facts["last_used"])[:16].replace("T", " ") if facts["last_used"] else "never used"
    cells = (project.folder.name, project.name, used, file_size(int(str(facts["size"]))))
    return tone_item(tone, *cells, ", ".join(marks) or "-", title=str(project.config_folder))


state_app = new_app(
    "state",
    "Find the folders where projects keep their state: the one this project uses, every one "
    "under the standard state root, and point one at a project that moved.",
    no_args_is_help=True,
)
command(
    state_app,
    "path",
    help="Print the state folder this project uses, and which rule chose it: --ledger, "
    "paths.state, or the standard state folder.",
    group=HISTORY,
    description="Print this project's state folder",
)(path_command)
command(
    state_app,
    "list",
    help="List every project folder under the standard state root, with its project, config "
    "folder, last use and size, and whether a server runs on it or its project is gone.",
    group=HISTORY,
    description="List every project's state folder",
)(list_command)
command(
    state_app,
    "attach",
    help="Point a state folder at this project, after it moved: its project.json then names this "
    "config folder. Asks first; refused while a server runs on the folder.",
    group=HISTORY,
    description="Attach a state folder to a moved project",
    usage="horkos state attach <folder>",
)(attach_command)
