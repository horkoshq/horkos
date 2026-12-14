"""Helpers for the loader tests: write a small horkos.yaml into a folder, then load or read it.

Each test writes its YAML inline, so its input sits next to its expected output.
"""

from collections.abc import Mapping
from pathlib import Path, PurePath

from horkos.config import ConfigLoadError, LoadedConfig, load_config
from horkos.config.loader.layers import Flags
from horkos.config.loader.read_yaml import YamlDocument, read_yaml

MINIMAL = """\
version: 2
project:
  name: Acme
operator:
  name: Dana Ortiz
  handle: dana
repos:
  - id: acme
    path: ~/code/acme
agents:
  - id: reviewer
    role: roles/reviewer.md
"""
"""The smallest valid horkos.yaml. Its one role file is roles/reviewer.md."""

SHOWN = PurePath("horkos.yaml")


def write(folder: Path, text: str | bytes, roles: tuple[str, ...] = ("reviewer",)) -> Path:
    """Write horkos.yaml and a role file for each name in `roles` into `folder`."""
    (folder / "roles").mkdir(exist_ok=True)
    for role in roles:
        (folder / "roles" / f"{role}.md").write_text(f"You are the {role}.\n", encoding="utf-8")
    file = folder / "horkos.yaml"
    if isinstance(text, bytes):
        file.write_bytes(text)
    else:
        file.write_text(text, encoding="utf-8", newline="\n")
    return file


def load(
    folder: Path,
    text: str | bytes = MINIMAL,
    *,
    environ: Mapping[str, str] | None = None,
    flags: Flags | None = None,
) -> LoadedConfig:
    """Write `text` as horkos.yaml in `folder`, then load it from there."""
    write(folder, text)
    return load_config(environ=environ or {}, flags=flags, cwd=folder)


def problems(
    folder: Path,
    text: str | bytes = MINIMAL,
    *,
    environ: Mapping[str, str] | None = None,
    flags: Flags | None = None,
) -> list[str]:
    """Each problem's text, as str() words it, from loading `text`. Fails if it loads."""
    try:
        load(folder, text, environ=environ, flags=flags)
    except ConfigLoadError as error:
        return [str(problem) for problem in error.problems]
    raise AssertionError("the config loaded")


def read(folder: Path, text: str | bytes) -> YamlDocument:
    """Write `text` as horkos.yaml and read it with read_yaml alone."""
    return read_yaml(write(folder, text, roles=()), shown_as=SHOWN)


def read_problems(folder: Path, text: str | bytes) -> list[str]:
    """Each problem's text from read_yaml alone. Fails if the file reads."""
    try:
        read(folder, text)
    except ConfigLoadError as error:
        return [str(problem) for problem in error.problems]
    raise AssertionError("the file read")
