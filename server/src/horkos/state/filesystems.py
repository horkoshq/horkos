"""The warning for a state folder on a network file system, where the lock may protect nothing.

Over NFS, flock is emulated with byte-range locks, and with `local_lock` or `nolock` it holds
only against processes on the same client. Over SMB, Linux before 5.5 doesn't pass flock to the
server at all. SQLite warns that network file systems, NFS above all, have bugs in their locking
that corrupt databases. So a state folder belongs on a local disk. Sources, checked 12 Dec 2026:
https://man7.org/linux/man-pages/man2/flock.2.html, https://man7.org/linux/man-pages/man5/nfs.5.html
and https://www.sqlite.org/howtocorrupt.html.

It's a warning, never a refusal: a mistaken guess must not block a setup that works.

- Linux: the type of the mount that holds the folder, from /proc/self/mountinfo, whose fields are
  documented in proc_pid_mountinfo(5), with spaces and the like escaped as getmntent(3) says.
- Windows: a UNC path, `\\\\server\\share\\...`, as pathlib reads its drive.
- macOS: no check. The type is in statfs(2)'s f_fstypename, which Python's os.statvfs doesn't
  give, and reading the C struct by hand isn't reliable across versions.
"""

import re
import sys
from pathlib import Path, PureWindowsPath

NETWORK_TYPES = frozenset(
    {
        "nfs",
        "nfs4",
        "cifs",
        "smb",
        "smb3",
        "smbfs",
        "ncpfs",
        "afs",
        "ceph",
        "glusterfs",
        "fuse.sshfs",
    }
)
"""File system types that live on another machine: Linux's names, and "smb" for a UNC path."""
MOUNTINFO = Path("/proc/self/mountinfo")
_ESCAPE = re.compile(r"\\([0-7]{3})")


def mount_type(mountinfo: str, folder: Path) -> str | None:
    """The type of the mount `folder` is on, from mountinfo's text, or None if none holds it.
    The longest mount point that holds the folder wins; on a tie, the later mount, on top."""
    found: tuple[int, str] | None = None
    for line in mountinfo.splitlines():
        fields = line.split(" ")
        try:
            kind = fields[fields.index("-", 6) + 1]
        except (ValueError, IndexError):
            continue
        point = Path(_ESCAPE.sub(lambda match: chr(int(match[1], 8)), fields[4]))
        if folder.is_relative_to(point) and (found is None or len(point.parts) >= found[0]):
            found = (len(point.parts), kind)
    return found[1] if found else None


def is_unc(folder: str) -> bool:
    r"""Whether `folder` is a UNC path, on a share: `\\host\share` or `\\?\UNC\host\share`."""
    drive = PureWindowsPath(folder).drive
    if drive.upper().startswith("\\\\?\\UNC\\"):
        return True
    return drive.startswith("\\\\") and not drive.startswith(("\\\\?\\", "\\\\.\\"))


def file_system_type(folder: Path) -> str | None:
    """The network file system `folder` is on, as far as this system can tell, or None."""
    if sys.platform == "win32":  # pragma: no cover - Windows only, covered by CI there
        return "smb" if is_unc(str(folder.absolute())) else None
    if not sys.platform.startswith("linux"):  # pragma: no cover - macOS, covered by CI there
        return None
    try:
        text = MOUNTINFO.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return mount_type(text, folder.resolve())


def network_warning(folder: Path) -> str | None:
    """The warning to log when `folder` is on a network file system, or None."""
    kind = file_system_type(folder)
    if kind not in NETWORK_TYPES:
        return None
    return (
        f"The state folder {folder} is on a network file system ({kind}), where the lock that "
        "keeps a second server out may not hold. Keep the state folder on a local disk."
    )
