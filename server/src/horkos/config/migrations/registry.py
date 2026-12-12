"""Migration, one step of horkos.yaml's format, and the checks every registry of them passes."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from horkos.config.document import ConfigDocument


@dataclass(frozen=True)
class Migration:
    """One step forward of horkos.yaml's format: from `from_version` to the version after.

    Each lives in its own file, migrations/v<N>_to_v<N+1>.py, such as v1_to_v2.py, and is
    added to MIGRATIONS in horkos.config.migrations. `apply` changes the document only through
    the functions in horkos.config.document, so comments stay in place; migrate() sets the
    version after it.
    """

    from_version: int
    description: str
    """One line in plain words, shown before the change: Rename engine.auth to engine.sign_in."""
    apply: Callable[[ConfigDocument], None]

    @property
    def to_version(self) -> int:
        return self.from_version + 1


def check_registry(registry: Sequence[Migration], current: int) -> None:
    """Raise ValueError unless the steps run from version 1 to `current` with no gap and no
    repeat: one step from each version before `current`, in order."""
    found = [step.from_version for step in registry]
    expected = list(range(1, current))
    if found != expected:
        raise ValueError(
            f"the migrations start from versions {found}, but they must start from {expected}: "
            f"one from each version before {current}, in order"
        )
    for step in registry:
        description = step.description.strip()
        if not description or "\n" in description or description.endswith("."):
            raise ValueError(
                f"the migration from version {step.from_version} needs a one-line "
                "description with no full stop, such as Rename engine.auth to engine.sign_in"
            )
