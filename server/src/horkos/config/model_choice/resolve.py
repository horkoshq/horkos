"""resolve(): the model and effort one agent runs at, and where each came from.

Each part, the model and the effort, is resolved on its own, through the layers in order: the
default, the agent's role, the agent, then a runtime choice. A later layer that sets a part
beats the ones before; a layer that leaves it out passes it on. Within a layer, a model or
effort set on its own beats the one its preset brings.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol

from horkos.config.model_choice.in_use import table_in_use
from horkos.config.model_choice.roles import role_name
from horkos.config.model_choice.table import engine_facts, has_efforts

if TYPE_CHECKING:
    from horkos.config.root import HorkosConfig

type Layer = Literal["default", "role", "agent", "runtime"]


class ChoiceLike(Protocol):
    """What a layer holds: a Choice, or an Agent, which has the same three parts."""

    @property
    def preset(self) -> str | None: ...
    @property
    def model(self) -> str | None: ...
    @property
    def effort(self) -> str | None: ...


@dataclass(frozen=True)
class SetBy:
    """Where one part came from: its layer, the key that set it, and the preset that brought
    it, if one did."""

    layer: Layer
    key: str | None
    """The key path that set it, such as agents[1].effort or models.default.preset. None for
    the runtime layer, which isn't in horkos.yaml."""
    preset: str | None = None
    """The preset that brought it, when the layer named one and set no part beside it."""
    role: str | None = None
    """The role's name, for the role layer."""


@dataclass(frozen=True)
class Resolved:
    """The model and effort one agent runs at, each with where it came from.

    `effort` is None when no layer set one, or when the engine has no effort levels: either way
    the engine runs at its own level, and an engine passes None on as is.
    """

    agent: str
    model: str
    model_set_by: SetBy
    effort: str | None
    effort_set_by: SetBy | None


@dataclass(frozen=True)
class LayerChoice:
    """One layer's choice for one agent, and the key path it's written at."""

    choice: ChoiceLike
    layer: Layer
    key: str | None
    role: str | None = None

    def set_by(self, part: str, preset: str | None = None) -> SetBy:
        """Where `part` came from when this layer set it: `part` is the key under the layer,
        preset, model or effort."""
        key = None if self.key is None else f"{self.key}.{part}"
        return SetBy(self.layer, key, preset, self.role)


def _agent_layers(
    config: "HorkosConfig", agent_id: str, runtime: ChoiceLike | None = None
) -> list[LayerChoice]:
    """The layers that choose for the agent `agent_id`, in order. Raises KeyError for no such
    agent."""
    index = next((i for i, agent in enumerate(config.agents) if agent.id == agent_id), None)
    if index is None:
        raise KeyError(agent_id)
    agent = config.agents[index]
    layers = [LayerChoice(config.models.default, "default", "models.default")]
    role = role_name(agent.role)
    if role in config.models.roles:
        key = f"models.roles.{role}"
        layers.append(LayerChoice(config.models.roles[role], "role", key, role))
    layers.append(LayerChoice(agent, "agent", f"agents[{index}]"))
    if runtime is not None:
        layers.append(LayerChoice(runtime, "runtime", None))
    return layers


def resolve(config: "HorkosConfig", agent_id: str, runtime: ChoiceLike | None = None) -> Resolved:
    """The model and effort the agent `agent_id` runs at, in a config that's been checked.

    `runtime` is a choice made while the room runs, which beats every layer in horkos.yaml.
    Raises KeyError for an agent or a preset the config doesn't have.
    """
    presets = preset_parts(config)
    found: dict[str, tuple[str, SetBy]] = {}
    for layer in _agent_layers(config, agent_id, runtime):
        found |= layer_parts(layer, presets)
    model, model_set_by = found["model"]
    effort = found.get("effort")
    if effort is None or not has_efforts(engine_facts(table_in_use(), config.engine.kind)):
        return Resolved(agent_id, model, model_set_by, None, None)
    return Resolved(agent_id, model, model_set_by, effort[0], effort[1])


type PresetParts = Mapping[str, tuple[str, str | None]]
"""Every preset the config can name, as its model and effort, by its name."""


def preset_parts(config: "HorkosConfig") -> PresetParts:
    """The engine's built-in presets, then the config's own, which replace any of the same name."""
    engine = engine_facts(table_in_use(), config.engine.kind)
    parts = {preset.name: (preset.model, preset.effort) for preset in engine.presets}
    parts |= {name: (each.model, each.effort) for name, each in config.models.presets.items()}
    return parts


def layer_parts(layer: LayerChoice, presets: PresetParts) -> dict[str, tuple[str, SetBy]]:
    """The parts one layer sets, each with where it came from."""
    choice, parts = layer.choice, dict[str, tuple[str, SetBy]]()
    if choice.preset is not None:
        model, effort = presets[choice.preset]
        parts["model"] = (model, layer.set_by("preset", choice.preset))
        if effort is not None:
            parts["effort"] = (effort, layer.set_by("preset", choice.preset))
    if choice.model is not None:
        parts["model"] = (choice.model, layer.set_by("model"))
    if choice.effort is not None:
        parts["effort"] = (choice.effort, layer.set_by("effort"))
    return parts


_LAYER_WORDS: dict[Layer, str] = {
    "default": "the default",
    "role": "the {role} role",
    "agent": "the agent",
    "runtime": "the runtime choice",
}


def set_by_words(set_by: SetBy) -> str:
    """Where a part came from, in words: the agent, or the reviewer role's preset careful."""
    words = _LAYER_WORDS[set_by.layer].format(role=set_by.role)
    return f"{words}'s preset {set_by.preset}" if set_by.preset is not None else words
