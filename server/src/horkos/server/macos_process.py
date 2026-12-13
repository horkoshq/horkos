"""On macOS, whether a process is the server holding a state folder's lock, through libproc, as
horkos.server.server_process explains. macOS lists no process's flock locks, so two facts stand in:

- one of the process's open files is server.lock, compared by device and inode: proc_pidinfo with
  PROC_PIDLISTFDS lists its descriptors, and proc_pidfdinfo with PROC_PIDFDVNODEPATHINFO gives each
  file's vinfo_stat;
- it started no later than server.json says it took the lock (proc_pidinfo with
  PROC_PIDTBSDINFO, pbi_start_tvsec), so a pid reused since is refused. server.json keeps whole
  seconds, so the start may be up to a second after.

The structures and constants are those of XNU's bsd/sys/proc_info.h, and the calls are
libproc.h's; test_server_process.py checks their sizes and offsets on every system. Sources,
checked 13 Dec 2026: https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/proc_info.h
and https://github.com/apple-oss-distributions/xnu/blob/main/libsyscall/wrappers/libproc/libproc.h
"""

import ctypes
import errno
import os
import sys
from datetime import datetime

PROC_PIDLISTFDS, PROC_PIDFDVNODEPATHINFO, PROC_PIDTBSDINFO, PROX_FDTYPE_VNODE = 1, 2, 3, 1
MAXCOMLEN, MAXPATHLEN = 16, 1024
c_uint32, c_uint64 = ctypes.c_uint32, ctypes.c_uint64
c_int32, c_int64 = ctypes.c_int32, ctypes.c_int64


class ProcFdInfo(ctypes.Structure):
    _fields_ = (("proc_fd", c_int32), ("proc_fdtype", c_uint32))


class ProcFileInfo(ctypes.Structure):
    _fields_ = (("fi_openflags", c_uint32), ("fi_status", c_uint32), ("fi_offset", c_int64),
                ("fi_type", c_int32), ("fi_guardflags", c_uint32))  # fmt: skip


class VinfoStat(ctypes.Structure):
    _fields_ = (
        ("vst_dev", c_uint32), ("vst_mode", ctypes.c_uint16), ("vst_nlink", ctypes.c_uint16),
        ("vst_ino", c_uint64), ("vst_uid", c_uint32), ("vst_gid", c_uint32),
        ("vst_times", c_int64 * 8), ("vst_size", c_int64), ("vst_blocks", c_int64),
        ("vst_blksize", c_int32), ("vst_flags", c_uint32), ("vst_gen", c_uint32),
        ("vst_rdev", c_uint32), ("vst_qspare", c_int64 * 2),
    )  # fmt: skip


class VnodeFdInfoWithPath(ctypes.Structure):
    """vnode_fdinfowithpath: proc_fileinfo, then vnode_info_path, whose vnode_info is vinfo_stat,
    vi_type, vi_pad and an fsid_t of two int32s, then the path."""

    _fields_ = (("pfi", ProcFileInfo), ("vi_stat", VinfoStat), ("vi_type", c_int32),
                ("vi_pad", c_int32), ("vi_fsid", c_int32 * 2),
                ("vip_path", ctypes.c_char * MAXPATHLEN))  # fmt: skip


class ProcBsdInfo(ctypes.Structure):
    _fields_ = (
        ("pbi_flags", c_uint32), ("pbi_status", c_uint32), ("pbi_xstatus", c_uint32),
        ("pbi_pid", c_uint32), ("pbi_ppid", c_uint32), ("pbi_uid", c_uint32),
        ("pbi_gid", c_uint32), ("pbi_ruid", c_uint32), ("pbi_rgid", c_uint32),
        ("pbi_svuid", c_uint32), ("pbi_svgid", c_uint32), ("rfu_1", c_uint32),
        ("pbi_comm", ctypes.c_char * MAXCOMLEN), ("pbi_name", ctypes.c_char * (2 * MAXCOMLEN)),
        ("pbi_nfiles", c_uint32), ("pbi_pgid", c_uint32), ("pbi_pjobc", c_uint32),
        ("e_tdev", c_uint32), ("e_tpgid", c_uint32), ("pbi_nice", c_int32),
        ("pbi_start_tvsec", c_uint64), ("pbi_start_tvusec", c_uint64),
    )  # fmt: skip


def macos_problem(  # pragma: no cover - macOS only, covered by CI there
    pid: int, lock: os.stat_result, started: datetime
) -> str | None:
    """Why `pid` isn't the process holding the lock file `lock` is since `started`, or None.
    Raises ProcessLookupError when it has ended, PermissionError when it's another user's."""
    if sys.platform == "win32":  # For the type checker: this runs on macOS only.
        return "libproc is macOS's"
    libproc = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
    pointer, c_int = ctypes.c_void_p, ctypes.c_int
    libproc.proc_pidinfo.argtypes = [c_int, c_int, c_uint64, pointer, c_int]
    libproc.proc_pidfdinfo.argtypes = [c_int, c_int, c_int, pointer, c_int]
    libproc.proc_pidinfo.restype = libproc.proc_pidfdinfo.restype = c_int
    info = ProcBsdInfo()
    if libproc.proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, ctypes.byref(info), ctypes.sizeof(info)) < (
        ctypes.sizeof(info)
    ):
        _raise_for(ctypes.get_errno(), pid)
        return "libproc can't read it"
    if info.pbi_uid != os.getuid():
        raise PermissionError(pid)
    if info.pbi_start_tvsec > started.timestamp() + 1:
        return "it started after the lock was taken"
    needed = libproc.proc_pidinfo(pid, PROC_PIDLISTFDS, 0, None, 0)
    fds = (ProcFdInfo * (needed // ctypes.sizeof(ProcFdInfo) + 16))()
    filled = libproc.proc_pidinfo(pid, PROC_PIDLISTFDS, 0, fds, ctypes.sizeof(fds))
    if needed <= 0 or filled <= 0:
        _raise_for(ctypes.get_errno(), pid)
        return "libproc can't list its open files"
    vnode, size = VnodeFdInfoWithPath(), ctypes.sizeof(VnodeFdInfoWithPath)
    for each in fds[: filled // ctypes.sizeof(ProcFdInfo)]:
        if each.proc_fdtype != PROX_FDTYPE_VNODE:
            continue
        flavor = PROC_PIDFDVNODEPATHINFO
        if libproc.proc_pidfdinfo(pid, each.proc_fd, flavor, ctypes.byref(vnode), size) < size:
            continue  # Closed meanwhile.
        found = vnode.vi_stat
        if (found.vst_dev, found.vst_ino) == (lock.st_dev & 0xFFFFFFFF, lock.st_ino):
            return None
    return "it doesn't have server.lock open"


def _raise_for(number: int, pid: int) -> None:  # pragma: no cover - macOS only
    if number == errno.ESRCH:
        raise ProcessLookupError(pid)
    if number == errno.EPERM:
        raise PermissionError(pid)
