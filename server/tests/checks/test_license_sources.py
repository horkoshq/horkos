import json
import sys
from importlib import metadata
from pathlib import Path
from typing import Any

import pytest

from horkos.checks import license_sources
from horkos.checks.license_policy import Source
from horkos.checks.license_sources import (
    NO_LICENSE,
    InventoryError,
    Package,
    cargo_packages,
    collect,
    pnpm_packages,
    python_packages,
    run_inventory,
)

FIXTURES = Path(__file__).parent / "fixtures" / "licenses"

ALIASES = {
    "Apache 2.0": "Apache-2.0",
    "PSFL": "PSF-2.0",
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: Apache Software License": "Apache-2.0",
}


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def write_distribution(site: Path, record: dict[str, Any]) -> None:
    """Write a `.dist-info` directory with the metadata fields recorded in the fixture."""
    lines = ["Metadata-Version: 2.4", f"Name: {record['name']}", f"Version: {record['version']}"]
    if record["license_expression"]:
        lines.append(f"License-Expression: {record['license_expression']}")
    if record["license"] is not None:
        # A multi-line field continues on lines that start with whitespace.
        lines.append("License: " + "\n        ".join(record["license"].splitlines()))
    lines.extend(f"Classifier: {classifier}" for classifier in record["classifiers"])
    folder = site / f"{record['name']}-{record['version']}.dist-info"
    folder.mkdir(parents=True)
    (folder / "METADATA").write_text("\n".join(lines) + "\n", encoding="utf-8")


def python_fixture(site: Path, records: list[dict[str, Any]]) -> list[Package]:
    for record in records:
        write_distribution(site, record)
    distributions = metadata.distributions(path=[str(site)])
    return sorted(python_packages("python", distributions, ALIASES), key=lambda p: p.name)


def test_python_reads_the_recorded_environment(tmp_path: Path) -> None:
    packages = python_fixture(tmp_path, fixture("python-metadata.json"))
    by_name = {package.name: (package.found, package.expression) for package in packages}
    assert "horkos-cli" not in by_name
    classifier = "License :: OSI Approved :: Apache Software License"
    assert by_name == {
        # License-Expression first, even when there are classifiers.
        "annotated-types": ("MIT", "MIT"),
        # Then the License field, when it is an expression or an alias.
        "certifi": ("MPL-2.0", "MPL-2.0"),
        "defusedxml": ("PSFL", "PSFL"),
        "nodeenv": ("BSD", "BSD"),
        "sortedcontainers": ("Apache 2.0", "Apache 2.0"),
        "packaging": ("Apache-2.0 OR BSD-2-Clause", "Apache-2.0 OR BSD-2-Clause"),
        # Then the classifiers, when the License field is free text or missing.
        "pip_api": (classifier, "(Apache-2.0)"),
        "pip_audit": (classifier, "(Apache-2.0)"),
        "shellingham": ("License :: OSI Approved :: ISC License (ISCL)", "(ISC)"),
    }


def record(name: str, **fields: Any) -> dict[str, Any]:
    return {"name": name, "version": "1.0", "license_expression": None, "license": None,
            "classifiers": [], **fields}  # fmt: skip


def test_python_joins_several_classifiers_with_and(tmp_path: Path) -> None:
    classifiers = [
        "License :: OSI Approved",
        "License :: OSI Approved :: MIT License",
        "License :: OSI Approved :: ISC License (ISCL)",
    ]
    [package] = python_fixture(tmp_path, [record("dual", classifiers=classifiers)])
    assert package.found == "; ".join(classifiers[1:])
    assert package.expression == "(MIT) AND (ISC)"


def test_python_has_no_expression_for_a_classifier_without_alias(tmp_path: Path) -> None:
    classifiers = ["License :: OSI Approved :: MIT License", "License :: Other/Proprietary License"]
    [package] = python_fixture(tmp_path, [record("odd", classifiers=classifiers)])
    assert package.expression is None


def test_python_shows_free_text_shortened_when_nothing_else_is_known(tmp_path: Path) -> None:
    text = "Permission is hereby granted\n" + "free of charge " * 10
    [package] = python_fixture(tmp_path, [record("text", license=text)])
    assert package.expression is None
    assert package.found.startswith("Permission is hereby granted free of charge")
    assert package.found.endswith("...")
    assert len(package.found) == 80


def test_python_short_free_text_is_shown_whole(tmp_path: Path) -> None:
    [package] = python_fixture(tmp_path, [record("text", license="Some Licence")])
    assert (package.found, package.expression) == ("Some Licence", None)


def test_python_reports_no_licence_for_unknown_or_missing(tmp_path: Path) -> None:
    packages = python_fixture(tmp_path, [record("a", license="UNKNOWN"), record("b")])
    assert [(package.found, package.expression) for package in packages] == [
        (NO_LICENSE, None),
        (NO_LICENSE, None),
    ]


def test_python_lists_a_distribution_installed_twice_once(tmp_path: Path) -> None:
    write_distribution(tmp_path / "a", record("Same_Name"))
    write_distribution(tmp_path / "b", record("same-name"))
    distributions = metadata.distributions(path=[str(tmp_path / "a"), str(tmp_path / "b")])
    assert len(python_packages("python", distributions, {})) == 1


def test_pnpm_reads_the_recorded_list() -> None:
    packages = pnpm_packages("web", fixture("pnpm-licenses.json"))
    assert sorted((p.name, p.version, p.found) for p in packages) == [
        ("@adobe/css-tools", "4.5.0", "MIT"),
        ("@biomejs/biome", "2.6.10", "MIT OR Apache-2.0"),
        ("@biomejs/cli-linux-x64", "2.6.10", "MIT OR Apache-2.0"),
        ("lightningcss", "1.33.0", "MPL-2.0"),
        ("lru-cache", "11.6.0", "BlueOak-1.0.0"),
        ("react", "19.3.1", "MIT"),
    ]
    assert all(p.source == "web" and p.expression == p.found for p in packages)


def test_pnpm_lists_each_version_and_handles_a_missing_licence() -> None:
    data = {"Unknown": [{"name": "x", "versions": ["1.0.0", "2.0.0"], "license": " "}]}
    assert pnpm_packages("web", data) == [
        Package("web", "x", "1.0.0", NO_LICENSE, None),
        Package("web", "x", "2.0.0", NO_LICENSE, None),
    ]


def test_pnpm_uses_the_key_when_a_package_has_no_licence_field() -> None:
    [package] = pnpm_packages("web", {"ISC": [{"name": "x", "versions": ["1.0.0"]}]})
    assert package.found == "ISC"


PNPM_SHAPES: list[tuple[object, str]] = [
    ([], "the pnpm licence list to be a JSON object"),
    ({"MIT": {}}, "the packages under 'MIT' to be a JSON array"),
    ({"MIT": ["x"]}, "a package under 'MIT' to be a JSON object"),
    ({"MIT": [{"versions": []}]}, "the name of a package under 'MIT' to be a string"),
    ({"MIT": [{"name": "x", "license": 1, "versions": []}]}, "the licence of x"),
    ({"MIT": [{"name": "x", "versions": "1.0"}]}, "the versions of x to be a JSON array"),
    ({"MIT": [{"name": "x", "versions": [1]}]}, "a version of x to be a string"),
]


@pytest.mark.parametrize(("data", "message"), PNPM_SHAPES)
def test_pnpm_rejects_an_unexpected_shape(data: object, message: str) -> None:
    with pytest.raises(InventoryError, match=message):
        pnpm_packages("web", data)


def test_cargo_reads_the_recorded_metadata_without_workspace_members() -> None:
    packages = cargo_packages("desktop", fixture("cargo-metadata.json"))
    assert sorted((p.name, p.found) for p in packages) == [
        ("adler2", "0BSD OR MIT OR Apache-2.0"),
        ("bs58", "MIT/Apache-2.0"),
        ("cssparser", "MPL-2.0"),
        ("serde", "MIT OR Apache-2.0"),
        ("target-lexicon", "Apache-2.0 WITH LLVM-exception"),
    ]


def test_cargo_reports_a_crate_with_only_a_licence_file() -> None:
    data = {
        "workspace_members": [],
        "packages": [
            {"id": "a", "name": "a", "version": "1.0.0", "license": None, "license_file": "L"},
            {"id": "b", "name": "b", "version": "1.0.0", "license": " "},
        ],
    }
    assert [(p.found, p.expression) for p in cargo_packages("desktop", data)] == [
        (NO_LICENSE, None),
        (NO_LICENSE, None),
    ]


CARGO_SHAPES: list[tuple[object, str]] = [
    ([], "the cargo metadata to be a JSON object"),
    ({"packages": []}, "workspace_members to be a JSON array"),
    ({"workspace_members": [1], "packages": []}, "a workspace member to be a string"),
    ({"workspace_members": []}, "packages to be a JSON array"),
    ({"workspace_members": [], "packages": [{"name": "a"}]}, "a package id to be a string"),
    ({"workspace_members": [], "packages": [{"id": "a", "name": "a"}]}, "the version of a"),
    (
        {
            "workspace_members": [],
            "packages": [{"id": "a", "name": "a", "version": "1", "license": 2}],
        },
        "the licence of a to be a string",
    ),
]


@pytest.mark.parametrize(("data", "message"), CARGO_SHAPES)
def test_cargo_rejects_an_unexpected_shape(data: object, message: str) -> None:
    with pytest.raises(InventoryError, match=message):
        cargo_packages("desktop", data)


def printer(path: Path) -> tuple[str, ...]:
    """A command that prints a fixture, the same way on every platform."""
    script = "import sys; sys.stdout.write(open(sys.argv[1], encoding='utf-8').read())"
    return (sys.executable, "-c", script, str(path))


def test_collect_runs_the_command_of_each_format(tmp_path: Path) -> None:
    web = Source("web", "pnpm-licenses-json", printer(FIXTURES / "pnpm-licenses.json"))
    desktop = Source("desktop", "cargo-metadata", printer(FIXTURES / "cargo-metadata.json"))
    assert len(collect(tmp_path, web, {}, 30)) == 6
    assert len(collect(tmp_path, desktop, {}, 30)) == 5


def test_collect_reads_the_environment_it_runs_in(tmp_path: Path) -> None:
    packages = collect(tmp_path, Source("python", "python-environment"), {}, 30)
    names = {package.name.lower() for package in packages}
    assert "typer" in names
    assert "horkos-cli" not in names


def test_collect_rejects_an_unknown_format(tmp_path: Path) -> None:
    with pytest.raises(InventoryError, match="unknown source format 'x'"):
        collect(tmp_path, Source("a", "x", printer(FIXTURES / "pnpm-licenses.json")), {}, 30)


def test_run_inventory_runs_from_the_root(tmp_path: Path) -> None:
    command = (sys.executable, "-c", "import os; print(os.getcwd())")
    # On macOS the temporary directory is reached through a symlink, so compare resolved paths.
    printed = Path(run_inventory(tmp_path, command, 30).decode().strip())
    assert printed.resolve() == tmp_path.resolve()


def test_run_inventory_reports_a_missing_program(tmp_path: Path) -> None:
    with pytest.raises(InventoryError, match="no-such-program-here is not installed"):
        run_inventory(tmp_path, ("no-such-program-here",), 30)


def test_run_inventory_reports_a_failure_with_its_output(tmp_path: Path) -> None:
    script = "import sys; sys.stderr.write('first\\nboom\\n'); sys.exit(3)"
    with pytest.raises(InventoryError, match=r"exited with code 3\n  \| first\n  \| boom"):
        run_inventory(tmp_path, (sys.executable, "-c", script), 30)


def test_run_inventory_stops_a_command_that_runs_too_long(tmp_path: Path) -> None:
    with pytest.raises(InventoryError, match=r"timed out after 0\.5s"):
        run_inventory(tmp_path, (sys.executable, "-c", "import time; time.sleep(30)"), 0.5)


def test_collect_rejects_output_that_is_not_json(tmp_path: Path) -> None:
    source = Source("web", "pnpm-licenses-json", (sys.executable, "-c", "print('nope')"))
    with pytest.raises(InventoryError, match="did not print valid JSON"):
        collect(tmp_path, source, {}, 30)


def test_the_program_is_found_on_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    def which(name: str) -> str | None:
        seen.append(name)
        return sys.executable

    monkeypatch.setattr(license_sources.shutil, "which", which)
    run_inventory(tmp_path, ("python-anything", "-c", "pass"), 30)
    assert seen == ["python-anything"]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows finds programs by extension")
def test_run_inventory_reports_a_program_that_cannot_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program = tmp_path / "not-a-program"
    program.write_text("neither a binary nor a script\n")
    program.chmod(0o755)

    def which(name: str) -> str:
        return str(program)

    monkeypatch.setattr(license_sources.shutil, "which", which)
    with pytest.raises(InventoryError, match="could not start: Exec format error"):
        run_inventory(tmp_path, ("not-a-program",), 30)
