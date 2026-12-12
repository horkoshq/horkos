"""The full example of horkos.yaml: every key set. The reference page ends with it, and the
config tests use it as their full config, so one test proves it valid for both."""

from typing import Any


def full_example() -> dict[str, Any]:
    """A config that sets every key, as the plain data its YAML loads to. A fresh copy each call."""
    return {
        "version": 1,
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
