"""Judge every dependency's licence against the policy in `.horkos/licenses.toml`.

A package passes when its licence expression is allowed (see `horkos.checks.spdx`). A package
whose licence is missing, cannot be read as an SPDX expression, or is not allowed fails, unless
an exception in the policy names that package and the exact licence string found.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from horkos.checks import spdx
from horkos.checks.license_policy import PackageException, Policy
from horkos.checks.license_sources import NO_LICENSE, Package


@dataclass(frozen=True, slots=True)
class Finding:
    """A package that fails the policy, and why."""

    package: Package
    problem: str


@dataclass(slots=True)
class LicenseReport:
    """The result of judging every package."""

    checked: int = 0
    failures: list[Finding] = field(default_factory=list[Finding])
    excepted: list[tuple[Package, PackageException]] = field(
        default_factory=list[tuple[Package, PackageException]]
    )
    unused: list[PackageException] = field(default_factory=list[PackageException])


def problem(package: Package, policy: Policy) -> str | None:
    """Return why the package fails the policy, ignoring exceptions, or None if it passes."""
    if package.found == NO_LICENSE:
        return "no licence found"
    if package.expression is None:
        return "licence not recognised"
    try:
        node = spdx.resolve(package.expression, policy.aliases)
    except spdx.SpdxError as error:
        return f"licence not recognised: {error}"
    if spdx.is_allowed(node, policy.is_allowed):
        return None
    refused = [
        identifier for identifier in spdx.identifiers(node) if not policy.is_allowed(identifier)
    ]
    return f"licence not allowed: {', '.join(refused)}"


def _exception_for(package: Package, policy: Policy) -> PackageException | None:
    for exception in policy.exceptions:
        if (
            exception.package.casefold() == package.name.casefold()
            and exception.license.strip() == package.found
        ):
            return exception
    return None


def _sort_key(package: Package) -> tuple[str, str, str]:
    return (package.source, package.name.casefold(), package.version)


def judge(packages: Iterable[Package], policy: Policy) -> LicenseReport:
    """Judge every package, sorted by source, name and version.

    An exception that matched no failing package is reported as unused: the package may have
    changed its licence, been removed, or only be installed on another platform.
    """
    report = LicenseReport()
    used: set[PackageException] = set()
    for package in sorted(packages, key=_sort_key):
        report.checked += 1
        reason = problem(package, policy)
        if reason is None:
            continue
        exception = _exception_for(package, policy)
        if exception is None:
            report.failures.append(Finding(package, reason))
        else:
            used.add(exception)
            report.excepted.append((package, exception))
    report.unused = [exception for exception in policy.exceptions if exception not in used]
    return report


def describe(finding: Finding) -> str:
    """One line naming the source, the package, its version, the problem and the licence found."""
    package = finding.package
    return (
        f"{package.source}: {package.name} {package.version}: {finding.problem} "
        f"(licence found: {package.found})"
    )


def summary(report: LicenseReport, sources: Sequence[str]) -> str:
    """The last line of the output."""
    where = f"{report.checked} packages from {', '.join(sources)}"
    if report.failures:
        return f"{len(report.failures)} of {where} fail the licence policy."
    return f"All {where} pass the licence policy ({len(report.excepted)} by exception)."
