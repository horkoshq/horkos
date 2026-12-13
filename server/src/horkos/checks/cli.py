"""The `horkos check` commands.

Exit codes, from `horkos.output.ExitCode`, the same for every check:

- 0: the check passed.
- 1: the check found a problem, or the environment stopped it: not in a git repository, git or
  another tool missing, a command that failed or timed out.
- 2: a usage error: an unknown option, or a path outside the repository.
- 3: a config, policy or manifest file is missing or malformed, such as `.horkos/generated.txt`.

Errors print `error:` and `fix:` lines on standard error. `--format github` prints exactly what it
printed before this kit, because CI reads it. The dependency checks are in
`horkos.checks.security_cli`, and the hash check in `horkos.checks.hashes_cli`.
"""

from collections.abc import Sequence
from dataclasses import replace
from typing import Annotated

import typer

from horkos.checks.annotations import OutputFormat, violation_annotation
from horkos.checks.commit_title_cli import COMMIT_TITLE_HELP, commit_title_command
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
from horkos.checks.lines import MAX_LINES, Violation, find_violations
from horkos.checks.security_cli import (
    AUDIT_HELP,
    LICENSES_HELP,
    audit_command,
    licenses_command,
    refuse_json_with_github,
)
from horkos.checks.terms_cli import TERMS_HELP, terms_command
from horkos.output import CHECKS, Console, Item, ToneName, command, new_app, tone_item

check_app = new_app(
    "check",
    f"Check that every hand-written file is {MAX_LINES} lines or fewer, that every file "
    f"exempt as generated is really written by its listed command, that dependencies "
    f"have allowed licences and no fixable known vulnerability, that exported files match "
    f"their SHA-256 manifest, that no private term is about to leave this machine, and that "
    f"commit and PR titles follow the commit rules.",
    no_args_is_help=True,
)

LINES_FIX = (
    "split each file along a responsibility boundary. Only files listed in "
    f"{GENERATED_LIST.as_posix()} with the command that writes them are exempt."
)
GENERATED_FIX = (
    f"commit what each command writes, or correct its entry in {GENERATED_LIST.as_posix()}, "
    "then run the check again."
)


def _files(count: int) -> str:
    return f"{count} file" if count == 1 else f"{count} files"


def _violation_item(violation: Violation) -> Item:
    return tone_item(
        ToneName.DANGER,
        violation.path,
        title=f"{violation.lines} lines (limit {MAX_LINES})",
        path=violation.path,
        lines=violation.lines,
        limit=MAX_LINES,
    )


@command(
    check_app,
    "lines",
    help=(
        f"Fail if any hand-written file is over {MAX_LINES} lines; only files listed in "
        f"{GENERATED_LIST.as_posix()} with the command that writes them are exempt."
    ),
    group=CHECKS,
    description="Find hand-written files over the line limit",
)
def lines_command(
    out: Console,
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
    refuse_json_with_github(out, output_format)
    try:
        root = repo_root()
        entries = load_entries(root)
        files = list_files(root, paths or ())
        violations = find_violations(root, files, lambda path: is_exempt(path, entries))
    except CheckError as error:
        out.fail(str(error), error.fix, error.exit_code, error_code=error.code)
    exempt = sum(1 for path in files if is_exempt(path, entries))
    checked = f"{_files(len(files))} checked, {exempt} exempt as generated"
    failed = f"{_files(len(violations))} over the {MAX_LINES}-line limit ({checked})."
    passed = f"No file over the {MAX_LINES}-line limit ({checked})."
    if output_format is OutputFormat.GITHUB:
        for violation in violations:
            out.emit(violation_annotation(violation))
        out.emit(failed if violations else passed)
        if violations:
            raise typer.Exit(1)
        return
    out.items([_violation_item(violation) for violation in violations])
    out.finish(ok=not violations, summary=failed if violations else passed, fix=LINES_FIX)


def _entry_item(result: EntryResult) -> Item:
    entry = result.entry
    data = {"glob": entry.glob, "command": entry.command, "line": entry.line}
    if result.problem is None:
        return tone_item(ToneName.GO, entry.glob, title=entry.command, **data)
    details = [f"line {entry.line} of {GENERATED_LIST.as_posix()}: {result.problem}"]
    details += [f"changed: {path}" for path in result.changed]
    details += [f"new file: {path}" for path in result.new]
    if result.output:
        details.append("command output (last lines):")
        details += [f"  {line}" for line in result.output.splitlines()]
    item = tone_item(
        ToneName.DANGER,
        entry.glob,
        title=entry.command,
        problem=result.problem,
        changed=list(result.changed),
        new=list(result.new),
        output=result.output,
        **data,
    )
    return replace(item, details=tuple(details))


def _generated_fixes(results: Sequence[EntryResult]) -> list[str]:
    changed = sorted({path for result in results for path in result.changed})
    new = sorted({path for result in results for path in result.new})
    fixes: list[str] = []
    if changed:
        fixes.append(
            f"nothing was reverted. Restore the changed files: git restore -- {' '.join(changed)}"
        )
    if new:
        fixes.append(f"nothing was reverted. Delete the new files: {' '.join(new)}")
    return [*fixes, GENERATED_FIX]


@command(
    check_app,
    "generated",
    help=(
        f"Rerun each command in {GENERATED_LIST.as_posix()}, which may change the working tree, "
        f"and fail if its files differ from what is committed, so no hand-written file can hide "
        f"on that list."
    ),
    group=CHECKS,
    description="Rerun the commands that write generated files",
)
def generated_command(
    out: Console,
    timeout: Annotated[
        float,
        typer.Option(help="Seconds each command may run before it is stopped.", min=1),
    ] = DEFAULT_TIMEOUT_SECONDS,
) -> None:
    out.item(
        tone_item(
            ToneName.ATTENTION,
            title=f"This reruns every command in {GENERATED_LIST.as_posix()} and may change the "
            "working tree.",
        ),
        err=True,
    )
    try:
        root = repo_root()
        entries = load_entries(root)
        results = check_entries(root, entries, timeout) if entries else []
    except CheckError as error:
        out.fail(str(error), error.fix, error.exit_code, error_code=error.code)
    if not entries:
        out.finish(ok=True, summary=f"No entries in {GENERATED_LIST.as_posix()}.")
        return
    out.items([_entry_item(result) for result in results])
    failed = sum(1 for result in results if result.problem is not None)
    summary = f"{len(results) - failed} of {len(results)} entries ok, {failed} failed."
    out.finish(ok=not failed, summary=summary, fix=_generated_fixes(results))


command(
    check_app,
    "licenses",
    help=LICENSES_HELP,
    group=CHECKS,
    description=("Check dependency licences against the policy"),
)(licenses_command)
command(
    check_app,
    "audit",
    help=AUDIT_HELP,
    group=CHECKS,
    description=("Find dependencies with a fixable vulnerability"),
)(audit_command)
command(
    check_app,
    "hashes",
    help=HASHES_HELP,
    group=CHECKS,
    description=("Prove exported files match their SHA-256 manifest"),
)(hashes_command)
command(
    check_app,
    "terms",
    help=TERMS_HELP,
    group=CHECKS,
    description="Find private terms before they leave this machine",
)(terms_command)
command(
    check_app,
    "commit-title",
    help=COMMIT_TITLE_HELP,
    group=CHECKS,
    description="Check a commit or PR title against the commit rules",
)(commit_title_command)
