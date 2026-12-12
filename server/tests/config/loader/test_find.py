from pathlib import Path

import pytest

from horkos.config import ConfigLoadError
from horkos.config.loader.find import find_config


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project folder with horkos.yaml, and a folder two levels inside it."""
    (tmp_path / "acme" / "src" / "api").mkdir(parents=True)
    (tmp_path / "acme" / "horkos.yaml").write_text("project: {}\n", encoding="utf-8")
    return tmp_path / "acme"


def problem_text(given: str | None, environ: dict[str, str], cwd: Path) -> str:
    with pytest.raises(ConfigLoadError) as caught:
        find_config(given, environ=environ, cwd=cwd)
    [problem] = caught.value.problems
    assert problem.source is None
    return str(problem)


def test_horkos_yaml_in_the_current_folder_is_found(project: Path) -> None:
    assert find_config(None, environ={}, cwd=project) == project / "horkos.yaml"


def test_horkos_yaml_in_a_parent_folder_is_found(project: Path) -> None:
    assert find_config(None, environ={}, cwd=project / "src" / "api") == project / "horkos.yaml"


def test_the_nearest_horkos_yaml_wins(project: Path) -> None:
    (project / "src" / "horkos.yaml").write_text("{}\n", encoding="utf-8")
    assert (
        find_config(None, environ={}, cwd=project / "src" / "api")
        == project / "src" / "horkos.yaml"
    )


def test_a_folder_named_horkos_yaml_is_passed_over(project: Path) -> None:
    (project / "src" / "horkos.yaml").mkdir()
    assert find_config(None, environ={}, cwd=project / "src") == project / "horkos.yaml"


def test_the_variable_beats_the_search(project: Path, tmp_path: Path) -> None:
    other = tmp_path / "other.yaml"
    other.write_text("{}\n", encoding="utf-8")
    assert find_config(None, environ={"HORKOS_CONFIG": str(other)}, cwd=project) == other


def test_the_path_given_beats_the_variable(project: Path, tmp_path: Path) -> None:
    given = tmp_path / "given.yaml"
    given.write_text("{}\n", encoding="utf-8")
    environ = {"HORKOS_CONFIG": str(project / "horkos.yaml")}
    assert find_config(str(given), environ=environ, cwd=project) == given


def test_a_relative_path_is_read_from_the_current_folder(project: Path) -> None:
    found = find_config("../horkos.yaml", environ={}, cwd=project / "src")
    assert found == project / "horkos.yaml"
    assert found.is_absolute()


def test_an_empty_variable_is_unset(project: Path) -> None:
    assert find_config(None, environ={"HORKOS_CONFIG": ""}, cwd=project) == project / "horkos.yaml"


def test_a_path_given_with_no_file_says_so(project: Path) -> None:
    missing = project / "nope.yaml"
    assert problem_text(str(missing), {}, project) == (
        f"The config path {missing}, but no file is there. Correct the path."
    )


def test_a_variable_with_no_file_says_so(project: Path) -> None:
    missing = project / "nope.yaml"
    assert problem_text(None, {"HORKOS_CONFIG": str(missing)}, project) == (
        f"HORKOS_CONFIG names {missing}, but no file is there. "
        "Correct HORKOS_CONFIG, or unset it to look for horkos.yaml from this folder up."
    )


@pytest.mark.parametrize("by_variable", [False, True])
def test_a_folder_isnt_a_config_file(project: Path, by_variable: bool) -> None:
    given, environ = (None, {"HORKOS_CONFIG": str(project)}) if by_variable else (str(project), {})
    named = f"HORKOS_CONFIG names {project}" if by_variable else f"The config path {project}"
    assert problem_text(given, environ, project) == (
        f"{named}, which is a folder, not a file. "
        f"Name the file itself, such as {project / 'horkos.yaml'}."
    )


def test_no_config_names_every_folder_it_looked_in(tmp_path: Path) -> None:
    start = tmp_path / "a" / "b"
    start.mkdir(parents=True)
    if any((folder / "horkos.yaml").is_file() for folder in start.parents):
        pytest.skip("a folder above the test's temporary folder holds horkos.yaml")
    looked = ", ".join(str(folder) for folder in (start, *start.parents))
    assert problem_text(None, {}, start) == (
        f"No horkos.yaml found. Looked in {looked}. Pass its path with --config, set "
        "HORKOS_CONFIG to its path, or create horkos.yaml in your project's folder, by hand or "
        "with horkos init if your version has it."
    )
