"""Where a secret comes from, in order. The first source that has it wins:

1. HORKOS_SECRET_<NAME>: for CI, containers and headless servers.
2. HORKOS_SECRET_<NAME>_FILE: a path to an owner-only file holding it, as containers mount
   secrets. Refused, never skipped, when others can read it (horkos.secrets.secret_file).
3. The keychain, this project's entry: account `<project id>/<name>`.
4. The keychain, the user's entry, shared by every project: account `user/<name>`.

The keychain is opened only when the environment has nothing, so a headless server that sets
the variables never needs one.
"""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal

from horkos.secrets.errors import MissingSecret
from horkos.secrets.keychain import Keychain, pick
from horkos.secrets.names import SCOPES, Scope, SecretName
from horkos.secrets.secret_file import read_file
from horkos.secrets.value import SecretValue

type Kind = Literal["environment", "file", "keychain-project", "keychain-user"]
LABELS: Mapping[Kind, str] = {
    "environment": "environment",
    "file": "file",
    "keychain-project": "keychain for this project",
    "keychain-user": "keychain for you",
}


@dataclass(frozen=True, slots=True)
class Where:
    """A source that holds a secret, never the value: the kind, and the variable or account."""

    kind: Kind
    detail: str

    @property
    def label(self) -> str:
        return LABELS[self.kind]


def account(name: SecretName, scope: Scope, project: str | None) -> str:
    """The keychain account for `name`: user/<name>, or <project id>/<name>."""
    if scope == "project":
        if not project:
            raise ValueError("a project-scope entry needs the project's id")
        return f"{project}/{name}"
    return f"user/{name}"


def from_environment(
    name: SecretName, environ: Mapping[str, str]
) -> tuple[Where, SecretValue] | None:
    """Sources 1 and 2. An empty variable counts as unset."""
    if environ.get(name.variable):
        return Where("environment", name.variable), SecretValue(environ[name.variable])
    if path := environ.get(name.file_variable):
        return Where("file", name.file_variable), read_file(path)
    return None


def from_keychain(
    name: SecretName, project: str | None, keychain: Keychain
) -> tuple[Where, SecretValue] | None:
    """Sources 3 and 4: this project's entry, then the user's."""
    for scope in SCOPES:
        if scope == "project" and not project:
            continue
        found = keychain.read(account(name, scope, project))
        if found is not None:
            kind: Kind = "keychain-project" if scope == "project" else "keychain-user"
            return Where(kind, account(name, scope, project)), found
    return None


def find(
    name: SecretName,
    project: str | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    keychain: Callable[[], Keychain] = pick,
) -> tuple[Where, SecretValue] | None:
    """The first source that has `name`, and its value. Raises NoSecureKeychain when it falls
    through to the keychain and none works, and SecretFileRefused for a bad file."""
    environ = os.environ if environ is None else environ
    return from_environment(name, environ) or from_keychain(name, project, keychain())


def get_secret(name: str, project: str | None = None) -> SecretValue | None:
    """The secret `name`, from the first source that has it, or None. `project` is the
    project's id; without it, only the user's keychain entry is looked at."""
    found = find(SecretName.parse(name), project)
    return None if found is None else found[1]


def require_secret(name: str, project: str | None = None) -> SecretValue:
    """The secret `name`, or MissingSecret, which says how to set it."""
    checked = SecretName.parse(name)
    value = get_secret(checked, project)
    if value is None:
        raise MissingSecret(
            f"The secret {checked} isn't set.",
            [f"run horkos secret set {checked}, or set {checked.variable} on a server."],
        )
    return value


def where_is(name: str, project: str | None = None) -> Where | None:
    """Which source has `name`, without revealing it: None when no source does."""
    found = find(SecretName.parse(name), project)
    return None if found is None else found[0]
