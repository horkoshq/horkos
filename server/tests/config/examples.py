"""Example configs for the config tests, as the plain data a YAML file would load to.

Each call returns a fresh copy, so a test can change it freely. `errors` validates data and
returns each error's location and message, the two parts a user sees.
"""

from typing import Any

from pydantic import BaseModel, TypeAdapter, ValidationError

from horkos.config import full_example

Data = dict[str, Any]


def minimal() -> Data:
    """The smallest valid config: only the required fields."""
    return {
        "version": 2,
        "project": {"name": "Acme"},
        "operator": {"name": "Dana Ortiz", "handle": "dana"},
        "repos": [{"id": "acme", "path": "~/code/acme"}],
        "agents": [{"id": "reviewer", "role": "roles/reviewer.md"}],
    }


def fake_engine() -> Data:
    """The smallest config on the fake engine, with every fake engine key set. Its script is
    fake.yaml, beside horkos.yaml."""
    data = minimal()
    data["engine"] = {
        "kind": "fake",
        "script": "fake.yaml",
        "time_scale": 0.5,
        "effort_cap": "medium",
    }
    return data


def full() -> Data:
    """A config that sets every field: the full example the reference page ends with."""
    return full_example()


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
