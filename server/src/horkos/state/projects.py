"""Project folders under the standard state root: one per project, found by its config folder.

A project with no paths.state keeps its state in `<root>/projects/<slug>-<6 hex>/`. The slug comes
from project.name: lowercase ASCII letters, digits and hyphens, at most 40 characters, never a
Windows reserved name or ending in a dot or a space. The suffix is random, chosen once. The folder
holds project.json, written atomically and owner-only, as server.json is:

    {"config_folder": "/home/dana/code/acme", "name": "Acme",
     "created": "2026-12-12T21:02:03Z", "attached": "2026-12-12T21:02:03Z"}

Found by identity, never name: the first project.json whose config folder is this one, as the file
system says (same_folder() in horkos.state.paths), newest `attached` first, so a folder attached
by `horkos state attach` wins over one made since the project moved. With no match, a folder is
made with a fresh suffix, so two projects with one name never share it, holding projects.lock, so
two commands at once make one. A project.json whose config folder is gone marks an orphan.
"""

import json
import os
import re
import secrets
import time
import unicodedata
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from horkos.json_data import JsonData
from horkos.state.holder import write_private
from horkos.state.lock import open_lock_file, try_lock, unlock
from horkos.state.paths import name_problem, same_folder, state_path
from horkos.state.standard import make_private

PROJECTS, PROJECT_FILE, MAKING, SLUG_LENGTH = "projects", "project.json", "projects.lock", 40
MAKING_SECONDS = 10.0  # How long to wait for another command making a folder: far more than needed.


@dataclass(frozen=True, slots=True)
class Project:
    """A project folder under the root, as its project.json says. `config_folder` is the absolute
    path of the folder that holds the project's horkos.yaml."""

    folder: Path
    config_folder: Path
    name: str
    created: datetime
    attached: datetime
    """When the folder was made, or last pointed at a config folder by horkos state attach."""

    @property
    def orphan(self) -> bool:
        """Whether the config folder is gone: the project moved or was deleted."""
        return not self.config_folder.is_dir()

    def data(self) -> dict[str, JsonData]:
        """The fields as project.json holds them."""
        times = (self.created, self.attached)
        made, attached = (each.isoformat().replace("+00:00", "Z") for each in times)
        return {"config_folder": str(self.config_folder), "name": self.name, "created": made,
                "attached": attached}  # fmt: skip


def slug(name: str) -> str:
    """`name` as a folder name's start: "Proyecto Ñ" is proyecto-n, CON con-project, "" project."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:SLUG_LENGTH].rstrip("-") or "project"
    return text if name_problem(text) is None else f"{text}-project"


def read_project(folder: Path) -> Project | None:
    """The Project in `folder`'s project.json, or None when it's missing or malformed."""
    try:
        data = json.loads(state_path(folder, PROJECT_FILE).read_text(encoding="utf-8"))
        made, attached = (datetime.fromisoformat(data[key]) for key in ("created", "attached"))
        config, name = Path(data["config_folder"]), data["name"]
    except (OSError, ValueError, RecursionError, TypeError, KeyError):
        return None
    zones = (made.tzinfo, attached.tzinfo)
    if not isinstance(name, str) or not config.is_absolute() or None in zones:
        return None
    return Project(folder, config, name, made.astimezone(UTC), attached.astimezone(UTC))


def write_project(project: Project) -> None:
    text = json.dumps(project.data(), indent=2, ensure_ascii=False) + "\n"
    write_private(state_path(project.folder, PROJECT_FILE), text)


def all_projects(root: Path) -> list[Project]:
    """Every project folder under `root`, the newest attached first."""
    try:
        folders = [each for each in (root / PROJECTS).iterdir() if each.is_dir()]
    except OSError:
        return []
    found = [project for each in folders if (project := read_project(each)) is not None]
    return sorted(found, key=lambda each: (each.attached, each.folder.name), reverse=True)


def find_project(root: Path, config_folder: Path) -> Project | None:
    """The first project folder under `root` for the config in `config_folder`, or None."""
    matches = (p for p in all_projects(root) if same_folder(p.config_folder, config_folder))
    return next(matches, None)


def project_folder(root: Path, config_folder: Path, name: str) -> Path:
    """The state folder under `root` for the config in `config_folder`, made owner-only with its
    project.json when there's none. Raises OSError when it can't be made."""
    projects = make_private(root / PROJECTS)
    with _making(projects):
        if (found := find_project(root, config_folder)) is not None:
            return found.folder
        while True:
            folder = state_path(projects, f"{slug(name)}-{secrets.token_hex(3)}")
            try:
                folder.mkdir(mode=0o700)
                break
            except FileExistsError:  # One chance in 16 million.
                continue
        made = datetime.now(UTC).replace(microsecond=0)
        write_project(Project(folder, config_folder.absolute(), name, made, made))
        return folder


def attach(project: Project, config_folder: Path, name: str) -> Project:
    """Point `project`'s folder at the config in `config_folder`, named `name`, from now: after
    every other folder's `attached`, to the microsecond, so it's the first found."""
    root = project.folder.parent.parent
    later = [each.attached + timedelta(microseconds=1) for each in all_projects(root)]
    when = max([datetime.now(UTC), *later])
    moved = replace(project, config_folder=config_folder.absolute(), name=name, attached=when)
    write_project(moved)
    return moved


@contextmanager
def _making(projects: Path) -> Generator[None]:
    fd = open_lock_file(projects, create=True, name=MAKING)
    try:
        deadline = time.monotonic() + MAKING_SECONDS
        while not try_lock(fd):
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Another command is making a folder in {projects}.")
            time.sleep(0.02)
        yield
    finally:
        unlock(fd)
        os.close(fd)
