#!/usr/bin/env python3
"""Install age, the encryption tool encrypted backups use, at the version in .age-version.

    uv run --no-project python scripts/install-age.py <install-directory>

Horkos runs the age CLI from the PATH for `horkos backup --encrypt` and `--to`. CI installs it
with this script, so the backup encryption tests run on Linux, macOS and Windows. It downloads
the release archive for this system from GitHub, checks it against the SHA-256 pinned in
.age-checksums before it installs anything, extracts only age, age-keygen and
age-plugin-batchpass, and runs `age --version`. Standard library only.

Options:
  --target TARGET   install the build for this release target, such as windows-amd64, instead
                    of the one for this system. The build must run here: the script checks it.
  --archive PATH    install from an archive already downloaded, after the same checksum check

Exit codes: 0 installed, 1 failed (download, checksum, unknown system), 2 usage.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import platform
import stat
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / ".age-version"
CHECKSUMS_FILE = ROOT / ".age-checksums"
RELEASES = "https://github.com/FiloSottile/age/releases/download"
PROGRAMS = ("age", "age-keygen", "age-plugin-batchpass")
ATTEMPTS = 3
TIMEOUT_SECONDS = 60

# (platform.system(), platform.machine() in lower case) to the release's system name.
TARGETS = {
    ("linux", "x86_64"): "linux-amd64",
    ("linux", "amd64"): "linux-amd64",
    ("linux", "aarch64"): "linux-arm64",
    ("linux", "arm64"): "linux-arm64",
    ("darwin", "x86_64"): "darwin-amd64",
    ("darwin", "arm64"): "darwin-arm64",
    ("windows", "amd64"): "windows-amd64",
    ("windows", "x86_64"): "windows-amd64",
    ("windows", "arm64"): "windows-arm64",
}


class InstallError(Exception):
    """Stops the install. The message says what went wrong and how to fix it."""


def read_pins(version_file: Path = VERSION_FILE, checksums_file: Path = CHECKSUMS_FILE,
              ) -> tuple[str, dict[str, str]]:  # fmt: skip
    """The pinned version, and each target's SHA-256 from lines `<sha256>  <target>`."""
    version = version_file.read_text(encoding="utf-8").strip()
    if not version.startswith("v") or any(char.isspace() for char in version):
        raise InstallError(f"{version_file.name} must hold one version, such as v1.4.0.")
    checksums: dict[str, str] = {}
    for number, raw in enumerate(checksums_file.read_text(encoding="utf-8").splitlines(), 1):
        parts = raw.split("#", 1)[0].split()
        if not parts:
            continue
        digest = parts[0]
        if len(parts) != 2 or len(digest) != 64 or set(digest) - set("0123456789abcdef"):
            raise InstallError(f"{checksums_file.name}:{number}: expected '<sha256>  <target>'.")
        checksums[parts[1]] = digest
    return version, checksums


def detect_target(system: str, machine: str) -> str:
    target = TARGETS.get((system.lower(), machine.lower()))
    if target is None:
        raise InstallError(f"there is no age release for {system} on {machine} in this script. "
                           "Install age another way: https://github.com/FiloSottile/age#installation")  # fmt: skip
    return target


def archive_name(version: str, target: str) -> str:
    return f"age-{version}-{target}." + ("zip" if target.startswith("windows") else "tar.gz")


def download(url: str) -> bytes:
    """The body at `url`, trying again with a growing pause after a network error."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
                return response.read()
        except OSError as error:
            if attempt == ATTEMPTS:
                raise InstallError(f"could not download {url}: {error}. Download it yourself "
                                   "and pass it with --archive.") from error  # fmt: skip
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def extract(data: bytes, name: str, program: str) -> bytes:
    """The bytes of age/`program` in the archive. Nothing else is extracted."""
    wanted = f"age/{program}"
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if wanted in archive.namelist():
                return archive.read(wanted)
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            member = next((m for m in archive.getmembers() if m.name == wanted), None)
            handle = archive.extractfile(member) if member is not None and member.isfile() else None
            if handle is not None:
                return handle.read()
    raise InstallError(f"{name} has no {wanted}.")


def install(data: bytes, directory: Path, program: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target, partial = directory / program, directory / f".{program}.partial"
    partial.write_bytes(data)
    partial.chmod(partial.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    os.replace(partial, target)
    return target


def check_version(path: Path, version: str) -> str:
    try:
        output = subprocess.run(  # noqa: S603
            [str(path), "--version"], capture_output=True, text=True, check=False, timeout=60
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        raise InstallError(f"{path} does not run on this system: {error}") from error
    if output != version:
        raise InstallError(f"{path} --version printed {output!r}, not {version!r}.")
    return output


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="install-age.py", description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path, help="where to put age, such as ~/.local/bin")
    parser.add_argument("--target", help="the release target, instead of this system's")
    parser.add_argument("--archive", type=Path, help="a downloaded archive to install from")
    args = parser.parse_args(argv)
    try:
        version, checksums = read_pins()
        target = args.target or detect_target(platform.system(), platform.machine())
        if target not in checksums:
            raise InstallError(f"{CHECKSUMS_FILE.name} pins no checksum for {target}.")
        name = archive_name(version, target)
        data = args.archive.read_bytes() if args.archive else download(f"{RELEASES}/{version}/{name}")
        if (actual := hashlib.sha256(data).hexdigest()) != checksums[target]:
            raise InstallError(f"{name} has SHA-256 {actual}, but {CHECKSUMS_FILE.name} pins "
                               f"{checksums[target]}.")  # fmt: skip
        suffix = ".exe" if target.startswith("windows") else ""
        folder = args.directory.expanduser()
        paths = [install(extract(data, name, p + suffix), folder, p + suffix) for p in PROGRAMS]
        print(f"age {check_version(paths[0], version)} installed at {folder}")
    except (InstallError, OSError) as error:
        print(f"install-age.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
