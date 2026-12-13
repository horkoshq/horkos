r"""The standard state root: the folder, in the place each system expects, that holds the state
folder of every project that doesn't set paths.state.

| System  | Root                                                    |
| ------- | ------------------------------------------------------- |
| Linux   | $XDG_STATE_HOME/horkos, or ~/.local/state/horkos        |
| macOS   | ~/Library/Application Support/Horkos                    |
| Windows | %LOCALAPPDATA%\Horkos\State, from the Known Folder API  |

HORKOS_STATE_HOME names another root on any system, for tests and portable setups.

- Linux: XDG_STATE_HOME holds "state data that should persist between (application) restarts, but
  that is not important or portable enough to the user that it should be stored in
  $XDG_DATA_HOME", such as "actions history". A ledger is that: the room's own record, on this
  machine. When it's unset, empty or relative, "a default equal to $HOME/.local/state should be
  used": "If an implementation encounters a relative path in any of these variables it should
  consider the path invalid and ignore it." Source, checked 12 Dec 2026:
  https://specifications.freedesktop.org/basedir-spec/latest/
- macOS: Application Support is for "all app data files except those associated with the user's
  documents", in "a custom subdirectory whose name is that of your app's bundle identifier or
  your company". Caches would be wrong: those are files an app "can re-create easily". Source,
  checked 12 Dec 2026: https://developer.apple.com/library/archive/documentation/FileManagement/
  Conceptual/FileSystemProgrammingGuide/FileSystemOverview/FileSystemOverview.html
- Windows: FOLDERID_LocalAppData, {F1B32785-6FBA-4FCF-9D55-7B8E7F157091}, "a data repository for
  local (nonroaming) applications", not RoamingAppData: a ledger is large, and belongs to this
  machine. Microsoft says to use "the local app data store for data that it does not make sense to
  roam and for large data sets", and "For new code, always use SHGetKnownFolderPath with
  KNOWNFOLDERID constants": the CSIDL values "supersede the use of environment variables". So
  %LOCALAPPDATA% is only the fallback, for when the call fails, and only when it's absolute; last
  comes AppData\Local in the home folder, its default place. Sources, checked 12 Dec
  2026: https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid,
  https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shgetknownfolderpath,
  https://learn.microsoft.com/en-us/windows/win32/shell/known-folders,
  https://learn.microsoft.com/en-us/windows/win32/shell/csidl and
  https://learn.microsoft.com/en-us/windows/apps/develop/data/store-and-retrieve-app-data

The root and any folder above it that Horkos makes are owner-only, 0700, as the XDG spec asks
("an attempt should be made to create it with permission 0700"), and a folder that already exists
keeps its permissions. On Windows the mode is ignored: the root is in the user's profile folder,
and inherits that folder's default protection.
platformdirs (MIT) gives the same folders, but as %LOCALAPPDATA%\<author>\<app> on Windows, and
this module is the whole of what Horkos needs from it, with no dependency to pin.
"""

import os
import sys
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path, PurePosixPath, PureWindowsPath

STATE_HOME = "HORKOS_STATE_HOME"
"""The tool setting that names another root."""
LOCAL_APP_DATA = uuid.UUID("F1B32785-6FBA-4FCF-9D55-7B8E7F157091")
"""FOLDERID_LocalAppData."""


def known_local_app_data() -> str | None:  # pragma: no cover - Windows only, covered by CI there
    """FOLDERID_LocalAppData from SHGetKnownFolderPath, or None when the call fails. The string
    it returns is freed with CoTaskMemFree "whether SHGetKnownFolderPath succeeds or not"."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    shell32, ole32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32")
    guid = (ctypes.c_char * 16).from_buffer_copy(LOCAL_APP_DATA.bytes_le)
    path = ctypes.c_wchar_p()
    get = shell32.SHGetKnownFolderPath
    get.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE, ctypes.c_void_p]
    get.restype = ctypes.c_long  # An HRESULT: 0 is S_OK.
    try:
        return path.value if get(ctypes.byref(guid), 0, None, ctypes.byref(path)) == 0 else None
    finally:
        ole32.CoTaskMemFree(path)


def standard_root(
    environ: Mapping[str, str] | None = None,
    *,
    home: Path | None = None,
    platform: str = sys.platform,
    known_folder: Callable[[], str | None] = known_local_app_data,
) -> Path:
    """The standard state root on `platform`, as the module docstring says. Nothing is made."""
    env = os.environ if environ is None else environ
    if given := env.get(STATE_HOME, ""):
        return Path(given).absolute()
    home = Path.home() if home is None else home
    if platform == "win32":
        local = known_folder() or env.get("LOCALAPPDATA", "")
        base = Path(local) if PureWindowsPath(local).is_absolute() else home / "AppData" / "Local"
        return base / "Horkos" / "State"
    if platform == "darwin":
        return home / "Library" / "Application Support" / "Horkos"
    xdg = env.get("XDG_STATE_HOME", "")
    base = Path(xdg) if PurePosixPath(xdg).is_absolute() else home / ".local" / "state"
    return base / "horkos"


def make_private(folder: Path) -> Path:
    """Make `folder` and any missing folder above it, each owner-only (0700), leaving the mode of
    those that exist alone. Returns `folder`."""
    missing = [each for each in (folder, *folder.parents) if not each.exists()]
    for each in reversed(missing):
        each.mkdir(mode=0o700, exist_ok=True)
    return folder
