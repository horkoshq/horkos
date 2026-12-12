"""Turns the paths stored in horkos.yaml into paths on this machine, for the code that uses them.

The loader stores paths as written, ~ and all, so the config means the same on every machine
and the config writer can save it back unchanged. Code that opens a path calls these. Neither
reads the disk, the environment or the current folder: the caller passes them in.
"""

from pathlib import Path


def resolve_relative_file(value: str, *, folder: Path) -> Path:
    """The file a RelativeFile names, such as roles/reviewer.md, inside `folder`: the folder that
    holds horkos.yaml. A RelativeFile uses forward slashes on every system, so each part is
    joined on its own and the result uses this system's separator."""
    return folder.joinpath(*value.split("/"))


def resolve_local_path(value: str, *, home: Path, folder: Path) -> Path:
    """The path a LocalPath names, such as ~/code/acme, on this machine.

    A first part of ~ means `home`, the user's home folder. Only ~ on its own is read that way, so
    ~dana/code is a folder named ~dana. A relative path is read from `folder`, the folder that
    holds horkos.yaml; an absolute one, such as /srv/acme or C:\\code\\acme on Windows, is
    kept. Symlinks aren't resolved.
    """
    path = Path(value)
    if path.parts[:1] == ("~",):
        return home.joinpath(*path.parts[1:])
    return path if path.is_absolute() else folder / path
