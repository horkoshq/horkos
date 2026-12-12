"""The state vocabulary, read from the packaged copy of design/tokens/states.json.

Every state label the CLI prints comes from here, so no label is ever written by hand. The copy in
horkos/data/ is made by scripts/copy-design-data.py and checked by `horkos check generated`.
"""

import json
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import cast

from horkos.output.tones import Tone, ToneName, tone

SOLID = "solid"
QUIET = "quiet"


@dataclass(frozen=True, slots=True)
class State:
    """One state: its group and id, its label, its tone and its style."""

    group: str
    id: str
    label: str
    tone: Tone
    style: str

    @property
    def bold(self) -> bool:
        """Solid states are a committed fact the operator must not miss, so they print bold."""
        return self.style == SOLID

    @property
    def dim(self) -> bool:
        """Quiet states are kept for the record, so they print dim."""
        return self.style == QUIET


def data_text(name: str) -> str:
    """Return the text of a packaged design file in horkos/data/, decoded as UTF-8."""
    return resources.files("horkos").joinpath("data", name).read_text(encoding="utf-8")


def parse_states(text: str) -> dict[tuple[str, str], State]:
    """Parse the text of states.json into states keyed by (group id, state id)."""
    document = cast("dict[str, list[dict[str, object]]]", json.loads(text))
    states: dict[tuple[str, str], State] = {}
    for group in document["groups"]:
        group_id = str(group["id"])
        for raw in cast("list[dict[str, str]]", group["states"]):
            value = State(
                group_id, raw["id"], raw["label"], tone(ToneName(raw["tone"])), raw["style"]
            )
            states[group_id, value.id] = value
    return states


@cache
def all_states() -> dict[tuple[str, str], State]:
    """Every state in the packaged states.json, read once."""
    return parse_states(data_text("states.json"))


def state(group: str, state_id: str) -> State:
    """Return the state `state_id` of `group`, for example `state("unit", "ready-for-go")`.

    Raises `KeyError` when states.json has no such state.
    """
    return all_states()[group, state_id]
