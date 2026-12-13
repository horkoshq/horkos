"""The `horkos check terms` command: find private terms before they leave this machine.

Exit codes, as for the other checks (see `horkos.checks.cli`): 0 when nothing matches, or when no
list is set; 1 on any match, or when the environment stops the check (not in a git repository,
git missing); 2 for a usage error, including a list that is set but missing; 3 when the list or
`.horkos/terms.toml` is malformed.

The list's path and its entries are never printed, in any mode or format: an error names the
setting and the line number, and a match shows only its first character.
"""

import os
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Annotated

import typer

from horkos.checks.files import CheckError, UsageError, repo_root
from horkos.checks.terms import (
    TERMS_CONFIG,
    Match,
    Term,
    find_list,
    find_matches,
    load_config,
    load_list,
    redact,
)
from horkos.checks.terms_sources import (
    KINDS,
    Text,
    history_texts,
    names,
    range_texts,
    stdin_text,
    working_tree,
)
from horkos.output import Console, ExitCode, Item, JsonValue, ToneName, tone_item

TERMS_HELP = (
    "Fail if any text matches the private term list kept outside the repository: by default the "
    "working tree and the current branch name; with --range, what a push of those commits "
    "publishes; with --all-history, everything every ref reaches; with --stdin, the text piped "
    f"in. Where the list is set is read from {TERMS_CONFIG.as_posix()}. With no list set, it "
    "skips and passes."
)
NO_LIST = "No private term list is set; skipping. See CONTRIBUTING.md."
CONTRIBUTING = 'If it already reached a pushed branch, see "Private term scan" in CONTRIBUTING.md.'
FIXES = {
    "tree": "remove each term from the files above, or rename the file or branch, then run the "
    "check again.",
    "range": "rewrite the commits in the range to remove each term from the files, file names, "
    f"messages and author details above (git rebase -i, git commit --amend --reset-author), then "
    f"push again. {CONTRIBUTING}",
    "history": f"each term above is in a commit or ref. {CONTRIBUTING} To find the commits that "
    "hold a blob: git log --all --find-object=<blob>.",
    "stdin": "remove each term from the text before you post it, then run the check again.",
}


def _count(number: int, kind: str) -> str:
    singular, plural = KINDS[kind]
    return f"{number} {singular if number == 1 else plural}"


def _scanned(kinds: Counter[str]) -> str:
    parts = [_count(kinds[kind], kind) for kind in KINDS if kinds[kind]]
    return ", ".join(parts) + " scanned" if parts else "nothing to scan"


def _item(text: Text, match: Match, terms: list[Term]) -> Item:
    # A file, branch or ref name shown beside a match may hold a term too: mask it there as well.
    source = redact(text.source, terms)
    data: dict[str, JsonValue] = {
        key: redact(value, terms) if isinstance(value, str) else value
        for key, value in text.data.items()
    }
    item = tone_item(ToneName.DANGER, f"{source}:{match.line}:{match.column}", title=match.masked)
    fields: dict[str, JsonValue] = {
        "kind": text.kind,
        "source": source,
        "line": match.line,
        "column": match.column,
        "match": match.masked,
        "entry_line": match.entry_line,
    }
    return replace(item, data=fields | data)


def _texts(
    root: Path | None, range_spec: str | None, all_history: bool, stdin: bool
) -> Iterator[Text]:
    if stdin:
        yield stdin_text(sys.stdin.buffer.read())
        return
    if root is None:
        root = repo_root()  # Not in a repository: this raises the check's usual error.
    if range_spec is not None:
        yield from range_texts(root, range_spec)
    elif all_history:
        yield from history_texts(root)
    else:
        yield from working_tree(root)


def _root() -> Path | None:
    try:
        return repo_root()
    except CheckError:
        return None


def _mode(range_spec: str | None, all_history: bool, stdin: bool) -> str:
    given = {"range": range_spec is not None, "history": all_history, "stdin": stdin}
    chosen = [name for name, value in given.items() if value]
    if len(chosen) > 1:
        raise UsageError(
            "give only one of --range, --all-history and --stdin",
            "run the check once for each mode you need.",
        )
    return chosen[0] if chosen else "tree"


def _scan(texts: Iterable[Text], terms: list[Term], kinds: Counter[str]) -> list[Item]:
    found: list[Item] = []
    for text in texts:
        kinds[text.kind] += 1
        found.extend(_item(text, match, terms) for match in find_matches(text.content, terms))
    return found


def terms_command(
    out: Console,
    list_path: Annotated[
        str | None,
        typer.Option(
            "--list",
            help="The private term list to use. Default: the environment variable, then the git "
            f"config key, both named in {TERMS_CONFIG.as_posix()}.",
            show_default=False,
        ),
    ] = None,
    range_spec: Annotated[
        str | None,
        typer.Option(
            "--range",
            help="Scan what a push of <from>..<to> publishes: every new blob, file name, commit "
            "message, author and committer. One commit alone means its whole history.",
            show_default=False,
        ),
    ] = None,
    all_history: Annotated[
        bool,
        typer.Option(
            "--all-history",
            help="Scan every blob, file name, commit message, author, committer and ref name that "
            "any ref reaches.",
        ),
    ] = False,
    stdin: Annotated[
        bool,
        typer.Option("--stdin", help="Scan the text on standard input, such as a PR body."),
    ] = False,
    extra_names: Annotated[
        list[str] | None,
        typer.Option(
            "--name",
            help="Also scan this name, such as the branch being pushed. Repeat it for more.",
            show_default=False,
        ),
    ] = None,
) -> None:
    kinds: Counter[str] = Counter()
    try:
        mode = _mode(range_spec, all_history, stdin)
        root = _root()
        config = load_config(root)
        source = find_list(list_path, os.environ, config, Path.cwd())
        if source is None:
            out.finish(ok=True, summary=NO_LIST, extra={"skipped": True})
            return
        terms = load_list(source, config)
        texts = [_texts(root, range_spec, all_history, stdin), names(extra_names or ())]
        found = [item for group in texts for item in _scan(group, terms, kinds)]
    except CheckError as error:
        out.fail(str(error), error.fix, error.exit_code, error_code=error.code)
    except OSError as error:
        out.fail(
            f"could not read a file to scan: {error.strerror}",
            FIXES["tree"],
            ExitCode.FAILED,
            error_code="check.cant-read",
        )
    out.items(found)
    places = len({str(row.data["source"]) for row in found})
    matches = "match" if len(found) == 1 else "matches"
    failed = (
        f"{len(found)} private term {matches} in {places} "
        f"{'place' if places == 1 else 'places'} ({_scanned(kinds)})."
    )
    passed = f"No private term found ({_scanned(kinds)})."
    out.finish(ok=not found, summary=failed if found else passed, fix=FIXES[mode])
