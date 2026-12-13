"""Secret names, the registry of every secret Horkos asks for, and the variables that hold them.

A SecretName is lowercase words joined by hyphens, such as `github-token`. It maps to exactly
one environment variable and back: `HORKOS_SECRET_GITHUB_TOKEN`, and `..._FILE` for a file. A
single underscore follows HORKOS, so the config loader, which takes only HORKOS_<SECTION>__<KEY>
with a double underscore, never reads one as an override of horkos.yaml. A name may not end in
`-file`, which would read as another secret's _FILE variable.

KNOWN_SECRETS holds one entry per secret a feature needs. Each entry arrives with its feature
(P1.9-1, P3.7, P5.1 to P5.3, P5.13); today it holds backup-passphrase, for encrypted backups
(P1.1-6). `horkos secret` takes any other name only with --custom, for plugins. A format hint
only ever warns: formats change, and a wrong guess must never stop someone storing a real key.
"""

import re
from dataclasses import dataclass
from typing import Literal

ENV_PREFIX = "HORKOS_SECRET_"
FILE_SUFFIX = "_FILE"
MAX_NAME = 64
_NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")

type Scope = Literal["user", "project"]
"""Where a keychain entry applies: every project of this user, or one project."""
SCOPES: tuple[Scope, ...] = ("project", "user")
"""The keychain scopes in lookup order: a project's entry overrides the user's."""


class BadSecretName(ValueError):  # noqa: N818 (named for what happened)
    """A name that isn't lowercase words joined by hyphens. It never repeats the name given: a
    value pasted where the name goes would otherwise be printed in the error."""

    code = "secrets.bad-name"


class SecretName(str):
    """A secret's name, checked: lowercase words joined by hyphens, such as anthropic-api-key."""

    __slots__ = ()

    def __new__(cls, text: str) -> "SecretName":
        if len(text) > MAX_NAME or not _NAME.fullmatch(text):
            raise BadSecretName(
                "That isn't a secret name: use lowercase letters and digits, in words joined by "
                f"single hyphens, at most {MAX_NAME} characters, such as github-token."
            )
        if text.endswith("-file"):
            raise BadSecretName("A secret name can't end in -file: it reads as another's file.")
        return super().__new__(cls, text)

    @classmethod
    def parse(cls, text: str) -> "SecretName":
        """Check `text` as SecretName(text) does. Code builds names this way: CodeQL reads any call
        spelled SecretName(...) as making a secret, and this holds only its name."""
        return cls(text)

    @property
    def variable(self) -> str:
        """The environment variable that holds the secret: HORKOS_SECRET_GITHUB_TOKEN."""
        return ENV_PREFIX + self.upper().replace("-", "_")

    @property
    def file_variable(self) -> str:
        """The environment variable that names a file holding it: HORKOS_SECRET_..._FILE."""
        return self.variable + FILE_SUFFIX


def name_from_variable(variable: str) -> SecretName | None:
    """The secret a HORKOS_SECRET_ variable holds, or None when it names none."""
    if not variable.upper().startswith(ENV_PREFIX):
        return None
    rest = variable[len(ENV_PREFIX) :]
    if rest.upper().endswith(FILE_SUFFIX):
        rest = rest[: -len(FILE_SUFFIX)]
    try:
        return SecretName.parse(rest.lower().replace("_", "-"))
    except BadSecretName:
        return None


@dataclass(frozen=True, slots=True)
class FormatHint:
    """A documented shape of a secret, such as a vendor's prefix. It only ever warns."""

    pattern: re.Pattern[str]
    described: str
    """What the shape is, in words: "GitHub tokens start with ghp_ or github_pat_"."""
    source: str
    """Where the vendor documents it."""

    def matches(self, text: str) -> bool:
        return self.pattern.fullmatch(text) is not None


@dataclass(frozen=True, slots=True)
class KnownSecret:
    """One secret Horkos asks for."""

    name: SecretName
    purpose: str
    """What it's for, in one plain sentence."""
    feature: str
    """The feature that uses it, such as "the Anthropic API engine"."""
    scope: Scope
    """Where `horkos secret set` stores it without --project or --user."""
    hint: FormatHint | None = None


BACKUP_PASSPHRASE = KnownSecret(
    SecretName.parse("backup-passphrase"),
    "The passphrase horkos backup --encrypt and horkos restore use without asking, for scripts.",
    "encrypted backups (horkos backup)",
    "project",
)
KNOWN_SECRETS: dict[SecretName, KnownSecret] = {BACKUP_PASSPHRASE.name: BACKUP_PASSPHRASE}
"""Every secret a feature asks for, by name. Each feature's unit adds its own entry."""


def known(name: SecretName) -> KnownSecret | None:
    """The registry's entry for `name`, or None for a custom name."""
    return KNOWN_SECRETS.get(name)
