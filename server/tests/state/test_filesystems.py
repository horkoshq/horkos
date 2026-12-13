"""filesystems.py: the network file system warning, from mountinfo, a UNC path, or a faked type."""

import sys
from pathlib import Path

import pytest

from horkos.state import filesystems, network_warning
from horkos.state.filesystems import file_system_type, is_unc, mount_type

MOUNTINFO = """\
22 1 8:2 / / rw,relatime shared:1 - ext4 /dev/sda2 rw
40 22 0:35 / /home rw,relatime shared:20 - btrfs /dev/sda3 rw
61 40 0:52 / /home/dana/shared rw,relatime shared:30 - nfs4 files:/export/dana rw,vers=4.2
62 40 0:53 / /home/dana/Team\\040Drive rw,relatime shared:31 - cifs //files/team rw
63 22 0:54 / /mnt rw - ext4 /dev/sdb1 rw
64 22 0:55 / /mnt rw - fuse.sshfs dana@build:/srv rw,user_id=1000
a broken line
65 22 0:56 / /odd rw no-separator ext4
66 22 0:57 / /cut rw -
"""


@pytest.mark.parametrize(
    ("folder", "kind"),
    [
        ("/var/lib/horkos", "ext4"),
        ("/home/dana/horkos-state", "btrfs"),
        ("/home/dana/shared", "nfs4"),
        ("/home/dana/shared/acme/state", "nfs4"),
        ("/home/dana/sharedness", "btrfs"),  # a sibling whose name starts the same
        ("/home/dana/Team Drive/state", "cifs"),  # \040 in mountinfo is a space
        ("/mnt/state", "fuse.sshfs"),  # two mounts on one point: the later one is on top
        ("/odd/state", "ext4"),  # its own line has no type, so the root's counts
    ],
)
def test_the_longest_mount_point_holding_the_folder_decides(folder: str, kind: str) -> None:
    assert mount_type(MOUNTINFO, Path(folder)) == kind


def test_no_mount_holds_the_folder() -> None:
    assert mount_type("40 22 0:35 / /home rw - btrfs /dev/sda3 rw\n", Path("/srv")) is None


@pytest.mark.parametrize(
    ("folder", "unc"),
    [
        ("\\\\files\\team\\horkos", True),
        ("//files/team/horkos", True),
        ("\\\\?\\UNC\\files\\team\\horkos", True),
        ("\\\\?\\C:\\horkos", False),
        ("\\\\.\\C:\\horkos", False),
        ("C:\\Users\\dana\\horkos", False),
        ("horkos\\state", False),
    ],
)
def test_unc_paths(folder: str, unc: bool) -> None:
    assert is_unc(folder) is unc


def fake_type(monkeypatch: pytest.MonkeyPatch, kind: str | None) -> None:
    """Make every folder seem to be on a file system of type `kind`."""

    def faked(folder: Path) -> str | None:
        return kind

    monkeypatch.setattr(filesystems, "file_system_type", faked)


@pytest.mark.parametrize("kind", ["nfs", "nfs4", "cifs", "smb3", "smb", "fuse.sshfs"])
def test_a_network_file_system_gets_the_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    fake_type(monkeypatch, kind)
    assert network_warning(tmp_path) == (
        f"The state folder {tmp_path} is on a network file system ({kind}), where the lock that "
        "keeps a second server out may not hold. Keep the state folder on a local disk."
    )


@pytest.mark.parametrize("kind", ["ext4", "apfs", "tmpfs", None])
def test_a_local_or_unknown_file_system_gets_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str | None
) -> None:
    fake_type(monkeypatch, kind)
    assert network_warning(tmp_path) is None


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux's /proc/self/mountinfo")
def test_linux_reads_this_process_mountinfo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kind = file_system_type(tmp_path)
    assert kind is not None
    assert kind not in filesystems.NETWORK_TYPES
    monkeypatch.setattr(filesystems, "MOUNTINFO", tmp_path / "missing")
    assert file_system_type(tmp_path) is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows paths")
def test_windows_reads_a_unc_path() -> None:
    assert file_system_type(Path("\\\\files\\team\\horkos")) == "smb"
    assert file_system_type(Path("C:\\horkos")) is None


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS")
def test_macos_has_no_check(tmp_path: Path) -> None:
    assert file_system_type(tmp_path) is None
