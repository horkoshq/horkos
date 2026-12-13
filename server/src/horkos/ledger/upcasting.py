"""Upcasting: reading an event recorded at an older version of its type as the latest version.

Stored events never change. When what a type's payload holds changes, the type gets a new
version, and an Upcaster turns a payload of the version before into it. Reading applies each
step from the event's version to the latest, so replay only ever sees the latest. Every step
Horkos ships is in horkos.ledger.upcasters.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace

from horkos.ledger.errors import LedgerError
from horkos.ledger.events import TYPE_PATTERN, JsonData, StoredEvent

type Payload = Mapping[str, JsonData]


@dataclass(frozen=True, slots=True)
class Upcaster:
    """One step of an event type: a payload of `from_version` becomes one of the version after.

    `apply` is a pure function of plain JSON data: it reads nothing else and never changes the
    payload it's given; it returns a new one.
    """

    type: str
    from_version: int
    description: str
    """One line in plain words, with no full stop: Split title into title and summary."""
    apply: Callable[[Payload], Payload]

    @property
    def to_version(self) -> int:
        return self.from_version + 1


class Upcasters:
    """The upcasters of every type, checked when built: each type's steps run from version 1,
    one per version, with no gap and no repeat."""

    def __init__(self, steps: Iterable[Upcaster]) -> None:
        by_type: dict[str, list[Upcaster]] = {}
        for step in steps:
            _check_step(step)
            by_type.setdefault(step.type, []).append(step)
        for type_, chain in by_type.items():
            chain.sort(key=lambda step: step.from_version)
            found = [step.from_version for step in chain]
            if found != list(range(1, len(chain) + 1)):
                raise ValueError(
                    f"the upcasters of {type_} start from versions {found}, but they must start "
                    f"from {list(range(1, len(chain) + 1))}: one from each version, from 1"
                )
        self._chains = {type_: tuple(chain) for type_, chain in by_type.items()}

    def latest_version(self, type_: str) -> int:
        """The newest version of `type_`: 1 for a type with no upcasters."""
        return len(self._chains.get(type_, ())) + 1

    def steps(self, type_: str, from_version: int) -> tuple[Upcaster, ...]:
        """The steps that take `type_` from `from_version` to its latest version."""
        return self._chains.get(type_, ())[from_version - 1 :]


def _check_step(step: Upcaster) -> None:
    if not TYPE_PATTERN.fullmatch(step.type):
        raise ValueError(f"the upcaster's type {step.type!r} isn't a dotted lowercase name")
    if isinstance(step.from_version, bool) or step.from_version < 1:
        raise ValueError(
            f"the upcaster of {step.type} starts from {step.from_version}, not 1 or more"
        )
    description = step.description.strip()
    if not description or "\n" in description or description.endswith("."):
        raise ValueError(
            f"the upcaster of {step.type} from version {step.from_version} needs a one-line "
            "description with no full stop, such as Split title into title and summary"
        )


def upcast_event(event: StoredEvent, upcasters: Upcasters) -> StoredEvent:
    """`event` at its type's latest version, with `recorded_version` the version on disk.

    Raises LedgerError for a version newer than this Horkos knows.
    """
    latest = upcasters.latest_version(event.type)
    if event.version > latest:
        raise LedgerError(
            f"Event {event.seq} is {event.type} version {event.version}, and this Horkos knows "
            f"it only up to version {latest}.",
            "update Horkos: a newer one wrote this event.",
            code="ledger.event-too-new",
        )
    if event.version == latest:
        return event
    payload = event.payload
    for step in upcasters.steps(event.type, event.version):
        payload = step.apply(payload)
    return replace(event, version=latest, payload=payload, recorded_version=event.recorded_version)
