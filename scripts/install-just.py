#!/usr/bin/env python3
"""Install just, the task runner, at the version in .just-version, into the given directory.

    uv run --no-project python scripts/install-just.py <install-directory>

It downloads the release archive for this system from GitHub, checks it against the SHA-256
pinned in .just-checksums before it installs anything, extracts only the just binary, and runs
`just --version`. CI, the dev container and contributors all install just with it. Standard
library only, so it runs the same on Linux, macOS and Windows, on x86_64 and aarch64.

Options:
  --target TARGET   install the build for this release target instead of the one for this
                    system, such as x86_64-pc-windows-msvc on Windows on Arm under emulation.
                    The build must run here: the script checks `just --version` at the end.
  --archive PATH    install from an archive already downloaded, after the same checksum check,
                    for machines that can't reach GitHub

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
VERSION_FILE = ROOT / ".just-version"
CHECKSUMS_FILE = ROOT / ".just-checksums"
RELEASES = "https://github.com/casey/just/releases/download"
ATTEMPTS = 3
TIMEOUT_SECONDS = 60

# (platform.system(), platform.machine() in lower case) to the release target.
TARGETS = {
    ("linux", "x86_64"): "x86_64-unknown-linux-musl",
    ("linux", "amd64"): "x86_64-unknown-linux-musl",
    ("linux", "aarch64"): "aarch64-unknown-linux-musl",
    ("linux", "arm64"): "aarch64-unknown-linux-musl",
    ("darwin", "x86_64"): "x86_64-apple-darwin",
    ("darwin", "arm64"): "aarch64-apple-darwin",
    ("windows", "amd64"): "x86_64-pc-windows-msvc",
    ("windows", "x86_64"): "x86_64-pc-windows-msvc",
    ("windows", "arm64"): "aarch64-pc-windows-msvc",
}


class InstallError(Exception):
    """Stops the install. The message says what went wrong and how to fix it."""


def read_version(path: Path = VERSION_FILE) -> str:
    version = path.read_text(encoding="utf-8").strip()
    if not version or any(char.isspace() for char in version):
        raise InstallError(f"{path.name} must hold one version, such as 1.59.0.")
    return version


def is_sha256(text: str) -> bool:
    return len(text) == 64 and all(char in "0123456789abcdef" for char in text)


def read_checksums(path: Path = CHECKSUMS_FILE) -> dict[str, str]:
    """Each target's pinned SHA-256, from lines `<sha256>  <target>`."""
    checksums: dict[str, str] = {}
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2 or not is_sha256(parts[0]):
            raise InstallError(f"{path.name}:{number}: expected '<sha256>  <target>'.")
        checksums[parts[1]] = parts[0]
    return checksums


def detect_target(system: str, machine: str) -> str:
    target = TARGETS.get((system.lower(), machine.lower()))
    if target is None:
        raise InstallError(
            f"there is no just release for {system} on {machine} in this script. Install just "
            "another way: https://just.systems/man/en/packages.html"
        )
    return target


def archive_name(version: str, target: str) -> str:
    extension = "zip" if "windows" in target else "tar.gz"
    return f"just-{version}-{target}.{extension}"


def download(url: str) -> bytes:
    """The body at `url`, trying again with a growing pause after a network error."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
                return response.read()
        except OSError as error:
            if attempt == ATTEMPTS:
                raise InstallError(
                    f"could not download {url}: {error}. Check the network, or download the "
                    "archive yourself and pass it with --archive."
                ) from error
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def verify(data: bytes, name: str, expected: str) -> None:
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise InstallError(
            f"{name} has SHA-256 {actual}, but {CHECKSUMS_FILE.name} pins {expected}. If you "
            f"changed {VERSION_FILE.name}, update {CHECKSUMS_FILE.name} to match."
        )


def extract_binary(data: bytes, name: str, binary: str) -> bytes:
    """The bytes of `binary` at the top of the archive. Nothing else is extracted."""
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            try:
                return archive.read(binary)
            except KeyError:
                pass
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            try:
                member = archive.getmember(binary)
            except KeyError:
                member = None
            if member is not None and member.isfile():
                handle = archive.extractfile(member)
                if handle is not None:
                    return handle.read()
    raise InstallError(f"{name} has no {binary} at its top level.")


def install(binary_data: bytes, directory: Path, binary: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / binary
    partial = directory / f".{binary}.partial"
    partial.write_bytes(binary_data)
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
    if output != f"just {version}":
        raise InstallError(f"{path} --version printed {output!r}, not 'just {version}'.")
    return output


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="install-just.py", description="Install the just version in .just-version."
    )
    parser.add_argument("directory", type=Path, help="where to put just, such as ~/.local/bin")
    parser.add_argument("--target", help="the release target, instead of this system's")
    parser.add_argument("--archive", type=Path, help="a downloaded archive to install from")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    try:
        version = read_version()
        checksums = read_checksums()
        target = args.target or detect_target(platform.system(), platform.machine())
        if target not in checksums:
            raise InstallError(f"{CHECKSUMS_FILE.name} pins no checksum for {target}.")
        name = archive_name(version, target)
        if args.archive is not None:
            data = args.archive.read_bytes()
        else:
            data = download(f"{RELEASES}/{version}/{name}")
        verify(data, name, checksums[target])
        binary = "just.exe" if "windows" in target else "just"
        path = install(extract_binary(data, name, binary), args.directory.expanduser(), binary)
        print(f"{check_version(path, version)} installed at {path}")
    except (InstallError, OSError) as error:
        print(f"install-just.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
