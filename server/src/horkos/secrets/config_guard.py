"""The horkos.yaml secret guard: no secret is ever written in the config, or set through it.

The leak it prevents: a token pasted into horkos.yaml, which is committed, reviewed, copied into
issues and backed up, or set through a HORKOS_<SECTION>__<KEY> override that ends up in a CI log.
After loading, the config loader (horkos.config.loader.secret_guard) runs `scan` on the merged
data, the file's values and the environment's overrides alike, and every finding is a config
problem at its place. Two rules:

1. A string that holds a token in a format its vendor documents. The formats are prefixes, as
   the vendors publish them, then a run of token characters long enough that a word in a
   sentence never matches. They're hints, never the only check, and never shown: a finding names
   no vendor, prefix, length or part of the value.
2. A key whose name holds a secret word: token, api_key, password or secret. No config section
   has one, and test_conventions keeps it that way, so a key named like that is a secret put in
   the wrong place, whatever its value.

Sources, checked 13 Dec 2026. Each pattern below covers what the matching gitleaks v8.30.1 rule
(config/gitleaks.toml) matches, and more where the vendor documents more:
- Anthropic: keys start with sk-ant-: sk-ant-admin01- (Console Admin API keys) and sk-ant-api01-
  (Enterprise Admin API keys), https://platform.claude.com/docs/en/manage-claude/admin-api-keys;
  API keys, https://platform.claude.com/docs/en/manage-claude/api-keys. gitleaks:
  anthropic-api-key (sk-ant-api03-) and anthropic-admin-api-key (sk-ant-admin01-).
- GitHub: ghp_, github_pat_, gho_, ghu_, ghs_ and ghr_, "GitHub's token formats" in
  https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/about-authentication-to-github.
  ghs_ tokens are now about 520 characters with dots, and GitHub recommends
  ghs_[A-Za-z0-9\\.\\-_]{36,}: https://github.blog/changelog/2026-05-15-github-app-installation-tokens-per-request-override-header.
  gitleaks: github-pat, github-fine-grained-pat, github-oauth, github-app-token and
  github-refresh-token.
- Slack: xoxb-, xoxp-, xapp-, xoxe.xapp-, xwfp-, and xoxe.xoxb-, xoxe.xoxp- and xoxe- with token
  rotation, https://docs.slack.dev/authentication/tokens/ and
  https://docs.slack.dev/authentication/using-token-rotation/; xoxo- and xoxs- (legacy),
  https://docs.slack.dev/changelog/2016/05/19/authorship-changing-for-older-tokens/. gitleaks
  also has xoxa- and xoxr- (slack-legacy-workspace-token), kept here to match it.
- Horkos's own: horkos_local_, horkos_code_ and horkos_session_, the room's access token, sign-in
  codes and browser sessions (horkos.access.formats).
"""

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, cast

from horkos.access.formats import PATTERNS as ACCESS_PATTERNS

type Part = str | int

_START = r"(?<![A-Za-z0-9_.\-])"
TOKEN_FORMATS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(_START + pattern)
    for pattern in (
        r"sk-ant-[a-z]+[0-9]{2}-[A-Za-z0-9_\-]{20,}",  # Anthropic
        r"gh[pousr]_[A-Za-z0-9._\-]{30,}",  # GitHub, classic and app formats
        r"github_pat_[A-Za-z0-9_]{30,}",  # GitHub, fine-grained
        r"xox[bpaoesr]-[A-Za-z0-9\-]{10,}",  # Slack bot, user, legacy and refresh tokens
        r"xoxe\.xox[bp]-[A-Za-z0-9\-]{10,}",  # Slack, rotating
        r"(?:xoxe\.)?xapp-[A-Za-z0-9\-]{10,}",  # Slack app-level
        r"xwfp-[A-Za-z0-9\-]{10,}",  # Slack workflow
        *ACCESS_PATTERNS,  # The room's access token, sign-in codes and sessions
    )
)
SECRET_KEY_WORDS = ("token", "api_key", "apikey", "password", "secret")

VALUE_MESSAGE = "This looks like a secret. Secrets don't belong in horkos.yaml."
KEY_MESSAGE = "This key's name says it holds a secret. Secrets don't belong in horkos.yaml."
FIX = "Remove it, rotate it if it was ever committed, and store it with horkos secret set <name>."
CODE = "secret_in_config"


@dataclass(frozen=True, slots=True)
class Finding:
    """A secret in the config, at `path`: on the key itself when `on_key`, else on its value."""

    path: tuple[Part, ...]
    on_key: bool
    message: str
    fix: str = FIX
    code: str = CODE


def looks_like_token(text: str) -> bool:
    """Whether `text` holds a token in a documented format, anywhere in it, such as in a URL."""
    return any(pattern.search(text) for pattern in TOKEN_FORMATS)


def secret_key(name: str) -> bool:
    """Whether a key's name holds a secret word, in any case, with - or _ between words."""
    folded = name.lower().replace("-", "_")
    return any(word in folded for word in SECRET_KEY_WORDS)


def scan(data: Mapping[str, Any]) -> list[Finding]:
    """Every secret in `data`, the config as loaded: each key named like a secret, and each
    string value below any other key that holds a token. A flagged key's value isn't scanned:
    the one finding says it all."""
    return list(_walk(data, ()))


def _walk(node: object, path: tuple[Part, ...]) -> Iterator[Finding]:
    if isinstance(node, Mapping):
        for key, value in cast(Mapping[object, object], node).items():
            here = (*path, str(key))
            if secret_key(str(key)):
                yield Finding(here, True, KEY_MESSAGE)
            else:
                yield from _walk(value, here)
    elif isinstance(node, Sequence) and not isinstance(node, str):
        for index, value in enumerate(cast(Sequence[object], node)):
            yield from _walk(value, (*path, index))
    elif isinstance(node, str) and looks_like_token(node):
        yield Finding(path, False, VALUE_MESSAGE)
