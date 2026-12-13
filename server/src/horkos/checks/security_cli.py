"""The `horkos check licenses` and `horkos check audit` commands.

Exit codes, as for the other checks (see `horkos.checks.cli`): 0 when the check passes; 1 when it
finds a problem, or when a source's command or an audit report fails it; 2 for a usage error, such
as an unknown `--source` or no report given; 3 when `.horkos/licenses.toml` is missing or malformed.

`--format github` prints exactly what it printed before the output kit, because CI reads it.
"""

from dataclasses import replace
from pathlib import Path
from typing import Annotated

import typer

from horkos.checks import audit, licenses
from horkos.checks.annotations import OutputFormat, error_command
from horkos.checks.files import CheckError, UsageError, repo_root
from horkos.checks.license_policy import LICENSE_POLICY, Policy, load_policy
from horkos.checks.license_sources import DEFAULT_TIMEOUT_SECONDS, Package, collect
from horkos.output import Console, ExitCode, Item, ToneName, tone_item

LICENSE_TITLE = "Dependency licence"
ADVISORY_TITLE = "Vulnerable dependency"

LICENSES_FIX = (
    f"replace the dependency, add an alias if the licence string means an allowed licence, or add "
    f"an exception with its reason to {LICENSE_POLICY.as_posix()}."
)
AUDIT_FIX = "upgrade each package to a version with the fix, then run the check again."

_FORMAT_HELP = (
    "text: one line per problem. github: one GitHub Actions error annotation per problem, which "
    "shows on the workflow run."
)


def refuse_json_with_github(out: Console, output_format: OutputFormat) -> None:
    """Exit with a usage error when both `--json` and `--format github` are given."""
    if out.json_mode and output_format is OutputFormat.GITHUB:
        out.fail(
            "--json and --format github can't be used together.",
            "give one of them.",
            ExitCode.USAGE,
            error_code="check.bad-argument",
        )


def _github_line(out: Console, text: str) -> None:
    """One line of `--format github` output. Package names and licence strings come from the
    dependencies, so a line break in one is replaced: no text can start a line of its own, where
    the GitHub Actions runner would read it as a workflow command."""
    out.emit(text.replace("\r", " ").replace("\n", " "))


def _selected(policy: Policy, names: list[str] | None) -> list[str]:
    known = [source.name for source in policy.sources]
    for name in names or ():
        if name not in known:
            raise UsageError(
                f"no source named {name!r} in {LICENSE_POLICY.as_posix()}",
                f"give one of: {', '.join(known)}.",
            )
    return [name for name in known if not names or name in names]


LICENSES_HELP = (
    f"Fail if any dependency's licence is missing, unrecognised or not allowed by "
    f"{LICENSE_POLICY.as_posix()}. Runs each source's command, which may need the network."
)


def _licenses_github(out: Console, report: licenses.LicenseReport, names: list[str]) -> None:
    for package, exception in report.excepted:
        _github_line(
            out,
            f"exception: {package.source}: {package.name} {package.version} "
            f"(licence found: {package.found}): {exception.reason}",
        )
    for exception in report.unused:
        _github_line(
            out,
            f"warning: the exception for {exception.package} ({exception.license}) matched no "
            f"failing package",
        )
    for finding in report.failures:
        out.emit(error_command({"title": LICENSE_TITLE}, licenses.describe(finding)))
    _github_line(out, licenses.summary(report, names))
    if report.failures:
        _github_line(out, f"Fix: {LICENSES_FIX}")
        raise typer.Exit(1)


def licenses_command(
    out: Console,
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
    refuse_json_with_github(out, output_format)
    try:
        root = repo_root()
        policy = load_policy(root)
        names = _selected(policy, sources)
        packages: list[Package] = []
        for source in policy.sources:
            if source.name in names:
                packages.extend(collect(root, source, policy.aliases, timeout))
    except CheckError as error:
        out.fail(str(error), error.fix, error.exit_code, error_code=error.code)
    report = licenses.judge(packages, policy)
    # With --source, an exception for a package in another source is expected to match nothing.
    if sources:
        report = replace(report, unused=[])
    if output_format is OutputFormat.GITHUB:
        _licenses_github(out, report, names)
        return
    out.items(
        [
            tone_item(
                ToneName.NEUTRAL,
                title=f"{package.source}: {package.name} {package.version} passes by exception "
                f"(licence found: {package.found}): {exception.reason}",
                source=package.source,
                package=package.name,
                version=package.version,
                license=package.found,
                exception=exception.reason,
            )
            for package, exception in report.excepted
        ]
    )
    out.items(
        [
            tone_item(
                ToneName.ATTENTION,
                title=f"The exception for {exception.package} ({exception.license}) matched no "
                f"failing package.",
                package=exception.package,
                license=exception.license,
                unused_exception=True,
            )
            for exception in report.unused
        ]
    )
    out.items([_finding_item(finding) for finding in report.failures])
    out.finish(ok=not report.failures, summary=licenses.summary(report, names), fix=LICENSES_FIX)


def _finding_item(finding: licenses.Finding) -> Item:
    package = finding.package
    return tone_item(
        ToneName.DANGER,
        title=licenses.describe(finding),
        source=package.source,
        package=package.name,
        version=package.version,
        license=package.found,
        problem=finding.problem,
    )


AUDIT_HELP = (
    "Read the JSON reports of pip-audit and pnpm audit. Fail on any advisory that has a fixed "
    "version; report the advisories with no fix yet without failing."
)


def _advisory_item(advisory: audit.Advisory, name: ToneName, suffix: str = "") -> Item:
    return tone_item(
        name,
        title=audit.describe(advisory) + suffix,
        ecosystem=advisory.ecosystem,
        package=advisory.package,
        version=advisory.version,
        id=advisory.id,
        advisory=advisory.title,
        fixed_in=advisory.fixed_in,
    )


def _audit_github(out: Console, report: audit.AuditReport) -> None:
    for advisory in report.no_fix:
        _github_line(out, f"no fix yet, not failing: {audit.describe(advisory)}")
    if report.left_out:
        _github_line(
            out, f"{report.left_out} web advisories are below the audit level and not shown."
        )
    for line in report.not_audited:
        out.emit(error_command({"title": ADVISORY_TITLE}, f"not audited: {line}"))
    for advisory in report.to_fix:
        out.emit(error_command({"title": ADVISORY_TITLE}, audit.describe(advisory)))
    _github_line(out, _audit_summary(report))
    if report.to_fix or report.not_audited:
        raise typer.Exit(1)


def _audit_summary(report: audit.AuditReport) -> str:
    return (
        f"{len(report.to_fix)} advisories with a fix, {len(report.no_fix)} with no fix yet, "
        f"{len(report.not_audited)} packages not audited."
    )


def audit_command(
    out: Console,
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
    refuse_json_with_github(out, output_format)
    if pip_audit is None and pnpm_audit is None:
        out.fail(
            "no audit report given.",
            "give --pip-audit, --pnpm-audit or both, each with a JSON report.",
            ExitCode.USAGE,
            error_code="check.bad-argument",
        )
    report = audit.AuditReport()
    try:
        if pip_audit is not None:
            audit.add_pip_audit(report, audit.read_report(pip_audit))
        if pnpm_audit is not None:
            audit.add_pnpm_audit(report, audit.read_report(pnpm_audit))
    except CheckError as error:
        out.fail(str(error), error.fix, error.exit_code, error_code=error.code)
    if output_format is OutputFormat.GITHUB:
        _audit_github(out, report)
        return
    out.items(
        [
            _advisory_item(advisory, ToneName.ATTENTION, ", not failing")
            for advisory in report.no_fix
        ]
    )
    if report.left_out:
        note = f"{report.left_out} web advisories are below the audit level and not shown."
        out.item(tone_item(ToneName.NEUTRAL, title=note, left_out=report.left_out))
    out.items(
        [
            tone_item(ToneName.DANGER, title=f"not audited: {line}", not_audited=line)
            for line in report.not_audited
        ]
    )
    out.items([_advisory_item(advisory, ToneName.DANGER) for advisory in report.to_fix])
    failed = bool(report.to_fix or report.not_audited)
    out.finish(ok=not failed, summary=_audit_summary(report), fix=AUDIT_FIX)
