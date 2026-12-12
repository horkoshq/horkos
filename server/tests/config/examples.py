"""Example configs for the config tests, as the plain data a YAML file would load to.

Each call returns a fresh copy, so a test can change it freely. `errors` validates data and
returns each error's location and message, the two parts a user sees.
"""

from typing import Any

from pydantic import BaseModel, TypeAdapter, ValidationError

Data = dict[str, Any]


def minimal() -> Data:
    """The smallest valid config: only the required fields."""
    return {
        "project": {"name": "Acme"},
        "operator": {"name": "Dana Ortiz", "handle": "dana"},
        "paths": {"checkout": "~/code/acme"},
        "agents": [{"id": "reviewer", "role": "roles/reviewer.md"}],
    }


def full() -> Data:
    """A config that sets every field."""
    return {
        "project": {"name": "Acme"},
        "operator": {"name": "Dana Ortiz", "handle": "dana"},
        "paths": {"checkout": "~/code/acme", "state": "~/horkos-state/acme"},
        "server": {"host": "::1", "port": 9000},
        "agents": [
            {"id": "lead", "name": "Lead", "role": "roles/lead.md", "coordinator": True},
            {"id": "builder", "name": "Builder", "role": "roles/builder.md", "coordinator": False},
            {
                "id": "reviewer",
                "name": "Reviewer",
                "role": "roles/reviewer.md",
                "coordinator": False,
            },
        ],
        "engine": {"kind": "claude-code", "auth": "api-key", "runtime": "docker"},
    }


def errors(target: type[BaseModel] | TypeAdapter[Any], data: object) -> list[tuple[str, str]]:
    """Validate `data` and return each error as its dotted location and its message.

    Fails the test when `data` is valid.
    """
    try:
        if isinstance(target, TypeAdapter):
            target.validate_python(data)
        else:
            target.model_validate(data)
    except ValidationError as error:
        return [(".".join(str(part) for part in e["loc"]), e["msg"]) for e in error.errors()]
    raise AssertionError(f"{data!r} is valid")
