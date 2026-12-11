"""Settings shared by every test."""

import os

# Typer forces a color terminal when one of these is set, and GitHub Actions sets GITHUB_ACTIONS.
# Typer reads them when it is first imported, so they are cleared here, before any test imports it.
# The CLI's output in the tests is then the same in CI as on a contributor's machine.
for _name in ("GITHUB_ACTIONS", "FORCE_COLOR", "PY_COLORS"):
    os.environ.pop(_name, None)
