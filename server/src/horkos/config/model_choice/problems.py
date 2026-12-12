"""The problems the model and effort rules raise, each worded once for the person who fixes it.

Each raises a PydanticCustomError with key_path in its ctx, the key at fault, so the loader points
at its line.
"""

from collections.abc import Sequence
from typing import LiteralString, NoReturn

from pydantic_core import PydanticCustomError

from horkos.config.model_choice.table import EngineFacts

SHOWN_MODELS = 5
"""How many models an unknown model's message lists."""


def fail(code: LiteralString, message: LiteralString, key: str | None, **values: str) -> NoReturn:
    """Raise the problem `code` at `key`, with `values` filled into `message`."""
    raise PydanticCustomError(code, message, {**values, "key_path": key})


def join(words: Sequence[str]) -> str:
    """a, b and c."""
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def unknown_model(engine: EngineFacts, model: str, key: str | None) -> NoReturn:
    """A model the engine doesn't know: a few it does, and where a newer one goes."""
    some = [each.names[0] for each in engine.models][:SHOWN_MODELS]
    fail(
        "unknown_model",
        "The {kind} engine doesn't know the model {model}. It knows {some}, among others. "
        "For a model newer than this Horkos, add it under models.extra_models.",
        key,
        kind=engine.kind,
        model=model,
        some=join(some),
    )


def effort_not_accepted(
    effort: str, where: str, accepted: Sequence[str], key: str | None, fix: LiteralString
) -> NoReturn:
    """An effort the model doesn't have. `where` names the model and where it was set."""
    if not accepted:
        fail(
            "effort_not_accepted",
            "{where}, has no effort levels, so it can't run at {effort}. "
            "Remove the effort, or choose another model.",
            key,
            where=where,
            effort=effort,
        )
    fail(
        "effort_not_accepted",
        "{where}, has no effort level {effort}. It has {efforts}. " + fix,
        key,
        where=where,
        effort=effort,
        efforts=join(list(accepted)),
    )


def effort_without_levels(engine: EngineFacts, key: str | None) -> NoReturn:
    """An effort set for an engine that has no effort levels at all."""
    fail(
        "effort_without_levels",
        "The {kind} engine has no effort levels, so no effort can be set for it. "
        "Remove the effort.",
        key,
        kind=engine.kind,
    )
