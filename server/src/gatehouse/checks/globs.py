"""The one glob matcher used for `.gatehouse/generated.txt`.

Globs match repo-relative paths that use `/` as the separator. The whole path must match.

- `*` matches any run of characters within one path segment, including none. It never matches `/`.
- `?` matches exactly one character other than `/`.
- `**` as a whole segment matches any number of directories:
  - `**/name` matches `name` at any depth, including the top level.
  - `dir/**/name` matches `dir/name`, `dir/a/name`, `dir/a/b/name` and so on.
  - `dir/**` matches every file below `dir/`, at any depth.
  - `**` on its own matches every path.
- `**` inside a segment, such as `a**b`, is the same as `a*b`.
- `*` and `?` match a leading `.`, so `*.lock` matches `.lock` too.
- Every other character, including `[`, `]` and `\\`, matches itself.
"""

import re
from functools import cache


def _segment_regex(segment: str) -> str:
    parts: list[str] = []
    for char in segment:
        if char == "*":
            if not parts or parts[-1] != "[^/]*":
                parts.append("[^/]*")
        elif char == "?":
            parts.append("[^/]")
        else:
            parts.append(re.escape(char))
    return "".join(parts)


@cache
def compile_glob(glob: str) -> re.Pattern[str]:
    """Compile a glob into a regular expression that must match the whole path."""
    segments = glob.split("/")
    parts: list[str] = []
    for index, segment in enumerate(segments):
        last = index == len(segments) - 1
        if segment == "**":
            # Last: one or more characters of any kind. Otherwise: zero or more whole directories.
            parts.append(".+" if last else "(?:[^/]+/)*")
        else:
            parts.append(_segment_regex(segment) + ("" if last else "/"))
    return re.compile("".join(parts))


def glob_matches(glob: str, path: str) -> bool:
    """Return whether the repo-relative `path` matches `glob`."""
    return compile_glob(glob).fullmatch(path) is not None
