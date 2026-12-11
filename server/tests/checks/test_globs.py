import pytest

from gatehouse.checks.globs import glob_matches


@pytest.mark.parametrize(
    ("glob", "path", "expected"),
    [
        # Literal paths match only themselves.
        ("server/uv.lock", "server/uv.lock", True),
        ("server/uv.lock", "server/uv.lockx", False),
        ("server/uv.lock", "other/server/uv.lock", False),
        # `*` stays within one segment and matches a leading dot.
        ("*.lock", "uv.lock", True),
        ("*.lock", ".lock", True),
        ("*.lock", "server/uv.lock", False),
        ("server/*", "server/uv.lock", True),
        ("server/*", "server/a/uv.lock", False),
        ("a**b", "axyb", True),
        ("a**b", "ax/yb", False),
        # `?` is exactly one character other than `/`.
        ("file?.txt", "file1.txt", True),
        ("file?.txt", "file.txt", False),
        ("a?b", "a/b", False),
        # `**/name` matches at any depth, including the top level.
        ("**/Cargo.lock", "Cargo.lock", True),
        ("**/Cargo.lock", "desktop/src-tauri/Cargo.lock", True),
        ("**/Cargo.lock", "desktop/Cargo.lockfile", False),
        # `dir/**/name` matches zero or more directories in between.
        ("web/**/gen.ts", "web/gen.ts", True),
        ("web/**/gen.ts", "web/src/api/gen.ts", True),
        ("web/**/gen.ts", "webx/gen.ts", False),
        # `dir/**` matches everything below the directory, but not the directory itself.
        ("gen/**", "gen/a", True),
        ("gen/**", "gen/a/b/c.json", True),
        ("gen/**", "gen", False),
        ("gen/**", "generated/a", False),
        # `**` on its own matches every path.
        ("**", "a", True),
        ("**", "a/b/c", True),
        # Regular expression and fnmatch characters match themselves.
        ("a[1].txt", "a[1].txt", True),
        ("a[1].txt", "a1.txt", False),
        ("a.b", "axb", False),
        ("a+b", "a+b", True),
    ],
)
def test_glob_matches(glob: str, path: str, expected: bool) -> None:
    assert glob_matches(glob, path) is expected
