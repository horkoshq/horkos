from pathlib import PurePath

import pytest

from horkos.config import ConfigLoadError, ConfigProblem, KeyPath, Source

FILE = PurePath("horkos.yaml")


def problem(
    source: Source | None, key: str | None = "server.port", fix: str | None = "Do this."
) -> ConfigProblem:
    path = None if key is None else KeyPath.parse(key)
    return ConfigProblem(path, source, "Something is wrong.", fix, "sample")


@pytest.mark.parametrize(
    ("sample", "text"),
    [
        (
            problem(Source.file(FILE, 12, 9)),
            "horkos.yaml:12:9: server.port: Something is wrong. Do this.",
        ),
        (
            problem(Source.environment("HORKOS_SERVER__PORT")),
            "HORKOS_SERVER__PORT: server.port: Something is wrong. Do this.",
        ),
        (problem(Source.flag("--port")), "--port: server.port: Something is wrong. Do this."),
        (
            problem(Source.file(FILE, 1, 1), fix=None),
            "horkos.yaml:1:1: server.port: Something is wrong.",
        ),
        (
            problem(Source.file(FILE, 1, 1), key=None),
            "horkos.yaml:1:1: Something is wrong. Do this.",
        ),
        (problem(Source.file(FILE, 1, 1), key=""), "horkos.yaml:1:1: Something is wrong. Do this."),
        (problem(None, key=None), "Something is wrong. Do this."),
    ],
)
def test_a_problem_reads_like_a_compiler_error(sample: ConfigProblem, text: str) -> None:
    assert str(sample) == text


def test_the_error_holds_its_problems_in_file_order() -> None:
    flag = problem(Source.flag("--port"))
    variable = problem(Source.environment("HORKOS_SERVER__HOST"))
    line_9 = problem(Source.file(FILE, 9, 3))
    line_2_column_9 = problem(Source.file(FILE, 2, 9))
    line_2_column_3 = problem(Source.file(FILE, 2, 3))
    nowhere = problem(None, key=None)
    error = ConfigLoadError([flag, variable, line_9, line_2_column_9, nowhere, line_2_column_3])
    assert error.problems == (nowhere, line_2_column_3, line_2_column_9, line_9, variable, flag)


def test_the_error_reads_as_one_problem_per_line() -> None:
    error = ConfigLoadError([problem(Source.file(FILE, 3, 1)), problem(Source.flag("--port"))])
    assert str(error) == (
        "horkos.yaml:3:1: server.port: Something is wrong. Do this.\n"
        "--port: server.port: Something is wrong. Do this."
    )
    assert error.args == (str(error),)
