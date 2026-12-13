"""The `horkos check hashes` command: prove that exported files were not edited by hand.

Exit codes, as for the other checks (see `horkos.checks.cli`): 0 when every listed file matches
(and, with `--complete`, nothing is unlisted); 1 when a file is missing, differs or is unlisted, or
when the environment stops the check (not in a git repository, git missing); 2 for a usage error,
such as a manifest or folder that doesn't exist or is outside the repository; 3 when the manifest
is malformed.

`--format github` prints exactly what it printed before the output kit, because CI reads it.
"""

from typing import Annotated

import typer

from horkos.checks.annotations import OutputFormat, error_command
from horkos.checks.files import CheckError, list_files, repo_paths, repo_root
from horkos.checks.hashes import (
    UNLISTED_README,
    Problem,
    ProblemKind,
    check_entries,
    find_unlisted,
    load_manifest,
)
from horkos.checks.security_cli import refuse_json_with_github
from horkos.output import Console, Item, ToneName, tone_item

HASHES_HELP = (
    "Fail if any file listed in a sha256sum manifest is missing or differs from its listed "
    "SHA-256; with --complete, also fail on any file under a folder that the manifest leaves out."
)

_TITLES = {
    ProblemKind.MISMATCH: "Hash mismatch",
    ProblemKind.MISSING: "Listed file missing",
    ProblemKind.UNLISTED: "File not in the manifest",
}

HASHES_FIX = (
    "restore each file from git, or export the design files again so that the manifest and the "
    "files match. Never edit an exported file by hand."
)


def _files(count: int) -> str:
    return f"{count} file" if count == 1 else f"{count} files"


def _message(problem: Problem, manifest: str) -> str:
    if problem.kind is ProblemKind.MISMATCH:
        return (
            f"{problem.path}: sha256 differs from {manifest} line {problem.line} "
            f"(listed {problem.expected}, actual {problem.actual})"
        )
    if problem.kind is ProblemKind.MISSING:
        return f"{problem.path}: missing, but listed on {manifest} line {problem.line}"
    return f"{problem.path}: not listed in {manifest}"


def _annotation(problem: Problem, manifest: str) -> str:
    # A missing file has nowhere to show, so its annotation points at the manifest line instead.
    if problem.kind is ProblemKind.MISSING:
        where = {"file": manifest, "line": str(problem.line)}
    else:
        where = {"file": problem.path}
    return error_command({**where, "title": _TITLES[problem.kind]}, _message(problem, manifest))


def _item(problem: Problem, manifest: str) -> Item:
    return tone_item(
        ToneName.DANGER,
        title=_message(problem, manifest),
        path=problem.path,
        problem=problem.kind.value,
        line=problem.line,
        expected=problem.expected,
        actual=problem.actual,
    )


def hashes_command(
    out: Console,
    manifest: Annotated[
        str,
        typer.Argument(
            help="The manifest, relative to the repository root, e.g. design/SHA256SUMS.",
            show_default=False,
        ),
    ],
    complete: Annotated[
        str | None,
        typer.Option(
            "--complete",
            help=f"Also fail on any file under this folder that the manifest does not list, "
            f"apart from the manifest itself and the folder's {UNLISTED_README}.",
            show_default=False,
        ),
    ] = None,
    output_format: Annotated[
        OutputFormat,
        typer.Option(
            "--format",
            help="text: one line per failing file. github: one GitHub Actions error annotation "
            "per failing file, which shows inline on the pull request.",
        ),
    ] = OutputFormat.TEXT,
) -> None:
    refuse_json_with_github(out, output_format)
    try:
        root = repo_root()
        # On macOS and Windows, `Design` finds design/, as the file system does.
        manifest_path, folder = repo_paths(root, [manifest, complete or "."])
        entries = load_manifest(root, manifest_path)
        problems = check_entries(root, entries)
        if complete is not None:
            folder = "" if folder == "." else folder
            problems += find_unlisted(list_files(root), folder, manifest_path, entries)
    except CheckError as error:
        out.fail(str(error), error.fix, error.exit_code, error_code=error.code)
    matched = len(entries) - sum(1 for p in problems if p.kind is not ProblemKind.UNLISTED)
    checked = f"{_files(len(entries))} listed, {matched} match"
    scope = f", no unlisted file under {folder or complete}" if complete is not None else ""
    failed = f"{_files(len(problems))} failed the hash check ({checked})."
    passed = f"Every file in {manifest_path} matches ({checked}{scope})."
    if output_format is OutputFormat.GITHUB:
        for problem in problems:
            out.emit(_annotation(problem, manifest_path))
        out.emit(failed if problems else passed)
        if problems:
            raise typer.Exit(1)
        return
    out.items([_item(problem, manifest_path) for problem in problems])
    out.finish(ok=not problems, summary=failed if problems else passed, fix=HASHES_FIX)
