"""Tests for scripts/install-age.py, with no network: archives are built here, and each test
that installs patches the pinned checksums to match. Every target is covered on any system,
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

SCRIPT = Path(__file__).resolve().parent.parent / "install-age.py"
spec = importlib.util.spec_from_file_location("install_age", SCRIPT)
assert spec is not None and spec.loader is not None
install_age = importlib.util.module_from_spec(spec)
sys.modules["install_age"] = install_age
spec.loader.exec_module(install_age)

InstallError = install_age.InstallError
PROGRAMS = {"age/age": b"age", "age/age-keygen": b"keygen", "age/age-plugin-batchpass": b"plugin"}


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
            ("Linux", "x86_64"): "linux-amd64",
            ("Linux", "aarch64"): "linux-arm64",
            ("Darwin", "x86_64"): "darwin-amd64",
            ("Darwin", "arm64"): "darwin-arm64",
            ("Windows", "AMD64"): "windows-amd64",
            ("Windows", "ARM64"): "windows-arm64",
        }
        for (system, machine), target in cases.items():
            with self.subTest(system=system, machine=machine):
                self.assertEqual(install_age.detect_target(system, machine), target)

    def test_an_unknown_system_names_the_other_ways_to_install(self) -> None:
        with self.assertRaisesRegex(InstallError, "no age release for FreeBSD on riscv64"):
            install_age.detect_target("FreeBSD", "riscv64")

    def test_windows_archives_are_zips(self) -> None:
        self.assertEqual(install_age.archive_name("v1.4.0", "windows-arm64"),
                         "age-v1.4.0-windows-arm64.zip")  # fmt: skip
        self.assertEqual(install_age.archive_name("v1.4.0", "darwin-arm64"),
                         "age-v1.4.0-darwin-arm64.tar.gz")  # fmt: skip


class TestPins(unittest.TestCase):
    def test_every_target_has_a_pinned_checksum_and_one_version(self) -> None:
        version, pinned = install_age.read_pins()
        self.assertEqual(set(pinned), set(install_age.TARGETS.values()))
        self.assertRegex(version, r"^v\d+\.\d+\.\d+$")

    def test_malformed_files_name_the_line(self) -> None:
        with tempfile.TemporaryDirectory() as work:
            version, checksums = Path(work) / ".age-version", Path(work) / ".age-checksums"
            version.write_text("v1.4.0\n", encoding="utf-8")
            checksums.write_text("# comment\n\nnot-a-sha  linux-amd64\n", encoding="utf-8")
            with self.assertRaisesRegex(InstallError, r"\.age-checksums:3: expected"):
                install_age.read_pins(version, checksums)
            version.write_text("1.4.0\n", encoding="utf-8")
            with self.assertRaisesRegex(InstallError, "must hold one version"):
                install_age.read_pins(version, checksums)


class TestExtract(unittest.TestCase):
    def test_only_the_named_program_is_taken(self) -> None:
        data = tar_gz({**PROGRAMS, "age/LICENSE": b"l", "../evil": b"x"})
        self.assertEqual(install_age.extract(data, "a.tar.gz", "age-keygen"), b"keygen")
        data = zip_bytes({"age/age.exe": b"exe", "age/LICENSE": b"l"})
        self.assertEqual(install_age.extract(data, "a.zip", "age.exe"), b"exe")

    def test_a_missing_program_is_an_error(self) -> None:
        for name, data in (("a.zip", zip_bytes({})), ("a.tar.gz", tar_gz({"age": b"top"}))):
            with self.subTest(name), self.assertRaisesRegex(InstallError, "has no age/age"):
                install_age.extract(data, name, "age")


class TestMain(unittest.TestCase):
    """The whole install from a local archive, with the checksum pinned to match it."""

    def setUp(self) -> None:
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def run_main(self, target: str, data: bytes, pin: str | None = None) -> tuple[int, str, str]:
        archive = self.work / "archive"
        archive.write_bytes(data)
        pins = ("v9.9.9", {target: pin or hashlib.sha256(data).hexdigest()})
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(install_age, "read_pins", return_value=pins),
            mock.patch.object(install_age, "check_version", return_value="v9.9.9"),
            mock.patch("sys.stdout", out),
            mock.patch("sys.stderr", err),
        ):
            args = [str(self.work / "bin"), "--target", target, "--archive", str(archive)]
            code = install_age.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_installs_the_three_programs(self) -> None:
        code, out, _ = self.run_main("linux-amd64", tar_gz(PROGRAMS))
        self.assertEqual(code, 0)
        self.assertIn("age v9.9.9 installed at", out)
        for name, data in PROGRAMS.items():
            installed = self.work / "bin" / name.removeprefix("age/")
            self.assertEqual(installed.read_bytes(), data)
            if os.name == "posix":
                self.assertTrue(os.access(installed, os.X_OK))

    def test_installs_a_windows_build_as_exe_files(self) -> None:
        exes = {f"{name}.exe": data for name, data in PROGRAMS.items()}
        code, _, _ = self.run_main("windows-arm64", zip_bytes(exes))
        self.assertEqual(code, 0)
        self.assertEqual((self.work / "bin" / "age-plugin-batchpass.exe").read_bytes(), b"plugin")
        self.assertFalse((self.work / "bin" / ".age.exe.partial").exists())

    def test_a_tampered_archive_installs_nothing(self) -> None:
        code, _, err = self.run_main("darwin-arm64", tar_gz(PROGRAMS), pin="0" * 64)
        self.assertEqual(code, 1)
        self.assertIn("pins 000", err)
        self.assertFalse((self.work / "bin").exists())

    def test_a_target_without_a_pin_fails(self) -> None:
        with (
            mock.patch.object(install_age, "read_pins", return_value=("v1.4.0", {})),
            mock.patch("sys.stderr", io.StringIO()) as err,
        ):
            code = install_age.main([str(self.work), "--target", "linux-amd64"])
        self.assertEqual(code, 1)
        self.assertIn("pins no checksum for linux-amd64", err.getvalue())

    def test_a_program_that_prints_another_version_fails(self) -> None:
        fake = self.work / "age"
        with mock.patch.object(install_age.subprocess, "run") as run:
            run.return_value.stdout = "v1.3.2\n"
            with self.assertRaisesRegex(InstallError, "printed 'v1.3.2', not 'v1.4.0'"):
                install_age.check_version(fake, "v1.4.0")
            run.side_effect = OSError("exec format error")
            with self.assertRaisesRegex(InstallError, "does not run on this system"):
                install_age.check_version(fake, "v1.4.0")


class TestDownload(unittest.TestCase):
    def test_retries_after_a_network_error_then_gives_up(self) -> None:
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = b"archive"
        failures = [OSError("reset"), OSError("reset"), response]
        with (
            mock.patch.object(install_age.urllib.request, "urlopen", side_effect=failures),
            mock.patch.object(install_age.time, "sleep") as sleep,
        ):
            self.assertEqual(install_age.download("https://example.com/a"), b"archive")
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [2, 4])
        with (
            mock.patch.object(install_age.urllib.request, "urlopen", side_effect=OSError("down")),
            mock.patch.object(install_age.time, "sleep"),
            self.assertRaisesRegex(InstallError, "pass it with --archive"),
        ):
            install_age.download("https://example.com/a")


if __name__ == "__main__":
    unittest.main()
