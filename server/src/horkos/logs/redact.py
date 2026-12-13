"""The secret filter: the last defence that keeps a secret out of every log line.

It runs on every handler, file and console, on the record as it's about to be written, and
replaces with [secret]:
- every value revealed in this process (horkos.secrets.revealed_values), wherever it appears in
  the message, the fields, the context, the cause chain or the traceback;
- every string in a token format the config guard documents (horkos.secrets.config_guard), such
  as a GitHub or Slack token, revealed or not.
A SecretValue already prints as SecretValue(****), and log fields never take one on purpose: this
filter catches what slips past, such as a token in a library's exception message. It's the last
defence, not the first: never log a secret, a body, a header, a query string or a cookie.

A revealed value shorter than MIN_LENGTH isn't replaced: so short a string is too common in
ordinary text to replace safely, and no credential Horkos stores is that short.
"""

import logging
from typing import cast

from horkos.logs.record import structured
from horkos.secrets import revealed_values
from horkos.secrets.config_guard import TOKEN_FORMATS

MASK = "[secret]"
MIN_LENGTH = 6


def scrub(text: str, secrets: list[str]) -> str:
    """`text` with each of `secrets` and each documented token format replaced by [secret]."""
    for secret in secrets:
        if secret in text:
            text = text.replace(secret, MASK)
    for pattern in TOKEN_FORMATS:
        text = pattern.sub(MASK, text)
    return text


def scrub_all(value: object, secrets: list[str]) -> object:
    """`value`, every string in it scrubbed, through mappings and lists."""
    if isinstance(value, str):
        return scrub(value, secrets)
    if isinstance(value, dict):
        items = cast(dict[object, object], value).items()
        return {key: scrub_all(each, secrets) for key, each in items}
    if isinstance(value, list):
        return [scrub_all(each, secrets) for each in cast(list[object], value)]
    return value


def known_secrets() -> list[str]:
    """The texts of the values revealed so far, longest first, so a secret that holds another
    is replaced whole."""
    texts = {each.reveal() for each in revealed_values()}
    return sorted((text for text in texts if len(text) >= MIN_LENGTH), key=len, reverse=True)


class SecretFilter(logging.Filter):
    """Scrubs the structured record (horkos.logs.record) before a handler writes it. Never
    drops a record: a record with a secret in it is written with the secret masked."""

    def filter(self, record: logging.LogRecord) -> bool:
        line = structured(record)
        record.horkos = scrub_all(line, known_secrets())
        record.msg, record.args, record.exc_info, record.exc_text = "", None, None, None
        return True
