"""Places the secrets guard's findings in horkos.yaml: a config problem at each secret's line.

The guard itself, and the leak it prevents, is horkos.secrets.config_guard. This module turns its
findings into ConfigProblems, placed where the key or value was written, in the file or in the
environment variable that set it. The value is never part of a problem.
"""

from collections.abc import Mapping

from horkos.config.loader.errors import ConfigProblem
from horkos.config.loader.sources import KeyPath, Origin
from horkos.secrets.config_guard import Finding, scan


def secret_problems(
    data: Mapping[str, object], origins: Mapping[KeyPath, Origin]
) -> list[ConfigProblem]:
    """A problem for each secret the guard finds in the merged config `data`."""
    return [_problem(finding, origins) for finding in scan(data)]


def _problem(finding: Finding, origins: Mapping[KeyPath, Origin]) -> ConfigProblem:
    path = KeyPath(finding.path)
    origin = _origin(path, origins)
    source = None if origin is None else origin.key if finding.on_key else origin.value
    return ConfigProblem(path, source, finding.message, finding.fix, finding.code)


def _origin(path: KeyPath, origins: Mapping[KeyPath, Origin]) -> Origin | None:
    """Where `path` was set: its own origin, or the nearest set above it, such as a whole list
    set by one variable."""
    while True:
        if path in origins:
            return origins[path]
        if not path.parts:
            return None
        path = path.parent
