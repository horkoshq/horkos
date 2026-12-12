"""Tests for scripts/deps_audit.py, with the tools replaced, so no network is used.
Run them with `just scripts-test`.
"""

from __future__ import annotations

import io
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import deps_audit


class FakeTools:
    """Answers each step with an exit code by the tool's name, and records the calls."""

    def __init__(self, codes: dict[str, int]) -> None:
        self.codes = codes
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], **options: Any) -> subprocess.CompletedProcess[bytes]:
        self.calls.append(argv)
        # The horkos step's argv also holds "audit", so it is matched first.
        name = next(word for word in ("check", "export", "pip-audit", "audit") if word in argv)
        if "stdout" in options:
            options["stdout"].write(b'{"advisories": {}}')
        return subprocess.CompletedProcess(argv, self.codes.get(name, 0))


def found(name: str) -> str:
    return f"/bin/{name}"


class TestAudit(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.object(deps_audit.shutil, "which", side_effect=found)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_runs_the_four_steps_in_order_with_the_level(self) -> None:
        tools = FakeTools({})
        self.assertEqual(deps_audit.audit("moderate", tools), 0)
        firsts = [call[:4] for call in tools.calls]
        server = str(deps_audit.SERVER)
        self.assertEqual(firsts[0], ["/bin/uv", "--directory", server, "export"])
        self.assertIn("pip-audit", tools.calls[1])
        self.assertEqual(tools.calls[2][:4], ["/bin/pnpm", "--dir", str(deps_audit.WEB), "audit"])
        self.assertEqual(tools.calls[2][-2:], ["--audit-level", "moderate"])
        self.assertEqual(tools.calls[3][5:8], ["horkos", "check", "audit"])

    def test_advisories_found_by_the_tools_do_not_stop_the_run(self) -> None:
        tools = FakeTools({"pip-audit": 1, "audit": 1})
        self.assertEqual(deps_audit.audit("low", tools), 0)
        self.assertEqual(len(tools.calls), 4)

    def test_horkos_decides_the_exit_code(self) -> None:
        self.assertEqual(deps_audit.audit("low", FakeTools({"check": 1})), 1)

    def test_a_failed_export_stops_the_run(self) -> None:
        tools = FakeTools({"export": 2})
        self.assertEqual(deps_audit.audit("low", tools), 2)
        self.assertEqual(len(tools.calls), 1)

    def test_the_reports_go_to_a_folder_deleted_at_the_end(self) -> None:
        tools = FakeTools({})
        deps_audit.audit("low", tools)
        report = Path(tools.calls[3][-1])
        self.assertEqual(report.name, "pnpm-audit.json")
        self.assertFalse(report.parent.exists())


class TestMain(unittest.TestCase):
    def test_a_missing_tool_exits_1(self) -> None:
        with (
            mock.patch.object(deps_audit.shutil, "which", return_value=None),
            mock.patch("sys.stderr", io.StringIO()) as err,
        ):
            self.assertEqual(deps_audit.main([]), 1)
        self.assertIn("uv is not installed or not on PATH", err.getvalue())

    def test_an_unknown_level_is_a_usage_error(self) -> None:
        with mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as caught:
            deps_audit.main(["--web-audit-level", "severe"])
        self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
