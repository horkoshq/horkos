"""The engine section: what runs the agents' sessions.

`kind` picks the engine, and each engine has its own settings. A setting given to the wrong kind
fails with a message that names the kind it belongs to.
"""

from typing import Annotated, Literal, get_args

from pydantic import BeforeValidator, Field
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel


class FakeEngine(ConfigModel):
    """A scripted engine for tests and demos. It runs no model."""

    kind: Literal["fake"] = "fake"
    """Picks this engine."""


class ClaudeCodeEngine(ConfigModel):
    """Runs each agent as a Claude Code session. This is the default engine."""

    kind: Literal["claude-code"] = "claude-code"
    """Picks this engine."""

    auth: Literal["subscription", "api-key"] = "subscription"
    """How sessions sign in: with your Claude subscription, or with an API key. The key itself
    never goes in horkos.yaml."""

    runtime: Literal["host", "docker"] = "host"
    """Where sessions run: on this machine, or in a Docker container."""


class ManagedAgentsEngine(ConfigModel):
    """Runs each agent as a hosted Claude Managed Agents session, not on this machine."""

    kind: Literal["managed-agents"] = "managed-agents"
    """Picks this engine."""


AnyEngine = FakeEngine | ClaudeCodeEngine | ManagedAgentsEngine
DEFAULT_KIND = "claude-code"
ENGINES: dict[str, type[ConfigModel]] = {
    model.model_fields["kind"].default: model for model in get_args(AnyEngine)
}
"""Each engine model, by its kind."""


def _check_kind(value: object) -> object:
    """Fill in the default kind, and refuse a setting that belongs to another kind."""
    if not isinstance(value, dict):
        return value
    data: dict[object, object] = {"kind": DEFAULT_KIND, **value}
    kind = data["kind"]
    if not isinstance(kind, str) or kind not in ENGINES:
        return data
    for key in data:
        owners = [name for name, model in ENGINES.items() if key in model.model_fields]
        if owners and kind not in owners:
            raise PydanticCustomError(
                "engine_kind_field",
                "{field} is a setting of the {owner} engine, not {kind}. "
                "Set kind: {owner}, or remove {field}.",
                {"field": key, "owner": owners[0], "kind": kind},
            )
    return data


Engine = Annotated[AnyEngine, Field(discriminator="kind"), BeforeValidator(_check_kind)]
"""One of the engines, picked by its kind. When kind is left out, it's claude-code."""
