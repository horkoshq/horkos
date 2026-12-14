"""Versions of horkos.yaml's format, and the migrations that take a file from one to the next.

A file names its version on its first line. load_config refuses a file of another version,
with the fix: horkos config migrate, which runs each step from the file's version to
CURRENT_VERSION. See "Changing the config format" in CONTRIBUTING.md. Import from horkos.config.
"""

from collections.abc import Sequence

from horkos.config.document import ConfigDocument, get_value, set_value
from horkos.config.loader.keys import VERSION_KEY
from horkos.config.migrations import v1_to_v2
from horkos.config.migrations.registry import Migration, check_registry
from horkos.config.migrations.version import FileVersion, read_version
from horkos.config.root import CURRENT_VERSION

MIGRATIONS: tuple[Migration, ...] = (v1_to_v2.MIGRATION,)
"""Every step, in order: the one from version 1, then from 2, up to CURRENT_VERSION - 1."""


def plan(from_version: int, registry: Sequence[Migration] = MIGRATIONS) -> tuple[Migration, ...]:
    """The steps that take a file of `from_version` to the newest version `registry` reaches."""
    check_registry(registry, len(registry) + 1)
    return tuple(step for step in registry if step.from_version >= from_version)


def migrate(
    document: ConfigDocument, registry: Sequence[Migration] = MIGRATIONS
) -> tuple[Migration, ...]:
    """Run each step from the document's version, in order, setting its version after each.
    Returns the steps it ran. The document changes in memory only: nothing is written."""
    steps = plan(int(get_value(document, VERSION_KEY)), registry)
    for step in steps:
        step.apply(document)
        set_value(document, VERSION_KEY, step.to_version)
    return steps


__all__ = [
    "CURRENT_VERSION",
    "MIGRATIONS",
    "FileVersion",
    "Migration",
    "check_registry",
    "migrate",
    "plan",
    "read_version",
]
