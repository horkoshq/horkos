"""UPCASTERS: every upcaster Horkos ships, the one list every feature adds its steps to.

When a feature changes what a type's payload holds, it records new events at the next version,
and adds the step that reads the old one here, such as:

    def _split_title(payload: Payload) -> Payload:
        title, _, summary = str(payload["title"]).partition(": ")
        return {**payload, "title": title, "summary": summary}

    Upcaster("ask.created", 1, "Split title into title and summary", _split_title)

The steps shipped, by type:

- message.posted 1 to 2 (P1.3-6, Files): a message may attach files of its room, as their seqs
  in `files`. Every message recorded before holds none, so it reads as `files: []`.

A type's steps run from version 1, one per version: Upcasters refuses a gap or a repeat. Each
step reads plain JSON only, and this module imports nothing from a feature, so the ledger stays
below them all. Add a fixture of the old payload and test the step on it. See "Changing the
ledger" in CONTRIBUTING.md.
"""

from horkos.ledger.upcasting import Payload, Upcaster, Upcasters


def _no_files(payload: Payload) -> Payload:
    """A message.posted of version 1, which never held files, as version 2: `files: []`."""
    return {**payload, "files": []}


UPCASTERS: tuple[Upcaster, ...] = (
    Upcaster("message.posted", 1, "Add files, an empty list", _no_files),
)
"""Every step, of every type."""

SHIPPED = Upcasters(UPCASTERS)
"""UPCASTERS, checked: what replay applies unless it's given others."""
