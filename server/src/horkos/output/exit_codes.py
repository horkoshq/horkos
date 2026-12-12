"""The exit codes every `horkos` command uses.

Source: design/guidelines/05-terminal-and-cli.md, "Exit codes".
"""

from enum import IntEnum


class ExitCode(IntEnum):
    """What a `horkos` process's exit status means."""

    OK = 0
    """Success."""
    FAILED = 1
    """A check or command failed, including when the environment stopped it: not in a git
    repository, a tool missing, a timeout."""
    USAGE = 2
    """A usage error: an unknown option, a missing or invalid argument. Click uses 2 as well."""
    CONFIG = 3
    """A config, policy or manifest file is malformed or missing."""
    REFUSED = 4
    """Refused by a gate: no GO rights, the tip moved, a guard, or a confirmation that needs a
    terminal."""
