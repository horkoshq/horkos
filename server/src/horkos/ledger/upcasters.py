"""UPCASTERS: every upcaster Horkos ships, the one list every feature adds its steps to.

There are none yet: every type is at version 1. When a feature changes what a type's payload
holds, it records new events at the next version, and adds the step that reads the old one here:

    def _split_title(payload: Payload) -> Payload:
        title, _, summary = str(payload["title"]).partition(": ")
        return {**payload, "title": title, "summary": summary}

    UPCASTERS = (
        Upcaster("ask.created", 1, "Split title into title and summary", _split_title),
    )

A type's steps run from version 1, one per version: Upcasters refuses a gap or a repeat. Add a
fixture of the old payload and test the step on it. See "Changing the ledger" in CONTRIBUTING.md.
"""

from horkos.ledger.upcasting import Upcaster, Upcasters

UPCASTERS: tuple[Upcaster, ...] = ()
"""Every step, of every type."""

SHIPPED = Upcasters(UPCASTERS)
"""UPCASTERS, checked: what replay applies unless it's given others."""
