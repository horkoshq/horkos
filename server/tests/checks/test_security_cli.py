from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from typer.testing import CliRunner

from horkos.checks import audit
from horkos.cli import app

if TYPE_CHECKING:
    from conftest import Repo

runner = CliRunner()
FIXTURES = Path(__file__).parent / "fixtures"


def horkos(*args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["check", *args])
    return result.exit_code, result.stdout, result.stderr


def err_lines(*args: str) -> list[str]:
    return horkos(*args)[2].splitlines()


def printer(path: Path) -> str:
    """A TOML array: a command that prints a file, the same way on every platform."""
    script = "import sys; sys.stdout.write(open(sys.argv[1], encoding='utf-8').read())"
    return json.dumps([sys.executable, "-c", script, str(path)])


def write_policy(repo: Repo, allow: list[str], extra: str = "") -> None:
    pnpm = FIXTURES / "licenses" / "pnpm-licenses.json"
    cargo = FIXTURES / "licenses" / "cargo-metadata.json"
    repo.write(
        ".horkos/licenses.toml",
        f"""allow = {json.dumps(allow)}
{extra}
[[sources]]
name = "web"
format = "pnpm-licenses-json"
command = {printer(pnpm)}

[[sources]]
name = "desktop"
format = "cargo-metadata"
command = {printer(cargo)}
""",
    )


ALL_ALLOWED = ["MIT", "Apache-2.0", "MPL-2.0", "BlueOak-1.0.0"]
X = "\u2717"
LICENSES_FIX = (
    "replace the dependency, add an alias if the licence string means an allowed licence, or add "
    "an exception with its reason to .horkos/licenses.toml."
)


def test_licenses_passes(repo: Repo) -> None:
    write_policy(repo, ALL_ALLOWED)
    code, out, _ = horkos("licenses")
    assert code == 0
    assert out == "All 11 packages from web, desktop pass the licence policy (0 by exception).\n"


def test_licenses_fails_naming_package_version_source_and_licence(repo: Repo) -> None:
    write_policy(repo, ["MIT", "Apache-2.0"])
    code, out, err = horkos("licenses")
    assert code == 1
    assert out.splitlines() == [
        f"{X} desktop: cssparser 0.38.0: licence not allowed: MPL-2.0 (licence found: MPL-2.0)",
        f"{X} web: lightningcss 1.33.0: licence not allowed: MPL-2.0 (licence found: MPL-2.0)",
        f"{X} web: lru-cache 11.6.0: licence not allowed: BlueOak-1.0.0 "
        "(licence found: BlueOak-1.0.0)",
    ]
    assert err.splitlines() == [
        "error: 3 of 11 packages from web, desktop fail the licence policy.",
        f"fix: {LICENSES_FIX}",
    ]


def test_licenses_format_github_prints_one_annotation_per_failure(repo: Repo) -> None:
    write_policy(repo, ["MIT", "Apache-2.0", "MPL-2.0"])
    code, out, _ = horkos("licenses", "--format", "github")
    assert code == 1
    assert out.splitlines()[0] == (
        "::error title=Dependency licence::web: lru-cache 11.6.0: licence not allowed: "
        "BlueOak-1.0.0 (licence found: BlueOak-1.0.0)"
    )


def test_licenses_prints_exceptions_and_warns_of_unused_ones(repo: Repo) -> None:
    exceptions = """
[[exceptions]]
package = "lru-cache"
license = "BlueOak-1.0.0"
reason = "Permissive, like MIT."

[[exceptions]]
package = "gone"
license = "BSD"
reason = "Removed since."
"""
    write_policy(repo, ["MIT", "Apache-2.0", "MPL-2.0"], exceptions)
    code, out, _ = horkos("licenses")
    assert code == 0
    assert out.splitlines() == [
        "\u00b7 web: lru-cache 11.6.0 passes by exception (licence found: BlueOak-1.0.0): "
        "Permissive, like MIT.",
        "! The exception for gone (BSD) matched no failing package.",
        "",
        "All 11 packages from web, desktop pass the licence policy (1 by exception).",
    ]
    # The GitHub format prints the lines it printed before the output kit, byte for byte.
    code, out, _ = horkos("licenses", "--format", "github")
    assert code == 0
    assert out.splitlines() == [
        "exception: web: lru-cache 11.6.0 (licence found: BlueOak-1.0.0): Permissive, like MIT.",
        "warning: the exception for gone (BSD) matched no failing package",
        "All 11 packages from web, desktop pass the licence policy (1 by exception).",
    ]
    code, out, _ = horkos("licenses", "--json")
    assert [item["tone"] for item in json.loads(out)["items"]] == ["neutral", "attention"]


def test_licenses_source_option_checks_only_that_source(repo: Repo) -> None:
    exception = '[[exceptions]]\npackage = "gone"\nlicense = "BSD"\nreason = "r"\n'
    write_policy(repo, ["MIT", "Apache-2.0"], exception)
    code, out, err = horkos("licenses", "--source", "web")
    assert code == 1
    assert "2 of 6 packages from web fail" in err
    assert "matched no failing package" not in out


def test_licenses_rejects_an_unknown_source(repo: Repo) -> None:
    write_policy(repo, ALL_ALLOWED)
    code, _, err = horkos("licenses", "--source", "rust")
    assert code == 2
    assert err == (
        "error: no source named 'rust' in .horkos/licenses.toml\nfix: give one of: web, desktop.\n"
        + "code: check.bad-argument\n"
    )


def test_licenses_cannot_run_without_a_policy(repo: Repo) -> None:
    code, _, err = horkos("licenses")
    assert code == 3
    assert err == (
        "error: .horkos/licenses.toml does not exist\n"
        "fix: correct .horkos/licenses.toml: the comments in it describe each key.\n"
        + "code: check.bad-config\n"
    )


def test_licenses_cannot_run_when_a_command_fails(repo: Repo) -> None:
    write_policy(repo, ALL_ALLOWED)
    policy = repo.root / ".horkos" / "licenses.toml"
    text = policy.read_text(encoding="utf-8")
    policy.write_text(text.replace(json.dumps(sys.executable), '"no-such-program-here"', 1))
    code, _, err = horkos("licenses")
    assert code == 1
    assert err.splitlines() == [
        "error: no-such-program-here is not installed or not on PATH",
        "fix: install no-such-program-here, or run just setup, then run the check again.",
        "code: check.tool-failed",
    ]


def test_licenses_keeps_a_crafted_name_on_one_line(repo: Repo, tmp_path: Path) -> None:
    crafted = {"GPL-3.0-only": [{"name": "x\n::warning::y", "versions": ["1.0.0"]}]}
    inventory = tmp_path / "crafted.json"
    inventory.write_text(json.dumps(crafted), encoding="utf-8")
    repo.write(
        ".horkos/licenses.toml",
        f'allow = ["MIT"]\n[[sources]]\nname = "web"\nformat = "pnpm-licenses-json"\n'
        f"command = {printer(inventory)}\n",
    )
    code, out, _ = horkos("licenses")
    assert code == 1
    assert out.splitlines()[0] == (
        f"{X} web: x::warning::y 1.0.0: licence not allowed: GPL-3.0-only "
        "(licence found: GPL-3.0-only)"
    )
    code, out, _ = horkos("licenses", "--format", "github")
    assert out.splitlines()[0].startswith("::error title=Dependency licence::web: x%0A::warning::y")


def write_report(tmp_path: Path, name: str, data: Any) -> str:
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_audit_fails_on_the_recorded_fixable_advisories() -> None:
    code, out, _ = horkos(
        "audit",
        "--pip-audit",
        str(FIXTURES / "pip-audit.json"),
        "--pnpm-audit",
        str(FIXTURES / "pnpm-audit.json"),
    )
    assert code == 1
    lines = out.splitlines()
    assert lines[0] == "\u00b7 5 web advisories are below the audit level and not shown."
    assert lines[1] == (
        f"{X} python: requests 2.19.0: PYSEC-2018-28 (CVE-2018-18074, GHSA-x84v-xcm2-53pg): "
        "fixed in 2.20.0"
    )
    assert "web: lodash 4.17.15: GHSA-35jh-r3h4-6jhm (high): Command Injection in lodash: " in out
    assert err_lines(
        "audit",
        "--pip-audit",
        str(FIXTURES / "pip-audit.json"),
        "--pnpm-audit",
        str(FIXTURES / "pnpm-audit.json"),
    ) == [
        "error: 6 advisories with a fix, 0 with no fix yet, 0 packages not audited.",
        "fix: upgrade each package to a version with the fix, then run the check again.",
    ]


def test_audit_reports_advisories_with_no_fix_without_failing(tmp_path: Path) -> None:
    pip: dict[str, Any] = {"dependencies": [{"name": "a", "version": "1", "vulns": [
        {"id": "PYSEC-1", "fix_versions": [], "aliases": []}]}]}  # fmt: skip
    pnpm = {
        "advisories": {"7": {"module_name": "b", "severity": "low", "title": "T",
                             "patched_versions": "<0.0.0", "findings": [{"version": "2"}]}},
        "metadata": {"vulnerabilities": {"low": 1, "high": 0}},
    }  # fmt: skip
    code, out, _ = horkos(
        "audit",
        "--pip-audit",
        write_report(tmp_path, "pip.json", pip),
        "--pnpm-audit",
        write_report(tmp_path, "pnpm.json", pnpm),
        "--format",
        "github",
    )
    assert code == 0
    assert out.splitlines() == [
        "no fix yet, not failing: python: a 1: PYSEC-1: no fix yet",
        "no fix yet, not failing: web: b 2: 7 (low): T: no fix yet",
        "0 advisories with a fix, 2 with no fix yet, 0 packages not audited.",
    ]


def test_audit_fails_on_a_package_pip_audit_skipped(tmp_path: Path) -> None:
    pip = {"dependencies": [{"name": "local", "skip_reason": "not on PyPI"}]}
    code, out, _ = horkos(
        "audit", "--pip-audit", write_report(tmp_path, "p.json", pip), "--format", "github"
    )
    assert code == 1
    assert out.splitlines() == [
        "::error title=Vulnerable dependency::not audited: python: local: not on PyPI",
        "0 advisories with a fix, 0 with no fix yet, 1 packages not audited.",
    ]


def test_audit_format_github_prints_what_it_printed_before() -> None:
    code, out, err = horkos(
        "audit",
        "--pip-audit",
        str(FIXTURES / "pip-audit.json"),
        "--pnpm-audit",
        str(FIXTURES / "pnpm-audit.json"),
        "--format",
        "github",
    )
    assert code == 1
    assert err == ""
    lines = out.splitlines()
    assert lines[0] == "5 web advisories are below the audit level and not shown."
    assert lines[1] == (
        "::error title=Vulnerable dependency::python: requests 2.19.0: PYSEC-2018-28 "
        "(CVE-2018-18074, GHSA-x84v-xcm2-53pg): fixed in 2.20.0"
    )
    assert lines[-1] == "6 advisories with a fix, 0 with no fix yet, 0 packages not audited."


def test_audit_text_marks_advisories_with_no_fix_as_attention(tmp_path: Path) -> None:
    pip: dict[str, Any] = {"dependencies": [{"name": "a", "version": "1", "vulns": [
        {"id": "PYSEC-1", "fix_versions": [], "aliases": []}]}]}  # fmt: skip
    code, out, _ = horkos("audit", "--pip-audit", write_report(tmp_path, "pip.json", pip))
    assert code == 0
    assert out.splitlines() == [
        "! python: a 1: PYSEC-1: no fix yet, not failing",
        "",
        "0 advisories with a fix, 1 with no fix yet, 0 packages not audited.",
    ]
    code, out, _ = horkos("audit", "--pip-audit", write_report(tmp_path, "pip.json", pip), "--json")
    assert json.loads(out)["items"] == [
        {
            "tone": "attention",
            "ecosystem": "python",
            "package": "a",
            "version": "1",
            "id": "PYSEC-1",
            "advisory": "PYSEC-1",
            "fixed_in": None,
        }
    ]


def test_audit_text_fails_on_a_package_not_audited(tmp_path: Path) -> None:
    pip = {"dependencies": [{"name": "local", "skip_reason": "not on PyPI"}]}
    code, out, _ = horkos("audit", "--pip-audit", write_report(tmp_path, "p.json", pip))
    assert code == 1
    assert out == f"{X} not audited: python: local: not on PyPI\n"


def test_audit_passes_on_clean_reports(tmp_path: Path) -> None:
    pnpm = {"advisories": {}, "metadata": {"vulnerabilities": {"high": 0}}}
    code, out, _ = horkos("audit", "--pnpm-audit", write_report(tmp_path, "p.json", pnpm))
    assert code == 0
    assert out == "0 advisories with a fix, 0 with no fix yet, 0 packages not audited.\n"


def test_audit_needs_a_report() -> None:
    code, _, err = horkos("audit")
    assert code == 2
    assert err == (
        "error: no audit report given.\n"
        "fix: give --pip-audit, --pnpm-audit or both, each with a JSON report.\n"
        + "code: check.bad-argument\n"
    )


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "cannot read"),
        (b"{", "is not valid JSON"),
        (b"[]", "expected the pip-audit report to be a JSON object"),
        (b'{"dependencies": {}}', "expected dependencies to be a JSON array"),
        (b'{"dependencies": [{"name": 1}]}', "expected a dependency name to be a string"),
        (b'{"dependencies": [{"name": "a", "skip_reason": 1}]}', "the skip reason of a"),
        (b'{"dependencies": [{"name": "a", "version": "1", "vulns": [{}]}]}', "vulnerability id"),
    ],
)
def test_audit_cannot_run_on_a_bad_pip_audit_report(
    tmp_path: Path, content: bytes | None, message: str
) -> None:
    path = tmp_path / "report.json"
    if content is not None:
        path.write_bytes(content)
    code, _, err = horkos("audit", "--pip-audit", str(path))
    assert code == 1
    assert message in err
    assert "fix: run the audit tools again" in err


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"advisories": [], "metadata": {}}, "expected advisories to be a JSON object"),
        ({"advisories": {}, "metadata": {"vulnerabilities": {"low": "1"}}}, "count of low"),
        ({"advisories": {}, "metadata": {"vulnerabilities": {"low": True}}}, "count of low"),
        (
            {"advisories": {"1": {"module_name": "a"}}, "metadata": {"vulnerabilities": {}}},
            "the severity of advisory 1",
        ),
        (
            {
                "advisories": {"1": {"module_name": "a", "severity": "low", "findings": [1]}},
                "metadata": {"vulnerabilities": {}},
            },
            "expected a finding to be a JSON object",
        ),
    ],
)
def test_audit_cannot_run_on_a_bad_pnpm_report(tmp_path: Path, data: Any, message: str) -> None:
    code, _, err = horkos("audit", "--pnpm-audit", write_report(tmp_path, "p.json", data))
    assert code == 1
    assert message in err


def test_describe_an_advisory() -> None:
    advisory = audit.Advisory("web", "x", "1.0.0", "GHSA-1", "GHSA-1 (high): Bad", ">=1.0.1")
    assert audit.describe(advisory) == "web: x 1.0.0: GHSA-1 (high): Bad: fixed in >=1.0.1"
