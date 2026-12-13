"""Read the dependency inventories that the licence check judges.

Three formats, named in `.horkos/licenses.toml`:

- `python-environment`: every distribution installed in the environment `horkos` runs in, read
  with `importlib.metadata`. The licence is the `License-Expression` field (PEP 639) if there is
  one, else the `License` field if it is an alias or an SPDX expression, else the licence
  classifiers, each mapped through the aliases and joined with `AND`.
- `pnpm-licenses-json`: the output of `pnpm licenses list --json`, an object that maps each licence
  string to the packages under it.
- `cargo-metadata`: the output of `cargo metadata --format-version 1`. Every package except the
  workspace members is a dependency.

Commands run from the repository root with a list of arguments, never through a shell. The program
is looked up on PATH with `shutil.which`, which also finds `pnpm.cmd` on Windows.
"""

import json
import re
import shutil
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import cast

from horkos.checks import spdx
from horkos.checks.files import CheckError
from horkos.checks.license_policy import (
    CARGO_METADATA,
    PNPM_LICENSES_JSON,
    PYTHON_ENVIRONMENT,
    Source,
)
from horkos.checks.process_tree import run_with_timeout

# SPDX's value for "no licence information was found".
NO_LICENSE = "NOASSERTION"

# The project's own distribution, which is not a dependency.
SELF_DISTRIBUTION = "horkos-cli"

DEFAULT_TIMEOUT_SECONDS = 300.0
OUTPUT_TAIL_LINES = 10
_SHOWN_TEXT_LENGTH = 80


class InventoryError(CheckError):
    """A source's command failed, or its output is not in the expected format."""

    fix = "check that the source's command runs on its own from the repository root, then retry."
    code = "check.tool-failed"


@dataclass(frozen=True, slots=True)
class Package:
    """One dependency: where it was found, and its licence.

    `found` is the licence string as the source gives it, for the report and for matching an
    exception. `expression` is the SPDX expression to judge, or None when none could be read.
    """

    source: str
    name: str
    version: str
    found: str
    expression: str | None


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _shown(text: str) -> str:
    """Collapse whitespace and shorten long text, such as a whole licence in a `License` field."""
    single = " ".join(text.split())
    if len(single) <= _SHOWN_TEXT_LENGTH:
        return single
    return single[: _SHOWN_TEXT_LENGTH - 3] + "..."


def _is_expression(text: str, aliases: Mapping[str, str]) -> bool:
    try:
        spdx.resolve(text, aliases)
    except spdx.SpdxError:
        return False
    return True


def _python_license(
    meta: metadata.PackageMetadata, aliases: Mapping[str, str]
) -> tuple[str, str | None]:
    expression = (meta.get("License-Expression") or "").strip()
    if expression:
        return expression, expression
    field = (meta.get("License") or "").strip()
    if field.upper() == "UNKNOWN":
        field = ""
    if field and _is_expression(field, aliases):
        return field, field
    classifiers = [
        classifier.strip()
        for classifier in meta.get_all("Classifier") or []
        if classifier.startswith("License ::") and classifier.strip() != "License :: OSI Approved"
    ]
    if classifiers:
        found = "; ".join(classifiers)
        mapped = [aliases.get(classifier) for classifier in classifiers]
        if any(target is None for target in mapped):
            return found, None
        return found, " AND ".join(f"({target})" for target in mapped)
    if field:
        return _shown(field), None
    return NO_LICENSE, None


def python_packages(
    source: str, distributions: Iterable[metadata.Distribution], aliases: Mapping[str, str]
) -> list[Package]:
    """Return the installed distributions, except this project's own, each once."""
    packages: dict[tuple[str, str], Package] = {}
    for distribution in distributions:
        meta = distribution.metadata
        name = meta["Name"]
        if _canonical(name) == SELF_DISTRIBUTION:
            continue
        found, expression = _python_license(meta, aliases)
        key = (_canonical(name), distribution.version)
        packages.setdefault(key, Package(source, name, distribution.version, found, expression))
    return list(packages.values())


def _object(value: object, what: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise InventoryError(f"expected {what} to be a JSON object")
    return cast(dict[str, object], value)


def _array(value: object, what: str) -> list[object]:
    if not isinstance(value, list):
        raise InventoryError(f"expected {what} to be a JSON array")
    return cast(list[object], value)


def _text(value: object, what: str) -> str:
    if not isinstance(value, str):
        raise InventoryError(f"expected {what} to be a string")
    return value


def pnpm_packages(source: str, data: object) -> list[Package]:
    """Return the packages in the output of `pnpm licenses list --json`, one per version."""
    packages: list[Package] = []
    for key, entries in _object(data, "the pnpm licence list").items():
        for entry in _array(entries, f"the packages under {key!r}"):
            item = _object(entry, f"a package under {key!r}")
            name = _text(item.get("name"), f"the name of a package under {key!r}")
            license_text = item.get("license", key)
            found = _text(license_text, f"the licence of {name}").strip() or NO_LICENSE
            expression = None if found == NO_LICENSE else found
            for version in _array(item.get("versions"), f"the versions of {name}"):
                version_text = _text(version, f"a version of {name}")
                packages.append(Package(source, name, version_text, found, expression))
    return packages


def cargo_packages(source: str, data: object) -> list[Package]:
    """Return the packages in `cargo metadata --format-version 1`, except the workspace members."""
    document = _object(data, "the cargo metadata")
    members = {
        _text(member, "a workspace member")
        for member in _array(document.get("workspace_members"), "workspace_members")
    }
    packages: list[Package] = []
    for entry in _array(document.get("packages"), "packages"):
        item = _object(entry, "a package")
        if _text(item.get("id"), "a package id") in members:
            continue
        name = _text(item.get("name"), "a package name")
        version = _text(item.get("version"), f"the version of {name}")
        license_value = item.get("license")
        if license_value is None or not _text(license_value, f"the licence of {name}").strip():
            packages.append(Package(source, name, version, NO_LICENSE, None))
        else:
            found = _text(license_value, f"the licence of {name}").strip()
            packages.append(Package(source, name, version, found, found))
    return packages


def run_inventory(root: Path, command: Sequence[str], timeout: float) -> bytes:
    """Run `command` from `root` and return its standard output. Raises `InventoryError`."""
    program = shutil.which(command[0])
    if program is None:
        raise InventoryError(
            f"{command[0]} is not installed or not on PATH",
            f"install {command[0]}, or run just setup, then run the check again.",
        )
    shown = " ".join(command)
    # The command comes from the repository's own policy file: trusted config, like the
    # justfile. It runs with a list of arguments, never through a shell, in a process group of
    # its own, so a timeout also stops what it started: on Windows, pnpm is a .cmd file, and the
    # node.exe it starts would outlive cmd.exe.
    try:
        finished = run_with_timeout([program, *command[1:]], root, timeout, merge_stderr=False)
    except OSError as error:
        raise InventoryError(f"{shown} could not start: {error.strerror or error}") from error
    if finished.returncode is None:
        raise InventoryError(f"{shown} timed out after {timeout:g}s")
    if finished.returncode != 0:
        tail = finished.errors.decode(errors="replace").splitlines()[-OUTPUT_TAIL_LINES:]
        # Prefixed, so that no line of the output can start a GitHub Actions workflow command.
        details = "".join(f"\n  | {line}" for line in tail)
        raise InventoryError(f"{shown} exited with code {finished.returncode}{details}")
    return finished.output


def _json(output: bytes, command: Sequence[str]) -> object:
    try:
        return json.loads(output)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InventoryError(f"{' '.join(command)} did not print valid JSON: {error}") from error


def collect(
    root: Path, source: Source, aliases: Mapping[str, str], timeout: float
) -> list[Package]:
    """Return the packages of one source, running its command if it has one."""
    if source.format == PYTHON_ENVIRONMENT:
        return python_packages(source.name, metadata.distributions(), aliases)
    data = _json(run_inventory(root, source.command, timeout), source.command)
    if source.format == PNPM_LICENSES_JSON:
        return pnpm_packages(source.name, data)
    if source.format == CARGO_METADATA:
        return cargo_packages(source.name, data)
    raise InventoryError(f"unknown source format {source.format!r}")
