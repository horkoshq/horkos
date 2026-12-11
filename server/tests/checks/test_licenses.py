from horkos.checks.license_policy import PackageException, Policy, Source
from horkos.checks.license_sources import NO_LICENSE, Package
from horkos.checks.licenses import Finding, describe, judge, problem, summary


def make_policy(
    aliases: dict[str, str] | None = None, exceptions: tuple[PackageException, ...] = ()
) -> Policy:
    return Policy(
        allow=("MIT", "Apache-2.0", "BSD-3-Clause"),
        aliases=aliases or {},
        exceptions=exceptions,
        sources=(Source("python", "python-environment"),),
    )


def package(name: str, found: str, expression: str | None = "", source: str = "web") -> Package:
    return Package(source, name, "1.0.0", found, found if expression == "" else expression)


def test_problem_for_each_kind_of_licence() -> None:
    policy = make_policy()
    assert problem(package("a", "MIT OR GPL-3.0-only"), policy) is None
    assert problem(package("a", NO_LICENSE, None), policy) == "no licence found"
    assert problem(package("a", "Some text", None), policy) == "licence not recognised"
    assert problem(package("a", "MIT,Zlib"), policy) == (
        "licence not recognised: unexpected character ','"
    )
    assert problem(package("a", "GPL-3.0-only AND (MIT OR LGPL-2.1-only)"), policy) == (
        "licence not allowed: GPL-3.0-only, LGPL-2.1-only"
    )


def test_an_alias_turns_free_text_into_an_allowed_licence() -> None:
    policy = make_policy({"Apache 2.0": "Apache-2.0", "BSD-new": "BSD-3-Clause"})
    assert problem(package("a", "Apache 2.0"), policy) is None
    assert problem(package("a", "BSD-new OR GPL-3.0-only"), policy) is None


def test_judge_sorts_and_reports_failures() -> None:
    packages = [
        package("zeta", "GPL-3.0-only"),
        package("Alpha", NO_LICENSE, None),
        package("ok", "MIT"),
        package("beta", "GPL-2.0-only", source="desktop"),
    ]
    report = judge(packages, make_policy())
    assert report.checked == 4
    assert [(f.package.source, f.package.name) for f in report.failures] == [
        ("desktop", "beta"),
        ("web", "Alpha"),
        ("web", "zeta"),
    ]
    assert report.excepted == []
    assert report.unused == []


def test_an_exception_matches_the_package_and_the_exact_licence_string() -> None:
    exception = PackageException("NodeEnv", "BSD", "BSD-3-Clause in its LICENSE file")
    policy = make_policy(exceptions=(exception,))
    excepted = package("nodeenv", "BSD")
    other_licence = package("nodeenv", "BSD-2")
    other_package = package("bsdthing", "BSD")
    report = judge([excepted, other_licence, other_package], policy)
    assert report.excepted == [(excepted, exception)]
    assert [f.package for f in report.failures] == [other_package, other_licence]
    assert report.unused == []


def test_an_exception_for_a_passing_or_absent_package_is_unused() -> None:
    passing = PackageException("ok", "MIT", "not needed")
    absent = PackageException("gone", "BSD", "removed since")
    report = judge([package("ok", "MIT")], make_policy(exceptions=(passing, absent)))
    assert report.failures == []
    assert report.excepted == []
    assert report.unused == [passing, absent]


def test_describe_names_source_package_version_problem_and_licence() -> None:
    finding = Finding(package("lru-cache", "BlueOak-1.0.0"), "licence not allowed: BlueOak-1.0.0")
    assert describe(finding) == (
        "web: lru-cache 1.0.0: licence not allowed: BlueOak-1.0.0 (licence found: BlueOak-1.0.0)"
    )


def test_summary_for_a_pass_and_a_failure() -> None:
    policy = make_policy(exceptions=(PackageException("b", "BSD", "reason"),))
    passed = judge([package("a", "MIT"), package("b", "BSD")], policy)
    assert summary(passed, ["python", "web"]) == (
        "All 2 packages from python, web pass the licence policy (1 by exception)."
    )
    failed = judge([package("a", "MIT"), package("c", "GPL-3.0-only")], policy)
    assert summary(failed, ["web"]) == "1 of 2 packages from web fail the licence policy."
