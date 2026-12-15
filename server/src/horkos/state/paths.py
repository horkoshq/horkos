r"""Paths that work on every system: the names Horkos makes in a state folder, and Windows' limit
on a path's length.

**Names.** Every file Horkos makes in a state folder (ledger.db, server.lock, server.json,
project.json, and later its logs, backups and token) is named through state_path(), which refuses
a name Windows can't hold, on every system, so a state folder copied from Linux or macOS to
Windows still works. Windows forbids the characters < > : " / \ | ? * and 0 to 31 in a name. It
reserves CON, PRN, AUX, NUL, COM1 to COM9, LPT1 to LPT9 and their superscript ¹²³ forms, with or
without an extension ("NUL.txt and NUL.tar.gz are both equivalent to NUL"), and says "Do not end
a file or directory name with a space or a period". Source, checked 12 Dec 2026:
https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file

**Long paths.** Windows limits a path to MAX_PATH, 260 characters with the terminating null, so
259 that can be seen, and a folder that's being made to MAX_PATH minus 12, unless long paths are
on: the LongPathsEnabled value, a DWORD under HKLM\SYSTEM\CurrentControlSet\Control\FileSystem, is
1, and the program's manifest declares longPathAware, which python.exe does ("Changed in version
3.6: Support for long paths was enabled in Python"). With both, the Win32 file functions the page
lists, CreateFileW and CreateDirectoryW among them, take a long path as it is, with no `\\?\`
prefix, which is only needed when long paths are off. So long_path_problem() refuses a state path
over the limit only when long paths are off, and names the fix. Sources, checked 12 Dec 2026:
https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation and
https://docs.python.org/3/using/windows.html#removing-the-max-path-limitation. SQLite's own limit
is separate, and horkos.ledger.connect handles it.

**Identity.** Two paths are the same folder only when os.path.samefile() says so: it compares the
device and inode that os.stat() gives. Comparing strings would be wrong three ways: macOS and
Windows file systems ignore case by default ("Do not assume case sensitivity"; APFS is
case-sensitive only when formatted "APFS (Case-sensitive)"), a symlink is another name for a
folder, and one folder has many spellings (`..`, `/` or `\`, a short 8.3 name). normcase() can't
see any but the first. Sources, checked 12 Dec 2026:
https://docs.python.org/3/library/os.path.html#os.path.samefile and
https://support.apple.com/guide/disk-utility/file-system-formats-dsku19ed921c/mac
"""

import os
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

RESERVED = frozenset(
    {"CON", "PRN", "AUX", "NUL"} | {f"{port}{n}" for port in ("COM", "LPT") for n in "123456789¹²³"}
)
"""The device names Windows reserves, in upper case: a name whose part before its first dot is one
of these is the device, whatever the case."""
FORBIDDEN = frozenset('<>:"/\\|?*') | frozenset(chr(code) for code in range(32))

MAX_PATH = 260
FILE_LIMIT = MAX_PATH - 1
"""The longest path to a file, in characters: MAX_PATH less the terminating null."""
FOLDER_LIMIT = MAX_PATH - 12 - 1
"""The longest path to a folder being made: MAX_PATH less 12 (room for an 8.3 name) and the null."""
LONGEST_NAME = ".project.json.xxxxxxxx.tmp"
"""As long as the longest name made in a state folder: project.json's temporary file."""
LONGEST_SUFFIX = "-journal"
"""The longest suffix SQLite adds to the ledger's name for a file beside it."""
LONG_PATHS_KEY = r"SYSTEM\CurrentControlSet\Control\FileSystem"
TURN_ON = (
    'New-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Control\\FileSystem" '
    '-Name "LongPathsEnabled" -Value 1 -PropertyType DWORD -Force'
)
"""Microsoft's PowerShell command that turns long paths on, run as an administrator."""


class BadName(ValueError):  # noqa: N818 (named for what's wrong)
    """A name Horkos was about to give a file that some system can't hold."""


class PathTooLong(Exception):  # noqa: N818 (named for what's wrong)
    """A state path over Windows' limit while long paths are off: `what` and `fix` say so."""

    code = "state.path-too-long"

    def __init__(self, path: Path, length: int, limit: int) -> None:
        self.path, self.length, self.limit = path, length, limit
        self.what = (
            f"The state path {path} is {length} characters long, over Windows' limit of {limit}, "
            "and long paths aren't turned on for this system."
        )
        self.fix = (
            f"turn long paths on: in PowerShell as an administrator, run {TURN_ON}, or turn on "
            "the policy Computer Configuration > Administrative Templates > System > Filesystem > "
            "Enable Win32 long paths, then restart Windows. Or set a shorter paths.state."
        )
        super().__init__(self.what)


def name_problem(name: str) -> str | None:
    """Why `name` can't be a file's name on every system, or None when it can."""
    if name in ("", ".", ".."):
        return "it names no file"
    if bad := sorted(set(name) & FORBIDDEN):
        return f"Windows forbids {', '.join(repr(each) for each in bad)} in a name"
    if name[-1] in " .":
        return "Windows drops a space or a period at the end of a name"
    if (stem := name.split(".", 1)[0].rstrip(" ").upper()) in RESERVED:
        return f"Windows reserves the name {stem} for a device"
    return None


def state_path(folder: Path, name: str) -> Path:
    """`name` in `folder`, once it's checked: raises BadName for a name some system can't hold."""
    if (problem := name_problem(name)) is not None:
        raise BadName(f"{name!r} can't name a file on every system: {problem}.")
    return folder / name


def same_folder(one: Path, other: Path) -> bool:
    """Whether two paths name one folder, as the file system says. False when either is missing."""
    try:
        return os.path.samefile(one, other)
    except OSError:
        return False


def long_paths_enabled() -> bool:  # pragma: no cover - Windows only, covered by CI there
    """Whether LongPathsEnabled is 1 in the registry. True off Windows, which has no such limit."""
    if sys.platform != "win32":
        return True
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, LONG_PATHS_KEY) as key:
            value, kind = winreg.QueryValueEx(key, "LongPathsEnabled")
    except OSError:
        return False
    return kind == winreg.REG_DWORD and value == 1


def long_path_problem(
    folder: Path,
    ledger: Path,
    *,
    platform: str = sys.platform,
    enabled: Callable[[], bool] = long_paths_enabled,
) -> PathTooLong | None:
    """The longest path Horkos would use in `folder`, with `ledger`, over Windows' limit while long
    paths are off, or None. The registry is read only when a path is over the limit."""
    ledger_side = ledger.with_name(ledger.name + LONGEST_SUFFIX)
    checks = (
        (folder, FOLDER_LIMIT),
        (folder / LONGEST_NAME, FILE_LIMIT),
        (ledger_side, FILE_LIMIT),
    )
    return path_too_long(checks, platform=platform, enabled=enabled)


def path_too_long(
    checks: Iterable[tuple[Path, int]],
    *,
    platform: str = sys.platform,
    enabled: Callable[[], bool] = long_paths_enabled,
) -> PathTooLong | None:
    """The first of `checks`, each a path and its limit (FOLDER_LIMIT or FILE_LIMIT), over that
    limit on Windows while long paths are off, or None. The registry is read only when a path is
    over its limit. horkos.files checks its own longest paths with it."""
    if platform != "win32":
        return None
    for path, limit in checks:
        length = len(str(path.absolute()))
        if length > limit and not enabled():
            return PathTooLong(path.absolute(), length, limit)
    return None
