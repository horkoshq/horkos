import re
from pathlib import Path

import pytest

from horkos.checks.license_policy import (
    LICENSE_POLICY,
    PackageException,
    PolicyError,
    Source,
    load_policy,
    parse_policy,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEPENDENCY_REVIEW_CONFIG = Path(".github") / "dependency-review-config.yml"

SOURCES = """
[[sources]]
name = "python"
format = "python-environment"
"""


def policy_text(body: str = "", allow: str = '["MIT"]', sources: str = SOURCES) -> str:
    return f"allow = {allow}\n{body}\n{sources}"


def test_parses_every_part() -> None:
    policy = parse_policy(
        policy_text(
            allow='["MIT", "Apache-2.0"]',
            body="""
[aliases]
" Apache 2.0 " = "Apache-2.0"

[[exceptions]]
package = "nodeenv"
license = "BSD"
reason = "BSD-3-Clause in its LICENSE file"
""",
            sources=SOURCES
            + """
[[sources]]
name = "web"
format = "pnpm-licenses-json"
command = ["pnpm", "licenses", "list", "--json"]
""",
        )
    )
    assert policy.allow == ("MIT", "Apache-2.0")
    assert dict(policy.aliases) == {"Apache 2.0": "Apache-2.0"}
    assert policy.exceptions == (
        PackageException("nodeenv", "BSD", "BSD-3-Clause in its LICENSE file"),
    )
    assert policy.sources == (
        Source("python", "python-environment"),
        Source("web", "pnpm-licenses-json", ("pnpm", "licenses", "list", "--json")),
    )
    assert policy.is_allowed("mit")
    assert not policy.is_allowed("Zlib")


def test_aliases_and_exceptions_are_optional() -> None:
    policy = parse_policy(policy_text())
    assert dict(policy.aliases) == {}
    assert policy.exceptions == ()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("allow = [", "is not valid TOML"),
        (policy_text(body='extra = "x"'), "the top level: unknown key 'extra'"),
        ('allow = ["MIT"]', "the top level: missing key 'sources'"),
        (policy_text(allow='"MIT"'), "allow: must be an array"),
        (policy_text(allow="[1]"), r"allow\[0\]: must be a non-empty string"),
        (policy_text(allow='["MIT OR Zlib"]'), "is not one SPDX licence identifier"),
        (policy_text(allow='["MIT", "mit"]'), r"allow\[1\]: 'mit' is listed twice"),
        (policy_text(body='aliases = ["x"]'), "aliases: must be a table"),
        (policy_text(body='[aliases]\n"x" = 1'), "aliases.'x': must be a non-empty string"),
        (policy_text(body='[aliases]\n"x" = "MIT OR"'), "is not an SPDX expression"),
        (policy_text(body='exceptions = "x"'), "exceptions: must be an array"),
        (policy_text(body="exceptions = [1]"), r"exceptions\[0\]: must be a table"),
        (
            policy_text(body='[[exceptions]]\npackage = "a"\nlicense = "b"'),
            r"exceptions\[0\]: missing key 'reason'",
        ),
        (
            policy_text(body='[[exceptions]]\npackage = "a"\nlicense = "b"\nreason = " "'),
            r"exceptions\[0\].reason: must be a non-empty string",
        ),
        (
            policy_text(body='[[exceptions]]\npackage = "a"\nlicense = "b"\nreason = "c"\nx = 1'),
            r"exceptions\[0\]: unknown key 'x'",
        ),
        (policy_text(sources="sources = []"), "sources: must list at least one source"),
        (
            policy_text(sources=SOURCES + SOURCES),
            r"sources\[1\].name: the source 'python' is listed twice",
        ),
        (
            policy_text(sources='[[sources]]\nname = "a"\nformat = "npm"'),
            r"sources\[0\].format: 'npm' is not one of python-environment",
        ),
        (
            policy_text(sources=SOURCES + 'command = ["python"]'),
            "the python-environment format reads this environment and takes no command",
        ),
        (
            policy_text(sources='[[sources]]\nname = "a"\nformat = "cargo-metadata"'),
            "the cargo-metadata format needs a command",
        ),
        (
            policy_text(sources='[[sources]]\nname = "a"\nformat = "cargo-metadata"\ncommand = []'),
            r"sources\[0\].command: must name a program",
        ),
        (
            policy_text(
                sources='[[sources]]\nname = "a"\nformat = "cargo-metadata"\ncommand = "cargo"'
            ),
            r"sources\[0\].command: must be an array",
        ),
    ],
)
def test_rejects_a_malformed_policy(text: str, message: str) -> None:
    with pytest.raises(PolicyError, match=message):
        parse_policy(text)


def test_load_reports_a_missing_or_undecodable_file(tmp_path: Path) -> None:
    with pytest.raises(PolicyError, match="does not exist"):
        load_policy(tmp_path)
    path = tmp_path / LICENSE_POLICY
    path.parent.mkdir()
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(PolicyError, match="is not valid UTF-8"):
        load_policy(tmp_path)


def _repo_file(path: Path) -> Path:
    full = REPO_ROOT / path
    if not full.is_file():
        pytest.skip(f"{path.as_posix()} is not here: the tests run outside the repository")
    return full


def _dependency_review_allow_list(text: str) -> list[str]:
    """Read the `allow-licenses` block list: one `- <id>` line per licence, nothing else."""
    lines = text.splitlines()
    start = lines.index("allow-licenses:") + 1
    allow: list[str] = []
    for line in lines[start:]:
        match = re.fullmatch(r"\s+-\s+(['\"]?)([^'\"\s#]+)\1\s*", line)
        if match is None:
            break
        allow.append(match[2])
    return allow


def test_the_repository_policy_is_valid() -> None:
    _repo_file(LICENSE_POLICY)
    policy = load_policy(REPO_ROOT)
    assert [source.name for source in policy.sources] == ["python", "web", "desktop"]


def test_dependency_review_allows_exactly_the_policy_licences() -> None:
    _repo_file(LICENSE_POLICY)
    config = _repo_file(DEPENDENCY_REVIEW_CONFIG).read_text(encoding="utf-8")
    policy = load_policy(REPO_ROOT)
    assert sorted(_dependency_review_allow_list(config)) == sorted(policy.allow), (
        f"allow-licenses in {DEPENDENCY_REVIEW_CONFIG.as_posix()} must list exactly the allow "
        f"list of {LICENSE_POLICY.as_posix()}"
    )


def test_the_allow_list_reader_stops_at_the_end_of_the_list() -> None:
    text = "fail-on-severity: high\nallow-licenses:\n  - MIT\n  - 'Zlib'\n  - \"ISC\"\nnext: x\n"
    assert _dependency_review_allow_list(text) == ["MIT", "Zlib", "ISC"]
