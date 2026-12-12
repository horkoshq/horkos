"""Tests for scripts/install-just.py, with no network: archives are built here, and each test
that installs patches the pinned checksum to match. Every target is covered on any system,
Windows ones included. Run them with `just scripts-test`.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import os
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "install-just.py"
spec = importlib.util.spec_from_file_location("install_just", SCRIPT)
assert spec is not None and spec.loader is not None
install_just = importlib.util.module_from_spec(spec)
sys.modules["install_just"] = install_just
spec.loader.exec_module(install_just)

InstallError = install_just.InstallError


def tar_gz(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def zip_bytes(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


class TestTargets(unittest.TestCase):
    def test_each_supported_system_has_its_release(self) -> None:
        cases = {
            ("Linux", "x86_64"): "x86_64-unknown-linux-musl",
            ("Linux", "aarch64"): "aarch64-unknown-linux-musl",
            ("Darwin", "x86_64"): "x86_64-apple-darwin",
            ("Darwin", "arm64"): "aarch64-apple-darwin",
            ("Windows", "AMD64"): "x86_64-pc-windows-msvc",
            ("Windows", "ARM64"): "aarch64-pc-windows-msvc",
        }
        for (system, machine), target in cases.items():
            with self.subTest(system=system, machine=machine):
                self.assertEqual(install_just.detect_target(system, machine), target)

    def test_an_unknown_system_names_the_other_ways_to_install(self) -> None:
        with self.assertRaisesRegex(InstallError, "no just release for FreeBSD on riscv64"):
            install_just.detect_target("FreeBSD", "riscv64")

    def test_windows_archives_are_zips(self) -> None:
        self.assertEqual(
            install_just.archive_name("1.59.0", "aarch64-pc-windows-msvc"),
            "just-1.59.0-aarch64-pc-windows-msvc.zip",
        )
        self.assertEqual(
            install_just.archive_name("1.59.0", "aarch64-apple-darwin"),
            "just-1.59.0-aarch64-apple-darwin.tar.gz",
        )


class TestPins(unittest.TestCase):
    def test_every_target_has_a_pinned_checksum(self) -> None:
        pinned = install_just.read_checksums()
        self.assertEqual(set(pinned), set(install_just.TARGETS.values()))

    def test_the_version_file_holds_one_version(self) -> None:
        self.assertRegex(install_just.read_version(), r"^\d+\.\d+\.\d+$")

    def test_malformed_files_name_the_line(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / ".just-checksums"
            path.write_text("# comment\n\nnot-a-sha  x86_64-apple-darwin\n", encoding="utf-8")
            with self.assertRaisesRegex(InstallError, r"\.just-checksums:3: expected"):
                install_just.read_checksums(path)
            path.write_text("1.59.0 extra\n", encoding="utf-8")
            with self.assertRaisesRegex(InstallError, "must hold one version"):
                install_just.read_version(path)

    def test_a_wrong_checksum_stops_the_install(self) -> None:
        with self.assertRaisesRegex(InstallError, "has SHA-256 .*, but .just-checksums pins"):
            install_just.verify(b"tampered", "just.tar.gz", "0" * 64)
        install_just.verify(b"ok", "just.tar.gz", hashlib.sha256(b"ok").hexdigest())


class TestExtract(unittest.TestCase):
    def test_only_the_binary_is_taken_from_a_tar_gz(self) -> None:
        data = tar_gz({"README.md": b"readme", "just": b"binary", "../evil": b"x"})
        self.assertEqual(install_just.extract_binary(data, "a.tar.gz", "just"), b"binary")

    def test_only_the_binary_is_taken_from_a_zip(self) -> None:
        data = zip_bytes({"just.exe": b"exe", "LICENSE": b"l"})
        self.assertEqual(install_just.extract_binary(data, "a.zip", "just.exe"), b"exe")

    def test_a_missing_binary_is_an_error(self) -> None:
        for name, data in (("a.zip", zip_bytes({})), ("a.tar.gz", tar_gz({"x/just": b"b"}))):
            with self.subTest(name), self.assertRaisesRegex(InstallError, "has no just"):
                install_just.extract_binary(data, name, "just")


class TestMain(unittest.TestCase):
    """The whole install from a local archive, with the checksum pinned to match it."""

    def setUp(self) -> None:
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def run_main(self, target: str, data: bytes, *extra: str) -> tuple[int, str, str]:
        archive = self.work / "archive"
        archive.write_bytes(data)
        pins = {target: hashlib.sha256(data).hexdigest()}
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(install_just, "read_checksums", return_value=pins),
            mock.patch.object(install_just, "check_version", return_value="just 9.9.9"),
            mock.patch("sys.stdout", out),
            mock.patch("sys.stderr", err),
        ):
            args = [str(self.work / "bin"), "--target", target, "--archive", str(archive)]
            code = install_just.main([*args, *extra])
        return code, out.getvalue(), err.getvalue()

    def test_installs_a_linux_build(self) -> None:
        code, out, _ = self.run_main("x86_64-unknown-linux-musl", tar_gz({"just": b"elf"}))
        self.assertEqual(code, 0)
        installed = self.work / "bin" / "just"
        self.assertEqual(installed.read_bytes(), b"elf")
        self.assertIn("just 9.9.9 installed at", out)
        if os.name == "posix":
            self.assertTrue(os.access(installed, os.X_OK))

    def test_installs_a_windows_build_as_just_exe(self) -> None:
        code, _, _ = self.run_main("aarch64-pc-windows-msvc", zip_bytes({"just.exe": b"pe"}))
        self.assertEqual(code, 0)
        self.assertEqual((self.work / "bin" / "just.exe").read_bytes(), b"pe")
        self.assertFalse((self.work / "bin" / ".just.exe.partial").exists())

    def test_a_target_without_a_pin_fails(self) -> None:
        with mock.patch.object(install_just, "read_checksums", return_value={}):
            code = install_just.main([str(self.work), "--target", "x86_64-apple-darwin"])
        self.assertEqual(code, 1)

    def test_a_tampered_archive_installs_nothing(self) -> None:
        archive = self.work / "archive"
        archive.write_bytes(tar_gz({"just": b"elf"}))
        pins = {"x86_64-apple-darwin": "0" * 64}
        with (
            mock.patch.object(install_just, "read_checksums", return_value=pins),
            mock.patch("sys.stderr", io.StringIO()) as err,
        ):
            args = [str(self.work / "bin"), "--target", "x86_64-apple-darwin"]
            code = install_just.main([*args, "--archive", str(archive)])
        self.assertEqual(code, 1)
        self.assertIn("pins 000", err.getvalue())
        self.assertFalse((self.work / "bin").exists())


class TestDownload(unittest.TestCase):
    def test_retries_after_a_network_error(self) -> None:
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = b"archive"
        failures = [OSError("reset"), OSError("reset"), response]
        with (
            mock.patch.object(install_just.urllib.request, "urlopen", side_effect=failures),
            mock.patch.object(install_just.time, "sleep") as sleep,
        ):
            self.assertEqual(install_just.download("https://example.com/a"), b"archive")
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [2, 4])

    def test_gives_up_after_the_last_attempt(self) -> None:
        with (
            mock.patch.object(install_just.urllib.request, "urlopen", side_effect=OSError("down")),
            mock.patch.object(install_just.time, "sleep"),
            self.assertRaisesRegex(InstallError, "pass it with --archive"),
        ):
            install_just.download("https://example.com/a")


if __name__ == "__main__":
    unittest.main()
