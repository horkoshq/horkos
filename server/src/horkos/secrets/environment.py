"""child_environment: the environment every process Horkos starts gets, with no secret in it.

The leak it prevents: an agent, an engine, git or a check reading the operator's keys from its
own environment. A child inherits its parent's environment unless it's given another, and an
agent can print its environment, or a tool it runs can. So every process Horkos starts gets
`env=child_environment(...)`: a copy of the environment with every HORKOS_SECRET_* variable
removed, the _FILE ones too, so a child can't even learn where a secret file is. An engine passes
exactly the one variable a session needs, such as ANTHROPIC_API_KEY, through `extra`, and only
that. tests/secrets/test_conventions.py fails the build when a module under server/src starts a
process without it.

Variable names are compared in upper case: Windows' environment ignores case, so
horkos_secret_x is the same variable there.
"""

import os
from collections.abc import Mapping

from horkos.secrets.names import ENV_PREFIX


def is_secret_variable(name: str) -> bool:
    """Whether `name` is a HORKOS_SECRET_ variable, a _FILE one included, in any case."""
    return name.upper().startswith(ENV_PREFIX)


def child_environment(
    extra: Mapping[str, str] | None = None, *, base: Mapping[str, str] | None = None
) -> dict[str, str]:
    """A copy of `base` (the current environment by default) without any HORKOS_SECRET_
    variable, with `extra` added over it.

    `base` is for a caller that builds an environment from nothing, as the sample repo's git
    runner does: it's scrubbed the same way. Raises ValueError when `extra` sets a
    HORKOS_SECRET_ variable: a child is given a secret under the name its own tool reads.
    """
    given = dict(extra or {})
    passed = sorted(name for name in given if is_secret_variable(name))
    if passed:
        raise ValueError(
            f"{', '.join(passed)}: pass a secret to a child under the name its tool reads, "
            "never as a HORKOS_SECRET_ variable"
        )
    source = os.environ if base is None else base
    kept = {name: value for name, value in source.items() if not is_secret_variable(name)}
    return kept | given
