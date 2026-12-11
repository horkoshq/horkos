"""The `horkos check` commands.

Exit codes: 0 when the check passes, 1 when it finds a problem, 2 when it cannot run (not in a git
repository, or a malformed `.horkos/generated.txt`). The dependency checks are in
`horkos.checks.security_cli`.
"""

from collections.abc import Sequence
from typing import Annotated, NoReturn

import typer

from horkos.checks.annotations import OutputFormat, violation_annotation
from horkos.checks.files import CheckError, list_files, repo_root
from horkos.checks.generated import (
    DEFAULT_TIMEOUT_SECONDS,
    GENERATED_LIST,
    EntryResult,
    check_entries,
    is_exempt,
    load_entries,
)
from horkos.checks.hashes_cli import HASHES_HELP, hashes_command
from horkos.checks.lines import MAX_LINES, find_violations
from horkos.checks.security_cli import AUDIT_HELP, LICENSES_HELP, audit_command, licenses_command

check_app = typer.Typer(
    name="check",
    help=(
        f"Check that every hand-written file is {MAX_LINES} lines or fewer, that every file "
        f"exempt as generated is really written by its listed command, that dependencies "
        f"have allowed licences and no fixable known vulnerability, and that exported files match "
        f"their SHA-256 manifest."
    ),
    no_args_is_help=True,
)


def _fail(message: str) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(2)


def _files(count: int) -> str:
    return f"{count} file" if count == 1 else f"{count} files"


@check_app.command(
    "lines",
    help=(
        f"Fail if any hand-written file is over {MAX_LINES} lines; only files listed in "
        f"{GENERATED_LIST.as_posix()} with the command that writes them are exempt."
    ),
)
def lines_command(
    paths: Annotated[
        list[str] | None,
        typer.Argument(
            help="Files to check, relative to the repository root. Default: every file that is "
            "tracked or untracked and not ignored.",
            show_default=False,
        ),
    ] = None,
    output_format: Annotated[
        OutputFormat,
        typer.Option(
            "--format",
            help="text: one line per file over the limit. github: one GitHub Actions error "
            "annotation per file, which shows inline on the pull request.",
        ),
    ] = OutputFormat.TEXT,
) -> None:
    try:
        root = repo_root()
        entries = load_entries(root)
        files = list_files(root, paths or ())
    except CheckError as error:
        _fail(str(error))
    exempt = sum(1 for path in files if is_exempt(path, entries))
    violations = find_violations(root, files, lambda path: is_exempt(path, entries))
    for violation in violations:
        if output_format is OutputFormat.GITHUB:
            typer.echo(violation_annotation(violation))
        else:
            typer.echo(f"{violation.path}: {violation.lines} lines (limit {MAX_LINES})")
    checked = f"{_files(len(files))} checked, {exempt} exempt as generated"
    if violations:
        typer.echo(f"{_files(len(violations))} over the {MAX_LINES}-line limit ({checked}).")
        raise typer.Exit(1)
    typer.echo(f"No file over the {MAX_LINES}-line limit ({checked}).")


def _report(result: EntryResult) -> None:
    entry = result.entry
    label = "ok" if result.problem is None else "FAILED"
    typer.echo(f"{label}: {entry.glob} | {entry.command}")
    if result.problem is None:
        return
    typer.echo(f"  line {entry.line} of {GENERATED_LIST.as_posix()}: {result.problem}")
    for path in result.changed:
        typer.echo(f"  changed: {path}")
    for path in result.new:
        typer.echo(f"  new file: {path}")
    if result.output:
        typer.echo("  command output (last lines):")
        for line in result.output.splitlines():
            typer.echo(f"    {line}")


def _restore_hint(results: Sequence[EntryResult]) -> None:
    changed = sorted({path for result in results for path in result.changed})
    new = sorted({path for result in results for path in result.new})
    if not changed and not new:
        return
    typer.echo("The working tree was changed. Nothing was reverted. To restore it:")
    if changed:
        typer.echo(f"  git restore -- {' '.join(changed)}")
    if new:
        typer.echo(f"  then delete the new files: {' '.join(new)}")


@check_app.command(
    "generated",
    help=(
        f"Rerun each command in {GENERATED_LIST.as_posix()}, which may change the working tree, "
        f"and fail if its files differ from what is committed, so no hand-written file can hide "
        f"on that list."
    ),
)
def generated_command(
    timeout: Annotated[
        float,
        typer.Option(help="Seconds each command may run before it is stopped.", min=1),
    ] = DEFAULT_TIMEOUT_SECONDS,
) -> None:
    typer.echo(
        f"warning: this reruns every command in {GENERATED_LIST.as_posix()} and may change "
        f"the working tree.",
        err=True,
    )
    try:
        root = repo_root()
        entries = load_entries(root)
        if not entries:
            typer.echo(f"No entries in {GENERATED_LIST.as_posix()}.")
            return
        results = check_entries(root, entries, timeout)
    except CheckError as error:
        _fail(str(error))
    for result in results:
        _report(result)
    failed = sum(1 for result in results if result.problem is not None)
    typer.echo(f"{len(results) - failed} of {len(results)} entries ok, {failed} failed.")
    _restore_hint(results)
    if failed:
        raise typer.Exit(1)


check_app.command("licenses", help=LICENSES_HELP)(licenses_command)
check_app.command("audit", help=AUDIT_HELP)(audit_command)
check_app.command("hashes", help=HASHES_HELP)(hashes_command)
