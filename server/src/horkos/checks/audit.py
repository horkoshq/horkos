"""Sort the advisories that pip-audit and `pnpm audit` report into those to fix and the rest.

The tools run in the `deps-audit` recipe of the justfile, which writes their JSON reports to files.
This module reads those reports:

- pip-audit `--format json`: `dependencies`, each with `name`, `version` and `vulns`, and each
  vulnerability with `id`, `aliases` and `fix_versions`. A dependency pip-audit could not audit
  has a `skip_reason` instead.
- `pnpm audit --json`: `advisories`, keyed by id, each with `module_name`, `severity`, `title`,
  `github_advisory_id`, `patched_versions` and `findings`, one per installed version. A
  `patched_versions` of `<0.0.0` means no version is fixed. The severity filter is pnpm's own
  `--audit-level`, so `metadata.vulnerabilities` counts advisories the report leaves out.

An advisory with a fixed version fails the check. One with no fix yet is reported, not failed.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from horkos.checks.files import CheckError

# npm's way of saying that no version is patched.
_NO_PATCHED_VERSION = "<0.0.0"


class AuditReportError(CheckError):
    """An audit report is missing, is not JSON, or is not in the expected shape.

    The reports are written by pip-audit and pnpm audit, so this is the environment's problem: it
    exits 1, not 3.
    """

    code = "check.tool-failed"

    fix = "run the audit tools again so that each writes its JSON report, or run just deps-audit."


@dataclass(frozen=True, slots=True)
class Advisory:
    """One known vulnerability in one installed version of a package."""

    ecosystem: str
    package: str
    version: str
    id: str
    title: str
    fixed_in: str | None


@dataclass(slots=True)
class AuditReport:
    """The advisories found, and the packages that could not be audited."""

    advisories: list[Advisory] = field(default_factory=list[Advisory])
    not_audited: list[str] = field(default_factory=list[str])
    left_out: int = 0

    @property
    def to_fix(self) -> list[Advisory]:
        return [advisory for advisory in self.advisories if advisory.fixed_in is not None]

    @property
    def no_fix(self) -> list[Advisory]:
        return [advisory for advisory in self.advisories if advisory.fixed_in is None]


def _object(value: object, what: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise AuditReportError(f"expected {what} to be a JSON object")
    return cast(dict[str, object], value)


def _array(value: object, what: str) -> list[object]:
    if not isinstance(value, list):
        raise AuditReportError(f"expected {what} to be a JSON array")
    return cast(list[object], value)


def _text(value: object, what: str) -> str:
    if not isinstance(value, str):
        raise AuditReportError(f"expected {what} to be a string")
    return value


def _number(value: object, what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise AuditReportError(f"expected {what} to be a whole number")
    return value


def read_report(path: Path) -> object:
    """Read a JSON report written by an audit tool."""
    try:
        return json.loads(path.read_bytes())
    except OSError as error:
        raise AuditReportError(f"cannot read {path}: {error.strerror}") from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise AuditReportError(f"{path} is not valid JSON: {error}") from error


def add_pip_audit(report: AuditReport, data: object) -> None:
    """Add the advisories in a pip-audit JSON report."""
    document = _object(data, "the pip-audit report")
    for entry in _array(document.get("dependencies"), "dependencies"):
        item = _object(entry, "a dependency")
        name = _text(item.get("name"), "a dependency name")
        if "skip_reason" in item:
            reason = _text(item["skip_reason"], f"the skip reason of {name}")
            report.not_audited.append(f"python: {name}: {reason}")
            continue
        version = _text(item.get("version"), f"the version of {name}")
        for vulnerability in _array(item.get("vulns"), f"the vulnerabilities of {name}"):
            vuln = _object(vulnerability, f"a vulnerability of {name}")
            identifier = _text(vuln.get("id"), f"a vulnerability id of {name}")
            aliases = [
                _text(alias, "an alias") for alias in _array(vuln.get("aliases", []), "aliases")
            ]
            fixes = [
                _text(fix, "a fix version")
                for fix in _array(vuln.get("fix_versions"), "fix_versions")
            ]
            title = identifier if not aliases else f"{identifier} ({', '.join(aliases)})"
            fixed_in = ", ".join(fixes) if fixes else None
            report.advisories.append(Advisory("python", name, version, identifier, title, fixed_in))


def add_pnpm_audit(report: AuditReport, data: object) -> None:
    """Add the advisories in a `pnpm audit --json` report, one per installed version."""
    document = _object(data, "the pnpm audit report")
    advisories = _object(document.get("advisories"), "advisories")
    metadata = _object(document.get("metadata"), "metadata")
    counts = _object(metadata.get("vulnerabilities"), "metadata.vulnerabilities")
    total = sum(_number(count, f"the count of {level}") for level, count in counts.items())
    found = 0
    for key, value in advisories.items():
        found += 1
        advisory = _object(value, f"advisory {key}")
        name = _text(advisory.get("module_name"), f"the package of advisory {key}")
        severity = _text(advisory.get("severity"), f"the severity of advisory {key}")
        identifier = _text(advisory.get("github_advisory_id", key), f"the id of advisory {key}")
        title = f"{identifier} ({severity}): {_text(advisory.get('title', ''), 'a title')}"
        patched = _text(advisory.get("patched_versions", ""), f"the fix of advisory {key}").strip()
        fixed_in = None if patched in ("", _NO_PATCHED_VERSION) else patched
        for entry in _array(advisory.get("findings"), f"the findings of advisory {key}"):
            version = _text(_object(entry, "a finding").get("version"), "a finding's version")
            report.advisories.append(Advisory("web", name, version, identifier, title, fixed_in))
    report.left_out += max(total - found, 0)


def describe(advisory: Advisory) -> str:
    """One line naming the ecosystem, the package, its version, the advisory and the fix."""
    fix = f"fixed in {advisory.fixed_in}" if advisory.fixed_in else "no fix yet"
    return f"{advisory.ecosystem}: {advisory.package} {advisory.version}: {advisory.title}: {fix}"
