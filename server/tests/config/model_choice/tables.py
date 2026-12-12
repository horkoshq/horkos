"""A second capability table, made of other data, for the tests: every check and resolve() run
against it through using_table(), which proves that adding or retiring a model is a data edit.

Its claude-code has two effort levels and a model with none; its managed-agents has no effort
levels at all, so the no-effort paths run on real data.
"""

from horkos.config import Capabilities, EngineFacts, ModelFacts, PresetFacts
from horkos.config.model_choice.capabilities import NO_EFFORT_LEVELS

SOURCE = ("https://docs.example.com/models",)
CHECKED = "2026-01-02"

WITH_EFFORTS = EngineFacts(
    kind="claude-code",
    sources=SOURCE,
    checked=CHECKED,
    efforts=("low", "high"),
    models=(
        ModelFacts("big-2", aliases=("big",), efforts=("low", "high")),
        ModelFacts("small-2", aliases=("small",), efforts=("low",)),
        ModelFacts("plain-2", aliases=(), efforts=NO_EFFORT_LEVELS),
    ),
    presets=(
        PresetFacts("fast", model="small", effort="low"),
        PresetFacts("balanced", model="big", effort="low"),
        PresetFacts("deep", model="big", effort="high"),
    ),
)

WITHOUT_EFFORTS = EngineFacts(
    kind="managed-agents",
    sources=SOURCE,
    checked=CHECKED,
    efforts=NO_EFFORT_LEVELS,
    models=(
        ModelFacts("flat-2", aliases=("flat",), efforts=NO_EFFORT_LEVELS),
        ModelFacts("wide-2", aliases=(), efforts=NO_EFFORT_LEVELS),
    ),
    presets=(
        PresetFacts("fast", model="flat", effort=None),
        PresetFacts("balanced", model="flat", effort=None),
        PresetFacts("deep", model="wide-2", effort=None),
    ),
)

ANYTHING = EngineFacts(
    kind="fake",
    sources=(),
    checked=CHECKED,
    efforts=("low",),
    models=(),
    presets=(
        PresetFacts("fast", model="x-fast", effort="low"),
        PresetFacts("balanced", model="x-balanced", effort="low"),
        PresetFacts("deep", model="x-deep", effort="low"),
    ),
    checks=False,
)

SECOND = Capabilities(
    preset_names=("fast", "balanced", "deep"),
    default_preset="balanced",
    engines=(WITH_EFFORTS, WITHOUT_EFFORTS, ANYTHING),
)
