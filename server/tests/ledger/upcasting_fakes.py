"""A fake chain of upcasters for the tests: ask.created goes from version 1 to 3.

Version 1 had `title`; version 2 renamed it `name`; version 3 added `tags`, empty by default.
"""

from horkos.ledger import Payload, Upcaster, Upcasters


def rename_title(payload: Payload) -> Payload:
    renamed = {key: value for key, value in payload.items() if key != "title"}
    return {**renamed, "name": payload.get("title", "")}


def add_tags(payload: Payload) -> Payload:
    return {**payload, "tags": payload.get("tags", [])}


FAKE_UPCASTERS = Upcasters(
    (
        Upcaster("ask.created", 2, "Add tags, empty by default", add_tags),
        Upcaster("ask.created", 1, "Rename title to name", rename_title),
    )
)
"""Given out of order, as a feature's list may be: Upcasters sorts each type's steps."""

V1: Payload = {"n": 1, "title": "Acme launch"}
V2: Payload = {"n": 1, "name": "Acme launch"}
V3: Payload = {"n": 1, "name": "Acme launch", "tags": []}
