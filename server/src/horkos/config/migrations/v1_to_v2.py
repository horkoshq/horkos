"""Version 1 to 2: paths.checkout becomes the first entry of repos.

Version 1 knew one folder of code, paths.checkout. Version 2 lists every repository the room
works in under repos, so the checkout becomes its one entry: its id is made from the folder's
name, and its path is the checkout's value exactly as written. paths keeps state, and goes when
nothing is left in it. The checkout's comments move with it, through move_key. A comment on
the paths: line itself goes with paths when it goes, as delete_key does with any key.
"""

import re

from horkos.config.document import (
    ConfigDocument,
    delete_key,
    get_value,
    move_key,
    rename_key,
    set_value,
)
from horkos.config.document.gaps import is_mapping
from horkos.config.loader.sources import KeyPath
from horkos.config.migrations.registry import Migration

ROOT = KeyPath(())
PATHS = KeyPath.parse("paths")
CHECKOUT = KeyPath.parse("paths.checkout")
REPOS = KeyPath.parse("repos")
ENTRY = KeyPath.parse("repos[0]")
FALLBACK_ID = "repo"
"""The id when the folder's name has no letter to start one."""


def id_for(path: str) -> str:
    """The id made from the last folder name of `path`: lowercase, each run of other characters
    one hyphen, trimmed to start with a letter and to 32 characters; repo if nothing's left.
    ~/src/Acme Commerce/ gives acme-commerce, and C:\\code\\2024_Site gives site."""
    name = re.split(r"[/\\]", path.rstrip("/\\"))[-1]
    words = re.sub(r"[^a-z0-9]+", "-", name.lower())
    words = re.sub(r"^[^a-z]+", "", words)[:32].strip("-")
    return words or FALLBACK_ID


def _move_checkout(document: ConfigDocument) -> None:
    """Make repos from paths.checkout. A file with no checkout, or one that has repos already,
    which version 1 never read, is left as it is: horkos config migrate then names what's
    missing or unknown, and nothing the user wrote is overwritten."""
    paths = document.root.get("paths")
    if "repos" in document.root or not is_mapping(paths) or "checkout" not in paths:
        return
    checkout = str(get_value(document, CHECKOUT))
    paths_at = list(document.root).index("paths")
    set_value(document, REPOS, [{"id": id_for(checkout)}])
    move_key(document, REPOS, ROOT, paths_at)
    rename_key(document, CHECKOUT, "path")
    move_key(document, PATHS.child("path"), ENTRY, 1)
    if not get_value(document, PATHS):
        delete_key(document, PATHS)


MIGRATION = Migration(1, "Move paths.checkout into repos", _move_checkout)
