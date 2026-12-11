import pytest

from horkos.checks import spdx
from horkos.checks.spdx import And, License, Or

ALLOWED = {"mit", "apache-2.0", "bsd-3-clause"}


def allowed(identifier: str) -> bool:
    return identifier.casefold() in ALLOWED


def ok(text: str, aliases: dict[str, str] | None = None) -> bool:
    return spdx.is_allowed(spdx.resolve(text, aliases or {}), allowed)


def test_parses_a_single_identifier() -> None:
    assert spdx.parse("MIT") == License("MIT")
    assert spdx.parse("  GPL-2.0+ ") == License("GPL-2.0+")
    assert spdx.parse("DocumentRef-x:LicenseRef-y") == License("DocumentRef-x:LicenseRef-y")


def test_and_binds_tighter_than_or() -> None:
    assert spdx.parse("MIT OR Apache-2.0 AND Zlib") == Or(
        (License("MIT"), And((License("Apache-2.0"), License("Zlib"))))
    )


def test_parentheses_group() -> None:
    assert spdx.parse("(MIT OR Apache-2.0) AND Unicode-3.0") == And(
        (Or((License("MIT"), License("Apache-2.0"))), License("Unicode-3.0"))
    )


def test_with_binds_tightest() -> None:
    assert spdx.parse("Apache-2.0 WITH LLVM-exception OR MIT") == Or(
        (License("Apache-2.0", "LLVM-exception"), License("MIT"))
    )


def test_operators_ignore_case_and_slash_means_or() -> None:
    assert spdx.parse("MIT or Apache-2.0") == spdx.parse("MIT OR Apache-2.0")
    assert spdx.parse("MIT/Apache-2.0") == spdx.parse("MIT OR Apache-2.0")
    assert spdx.parse("Apache-2.0 / MIT") == spdx.parse("Apache-2.0 OR MIT")
    assert spdx.parse("MIT and Zlib") == And((License("MIT"), License("Zlib")))


def test_chains_flatten_into_one_node() -> None:
    assert spdx.parse("A OR B OR C") == Or((License("A"), License("B"), License("C")))


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "empty"),
        ("   ", "empty"),
        ("MIT OR", "ends too early"),
        ("OR MIT", "expected a licence identifier, found 'OR'"),
        ("(MIT", "ends too early"),
        ("(MIT OR Zlib Apache-2.0)", "expected ')'"),
        ("MIT)", "unexpected ')' after the expression"),
        ("Apache License 2.0", "unexpected 'License' after the expression"),
        ("MIT WITH", "ends too early"),
        ("MIT WITH (", "expected a licence identifier, found '('"),
        ("MIT, Zlib", "unexpected character ','"),
        ("MIT & Zlib", "unexpected character '&'"),
    ],
)
def test_rejects_malformed_expressions(text: str, message: str) -> None:
    with pytest.raises(spdx.SpdxError, match=message.replace("(", r"\(").replace(")", r"\)")):
        spdx.parse(text)


def test_is_identifier() -> None:
    assert spdx.is_identifier("BlueOak-1.0.0")
    assert not spdx.is_identifier("MIT OR Zlib")
    assert not spdx.is_identifier("Apache-2.0 WITH LLVM-exception")
    assert not spdx.is_identifier("Apache License")


def test_or_passes_if_any_branch_is_allowed() -> None:
    assert ok("MIT OR GPL-3.0-only")
    assert ok("GPL-3.0-only OR LGPL-2.1-or-later OR Apache-2.0")
    assert not ok("GPL-3.0-only OR LGPL-2.1-or-later")


def test_and_passes_only_if_every_part_is_allowed() -> None:
    assert ok("MIT AND BSD-3-Clause")
    assert not ok("MIT AND GPL-3.0-only")
    assert ok("(MIT OR GPL-3.0-only) AND Apache-2.0")
    assert not ok("(MIT OR GPL-3.0-only) AND LGPL-2.1-only")


def test_identifiers_compare_without_case() -> None:
    assert ok("mit")
    assert ok("APACHE-2.0")


def test_with_is_judged_by_the_licence_it_modifies() -> None:
    assert ok("Apache-2.0 WITH LLVM-exception")
    assert not ok("GPL-2.0-only WITH Classpath-exception-2.0")


def test_a_whole_string_alias_is_applied_before_parsing() -> None:
    assert ok("Apache License 2.0", {"Apache License 2.0": "Apache-2.0"})
    assert ok("  Apache License 2.0  ", {"Apache License 2.0": "Apache-2.0"})


def test_an_alias_is_applied_to_each_identifier() -> None:
    aliases = {"BSD-new": "BSD-3-Clause", "Expat": "MIT OR Apache-2.0"}
    assert ok("BSD-new AND Expat", aliases)
    assert spdx.resolve("BSD-new AND Zlib", aliases) == And(
        (License("BSD-3-Clause"), License("Zlib"))
    )


def test_an_alias_is_applied_only_once() -> None:
    aliases = {"A": "B", "B": "MIT"}
    assert spdx.resolve("A", aliases) == License("B")
    assert spdx.resolve("A OR Zlib", aliases) == Or((License("B"), License("Zlib")))


def test_an_identifier_alias_keeps_its_licence_exception() -> None:
    aliases = {"Apache2": "Apache-2.0", "Dual": "MIT OR Zlib"}
    assert spdx.resolve("Apache2 WITH LLVM-exception", aliases) == License(
        "Apache-2.0", "LLVM-exception"
    )
    with pytest.raises(spdx.SpdxError, match="cannot take an exception"):
        spdx.resolve("Dual WITH LLVM-exception", aliases)


def test_identifiers_lists_each_once_in_order() -> None:
    node = spdx.parse("(MIT OR Zlib) AND (Zlib OR GPL-3.0-only WITH GCC-exception-3.1)")
    assert spdx.identifiers(node) == ["MIT", "Zlib", "GPL-3.0-only"]
