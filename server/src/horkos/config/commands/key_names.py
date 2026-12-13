"""A key named on the command line: what the models say about it, or a usage error that names
the closest key horkos.yaml can hold."""

import difflib
from typing import NoReturn

from horkos.config import CONFIG_NAME, NAME_PART, KeyFacts, facts_pattern, find_facts
from horkos.output import Console, ExitCode


def facts_for(out: Console, key: str, facts: tuple[KeyFacts, ...]) -> KeyFacts:
    """The facts for `key`, or for the list or the sections by name `key` is an item of, such
    as agents for agents[0]; a usage error for no key."""
    pattern = facts_pattern(key)
    found = (
        find_facts(pattern, facts)
        or find_facts(pattern.removesuffix("[]"), facts)
        or find_facts(pattern.removesuffix(f".{NAME_PART}"), facts)
    )
    if found is not None:
        return found
    fail_unknown_key(out, key, facts)


def fail_unknown_key(out: Console, key: str, facts: tuple[KeyFacts, ...]) -> NoReturn:
    """Exit 2: `key` isn't a key of horkos.yaml. The fix names the closest one, if any is close."""
    pattern = facts_pattern(key)
    close = difflib.get_close_matches(pattern, [each.path for each in facts], n=1, cutoff=0.5)
    hint = f"did you mean {close[0]}? " if close else ""
    out.fail(
        f"{CONFIG_NAME} has no key {key}.",
        f"{hint}Run horkos config explain --defaults to list every key.",
        ExitCode.USAGE,
        error_code="config.no-such-key",
    )
