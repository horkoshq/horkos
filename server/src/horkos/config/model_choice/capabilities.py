"""The capability table: the models each engine accepts, their effort levels, and the built-in
presets fast, balanced and deep. Data only: table.py holds the types, checks this table when it's
imported, and answers every question about it.

Adding or retiring a model is an edit here and nothing else. Read each fact from the engine's
current official docs, never from memory, record the pages under `sources` and the day under
`checked`, and leave out what the docs don't confirm.

Aliases, such as opus, stay as written in horkos.yaml: the engine maps them to a model when it
starts a session, so an alias follows the newest model it names. An organization can cap the
effort level its members use; a capped level runs at the cap instead, and Horkos reports that
when the engines apply these settings.

An engine with no effort levels says so with `efforts=NO_EFFORT_LEVELS`, never by leaving the
field out. None of the engines below is one today.
"""

from typing import Final

from horkos.config.model_choice.table import Capabilities, EngineFacts, ModelFacts, PresetFacts

NO_EFFORT_LEVELS: Final[tuple[str, ...]] = ()
"""The effort levels of an engine, or a model, that has none."""

EVERY_LEVEL: Final = ("low", "medium", "high", "xhigh", "max")
NO_XHIGH: Final = ("low", "medium", "high", "max")

CLAUDE_CODE_DOCS: Final = "https://code.claude.com/docs/en/"
PLATFORM_DOCS: Final = "https://platform.claude.com/docs/en/"

CLAUDE_CODE: Final = EngineFacts(
    kind="claude-code",
    sources=(
        f"{CLAUDE_CODE_DOCS}model-config",
        f"{CLAUDE_CODE_DOCS}cli-reference",
        f"{CLAUDE_CODE_DOCS}settings-reference",
        f"{PLATFORM_DOCS}build-with-claude/effort",
        f"{PLATFORM_DOCS}models/overview",
    ),
    checked="2026-12-12",
    efforts=EVERY_LEVEL,
    models=(
        ModelFacts("claude-fable-5-2", aliases=("fable",), efforts=EVERY_LEVEL),
        ModelFacts("claude-opus-5-5", aliases=("opus", "opus[1m]", "best"), efforts=EVERY_LEVEL),
        ModelFacts("claude-sonnet-5-5", aliases=("sonnet", "sonnet[1m]"), efforts=EVERY_LEVEL),
        ModelFacts("claude-haiku-5-5", aliases=("haiku",), efforts=EVERY_LEVEL),
        ModelFacts("claude-fable-5-1", aliases=(), efforts=EVERY_LEVEL),
        ModelFacts("claude-fable-5", aliases=(), efforts=EVERY_LEVEL),
        ModelFacts("claude-sonnet-5", aliases=(), efforts=EVERY_LEVEL),
        ModelFacts("claude-opus-4-6", aliases=(), efforts=NO_XHIGH),
        ModelFacts("claude-sonnet-4-6", aliases=(), efforts=NO_XHIGH),
    ),
    presets=(
        PresetFacts("fast", model="haiku", effort="low"),
        PresetFacts("balanced", model="sonnet", effort="medium"),
        PresetFacts("deep", model="opus", effort="high"),
    ),
)
"""Claude Code takes a model by alias or full id, through --model, and a level through
--effort. A level a model lacks runs at the highest level it has below it."""

MANAGED_AGENTS: Final = EngineFacts(
    kind="managed-agents",
    sources=(
        f"{PLATFORM_DOCS}managed-agents/agent-setup",
        f"{PLATFORM_DOCS}managed-agents/sessions",
        f"{PLATFORM_DOCS}build-with-claude/effort",
        f"{PLATFORM_DOCS}models/overview",
    ),
    checked="2026-12-12",
    efforts=EVERY_LEVEL,
    models=(
        ModelFacts("claude-fable-5-2", aliases=(), efforts=EVERY_LEVEL),
        ModelFacts("claude-opus-5-5", aliases=(), efforts=EVERY_LEVEL),
        ModelFacts("claude-sonnet-5-5", aliases=(), efforts=EVERY_LEVEL),
        ModelFacts("claude-haiku-5-5", aliases=(), efforts=EVERY_LEVEL),
    ),
    presets=(
        PresetFacts("fast", model="claude-haiku-5-5", effort="low"),
        PresetFacts("balanced", model="claude-sonnet-5-5", effort="medium"),
        PresetFacts("deep", model="claude-opus-5-5", effort="high"),
    ),
)
"""Managed Agents take a model by full id, with the effort in the agent's model object. The API
refuses a level the model doesn't have."""

FAKE: Final = EngineFacts(
    kind="fake",
    sources=(),
    checked="2026-12-12",
    efforts=("low", "medium", "high"),
    models=(),
    presets=(
        PresetFacts("fast", model="fake-fast", effort="low"),
        PresetFacts("balanced", model="fake-balanced", effort="medium"),
        PresetFacts("deep", model="fake-deep", effort="high"),
    ),
    checks=False,
)
"""The scripted engine runs no model, so it checks nothing: it accepts any model and any effort,
and a preset of yours needs no effort for it. Switching a config to fake never breaks it. Its
presets name placeholders."""

CAPABILITIES: Final = Capabilities(
    preset_names=("fast", "balanced", "deep"),
    default_preset="balanced",
    engines=(CLAUDE_CODE, MANAGED_AGENTS, FAKE),
)
"""Every engine Horkos runs, and what each accepts."""
