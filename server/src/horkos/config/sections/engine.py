"""The engine section: what runs the agents' sessions.

`kind` picks the engine, and each engine has its own settings. A setting given to the wrong kind
fails with a message that names the kind it belongs to.
"""

from typing import Annotated, Literal, cast, get_args

from pydantic import AfterValidator, BeforeValidator, Field, Strict
from pydantic.config import JsonDict
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel
from horkos.config.types import RelativeFile


def _check_script_name(value: str) -> str:
    if not value.endswith((".yaml", ".yml")):
        raise PydanticCustomError(
            "script_not_yaml",
            "{path} isn't a YAML file. A fake engine script's name ends in .yaml or .yml.",
            {"path": value},
        )
    return value


ScriptFile = Annotated[
    RelativeFile,
    AfterValidator(_check_script_name),
    Field(
        json_schema_extra={
            "pattern": r"\.ya?ml$",
            "patternErrorMessage": "End the name in .yaml or .yml.",
        }
    ),
]
"""A RelativeFile that ends in .yaml or .yml: a fake engine script beside horkos.yaml."""

TimeScale = Annotated[float, Strict(), Field(ge=0, allow_inf_nan=False)]
"""A number of 0 or more. Strict, so a quoted number or true is an error, not a speed."""


class FakeEngine(ConfigModel):
    """A scripted engine for tests, demos and trying Horkos with no account. It runs no model:
    each turn follows the script, or answers that it received the message."""

    kind: Literal["fake"] = "fake"
    """Picks this engine."""

    script: ScriptFile | None = Field(default=None, examples=["fake.yaml"])
    """The script the agents follow, a YAML file in the folder that holds horkos.yaml, such as
    fake.yaml. Left out, every turn answers "(fake) <agent> received: <message>". Its rules are
    in the fake engine reference."""

    time_scale: TimeScale = Field(default=1.0, examples=[1.0, 0])
    """How fast scripted agents work: it multiplies every wait and the pace of streamed text.
    1 is natural, for demos; 0 is instant, for tests; 2 is twice as slow."""

    effort_cap: Literal["low", "medium", "high"] | None = Field(default=None, examples=["medium"])
    """The highest effort level a session runs at. A higher level is lowered to it, with a
    notice, as a capped plan would: how a demo shows a capped level. Left out, nothing is
    capped."""


class ClaudeCodeEngine(ConfigModel):
    """Runs each agent as a Claude Code session. This is the default engine."""

    kind: Literal["claude-code"] = "claude-code"
    """Picks the engine that runs the sessions. Left out, it's claude-code."""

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


def _kind_schema(schema: JsonDict) -> None:
    """What _check_kind does, in JSON Schema: kind may be left out, and then it's claude-code,
    and each kind takes its own settings only.

    Pydantic gives a oneOf with a discriminator, which needs kind and matches every engine when
    it's missing. Each kind becomes an if/then on its model instead, and the default kind's
    branch also holds when kind is left out.
    """
    mapping = cast(dict[str, str], cast(JsonDict, schema.pop("discriminator"))["mapping"])
    del schema["oneOf"]
    default = ENGINES[DEFAULT_KIND].model_fields["kind"]
    kinds: list[str] = [DEFAULT_KIND, *sorted(kind for kind in mapping if kind != DEFAULT_KIND)]
    kind_property: JsonDict = {
        "default": DEFAULT_KIND,
        "description": default.description,
        "enum": [*kinds],
        "type": "string",
    }
    schema["type"] = "object"
    schema["properties"] = {"kind": kind_property}
    schema["allOf"] = [_branch(each, mapping[each]) for each in kinds]


def _branch(kind: str, ref: str) -> JsonDict:
    """If kind is `kind`, the engine is the model at `ref`. Left out, kind is the default."""
    condition: JsonDict = {"properties": {"kind": {"const": kind}}}
    if kind != DEFAULT_KIND:
        condition["required"] = ["kind"]
    return {"if": condition, "then": {"$ref": ref}}


Engine = Annotated[
    AnyEngine,
    Field(discriminator="kind", json_schema_extra=_kind_schema),
    BeforeValidator(_check_kind),
]
"""One of the engines, picked by its kind. When kind is left out, it's claude-code."""
