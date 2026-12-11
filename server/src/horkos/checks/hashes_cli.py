"""The `horkos check hashes` command: prove that exported files were not edited by hand.

Exit codes: 0 when every listed file matches (and, with `--complete`, nothing is unlisted), 1 when a
file is missing, differs or is unlisted, 2 when the check cannot run (not in a git repository, or a
manifest that cannot be read).
"""

from typing import Annotated, NoReturn

import typer

from horkos.checks.annotations import OutputFormat, error_command
from horkos.checks.files import CheckError, list_files, relative_path, repo_root
from horkos.checks.hashes import (
    UNLISTED_README,
    Problem,
    ProblemKind,
    check_entries,
    find_unlisted,
    load_manifest,
)

HASHES_HELP = (
    "Fail if any file listed in a sha256sum manifest is missing or differs from its listed "
    "SHA-256; with --complete, also fail on any file under a folder that the manifest leaves out."
)

_TITLES = {
    ProblemKind.MISMATCH: "Hash mismatch",
    ProblemKind.MISSING: "Listed file missing",
    ProblemKind.UNLISTED: "File not in the manifest",
}


def _fail(message: str) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(2)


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


def hashes_command(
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
    try:
        root = repo_root()
        manifest_path = relative_path(root, manifest)
        entries = load_manifest(root, manifest_path)
        problems = check_entries(root, entries)
        if complete is not None:
            folder = relative_path(root, complete)
            folder = "" if folder == "." else folder
            problems += find_unlisted(list_files(root), folder, manifest_path, entries)
    except CheckError as error:
        _fail(str(error))
    for problem in problems:
        if output_format is OutputFormat.GITHUB:
            typer.echo(_annotation(problem, manifest_path))
        else:
            typer.echo(_message(problem, manifest_path))
    matched = len(entries) - sum(1 for p in problems if p.kind is not ProblemKind.UNLISTED)
    checked = f"{_files(len(entries))} listed, {matched} match"
    if problems:
        typer.echo(f"{_files(len(problems))} failed the hash check ({checked}).")
        raise typer.Exit(1)
    scope = f", no unlisted file under {complete}" if complete is not None else ""
    typer.echo(f"Every file in {manifest_path} matches ({checked}{scope}).")
