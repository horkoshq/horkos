"""The `horkos check licenses` and `horkos check audit` commands.

Exit codes, as for the other checks: 0 when the check passes, 1 when it finds a problem, 2 when it
cannot run (a malformed policy, a command that fails, or a report that cannot be read).
"""

from pathlib import Path
from typing import Annotated, NoReturn

import typer

from horkos.checks import audit, licenses
from horkos.checks.annotations import OutputFormat, error_command
from horkos.checks.files import CheckError, repo_root
from horkos.checks.license_policy import LICENSE_POLICY, Policy, load_policy
from horkos.checks.license_sources import DEFAULT_TIMEOUT_SECONDS, Package, collect

LICENSE_TITLE = "Dependency licence"
ADVISORY_TITLE = "Vulnerable dependency"

_FORMAT_HELP = (
    "text: one line per problem. github: one GitHub Actions error annotation per problem, which "
    "shows on the workflow run."
)


def _fail(message: str) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(2)


def _echo(text: str) -> None:
    """Print one line. Package names and licence strings come from the dependencies, so a line
    break in one is replaced: no text can start a line of its own, where the GitHub Actions
    runner would read it as a workflow command."""
    typer.echo(text.replace("\r", " ").replace("\n", " "))


def _emit(output_format: OutputFormat, title: str, line: str) -> None:
    if output_format is OutputFormat.GITHUB:
        typer.echo(error_command({"title": title}, line))
    else:
        _echo(line)


def _selected(policy: Policy, names: list[str] | None) -> list[str]:
    known = [source.name for source in policy.sources]
    for name in names or ():
        if name not in known:
            _fail(f"no source named {name!r} in {LICENSE_POLICY.as_posix()}: {', '.join(known)}")
    return [name for name in known if not names or name in names]


LICENSES_HELP = (
    f"Fail if any dependency's licence is missing, unrecognised or not allowed by "
    f"{LICENSE_POLICY.as_posix()}. Runs each source's command, which may need the network."
)


def licenses_command(
    sources: Annotated[
        list[str] | None,
        typer.Option(
            "--source",
            help="Check only this source, by its name in the policy. Repeat for several. "
            "Default: every source.",
            show_default=False,
        ),
    ] = None,
    output_format: Annotated[
        OutputFormat, typer.Option("--format", help=_FORMAT_HELP)
    ] = OutputFormat.TEXT,
    timeout: Annotated[
        float, typer.Option(help="Seconds each source's command may run.", min=1)
    ] = DEFAULT_TIMEOUT_SECONDS,
) -> None:
    try:
        root = repo_root()
        policy = load_policy(root)
        names = _selected(policy, sources)
        packages: list[Package] = []
        for source in policy.sources:
            if source.name in names:
                packages.extend(collect(root, source, policy.aliases, timeout))
    except CheckError as error:
        _fail(str(error))
    report = licenses.judge(packages, policy)
    for package, exception in report.excepted:
        _echo(
            f"exception: {package.source}: {package.name} {package.version} "
            f"(licence found: {package.found}): {exception.reason}"
        )
    # With --source, an exception for a package in another source is expected to match nothing.
    for exception in report.unused if not sources else ():
        _echo(
            f"warning: the exception for {exception.package} ({exception.license}) matched no "
            f"failing package"
        )
    for finding in report.failures:
        _emit(output_format, LICENSE_TITLE, licenses.describe(finding))
    _echo(licenses.summary(report, names))
    if report.failures:
        _echo(
            f"Fix: replace the dependency, add an alias if the licence string means an allowed "
            f"licence, or add an exception with its reason to {LICENSE_POLICY.as_posix()}."
        )
        raise typer.Exit(1)


AUDIT_HELP = (
    "Read the JSON reports of pip-audit and pnpm audit. Fail on any advisory that has a fixed "
    "version; report the advisories with no fix yet without failing."
)


def audit_command(
    pip_audit: Annotated[
        Path | None,
        typer.Option(
            "--pip-audit", help="A report from pip-audit --format json.", show_default=False
        ),
    ] = None,
    pnpm_audit: Annotated[
        Path | None,
        typer.Option("--pnpm-audit", help="A report from pnpm audit --json.", show_default=False),
    ] = None,
    output_format: Annotated[
        OutputFormat, typer.Option("--format", help=_FORMAT_HELP)
    ] = OutputFormat.TEXT,
) -> None:
    if pip_audit is None and pnpm_audit is None:
        _fail("give at least one of --pip-audit and --pnpm-audit")
    report = audit.AuditReport()
    try:
        if pip_audit is not None:
            audit.add_pip_audit(report, audit.read_report(pip_audit))
        if pnpm_audit is not None:
            audit.add_pnpm_audit(report, audit.read_report(pnpm_audit))
    except CheckError as error:
        _fail(str(error))
    for advisory in report.no_fix:
        _echo(f"no fix yet, not failing: {audit.describe(advisory)}")
    if report.left_out:
        _echo(f"{report.left_out} web advisories are below the audit level and not shown.")
    for line in report.not_audited:
        _emit(output_format, ADVISORY_TITLE, f"not audited: {line}")
    for advisory in report.to_fix:
        _emit(output_format, ADVISORY_TITLE, audit.describe(advisory))
    failed = len(report.to_fix) + len(report.not_audited)
    _echo(
        f"{len(report.to_fix)} advisories with a fix, {len(report.no_fix)} with no fix yet, "
        f"{len(report.not_audited)} packages not audited."
    )
    if failed:
        raise typer.Exit(1)
