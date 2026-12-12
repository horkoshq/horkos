"""Tests for scripts/repo_settings.py: reading gh's output, and the modes on a fake gh.

The fake serves JSON recorded from the GitHub API in fixtures/ and records every write, so no
test calls GitHub. Run them with `just scripts-test`.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import repo_settings
from repo_settings_model import REPOSITORY_FILE, SettingsError, dump

FIXTURES = Path(__file__).resolve().parent / "fixtures"
RULESET_ID = 29294254
SHA = "6906e58868a35a94035213048b3b16af733ba805"


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeGh(repo_settings.Gh):
    """Answers from the recorded responses, and applies each write to them, as GitHub would."""

    def __init__(self) -> None:
        super().__init__("horkoshq/horkos", "gh")
        self.repository = fixture("repository.json")
        self.ruleset = fixture("ruleset-29294254.json")
        self.toggles = {
            "vulnerability-alerts": True,
            "automated-security-fixes": True,
            "private-vulnerability-reporting": True,
        }
        self.writes: list[tuple[str, str]] = []

    def request(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        if method != "GET":
            self.writes.append((method, path))
        if path == "" and method == "GET":
            return 200, copy.deepcopy(self.repository)
        if path == f"rulesets/{RULESET_ID}" and method == "GET":
            return 200, copy.deepcopy(self.ruleset)
        if path == f"rulesets/{RULESET_ID}" and method == "PUT":
            self.ruleset.update(body)
            return 200, self.ruleset
        if path == "vulnerability-alerts" and method == "GET":
            return (204 if self.toggles[path] else 404), None
        if path in self.toggles and method == "GET":
            return 200, {"enabled": self.toggles[path], "paused": False}
        if path in self.toggles:
            self.toggles[path] = method == "PUT"
            return 204, None
        if path == "" and method == "PATCH":
            self.repository.update({k: v for k, v in body.items() if k != "security_and_analysis"})
            return 200, self.repository
        return 404, {"message": "Not Found"}

    def paginate(self, path: str) -> list[Any]:
        if path.startswith("rulesets?"):
            return fixture("rulesets.json")
        if path.startswith("pulls?"):
            return fixture("pulls.json")
        if path.startswith(f"commits/{SHA}/check-runs"):
            return fixture("check-runs.json")
        raise AssertionError(f"unexpected paginate {path}")


class TtyInput(io.StringIO):
    def isatty(self) -> bool:
        return True


class ParseIncludeTest(unittest.TestCase):
    def test_no_content(self) -> None:
        output = "HTTP/2.0 204 No Content\nAccess-Control-Allow-Origin: *\r\nX-Xss: 0\r\n\r\n"
        self.assertEqual(repo_settings.parse_include(output), (204, None))

    def test_json_body(self) -> None:
        output = 'HTTP/2.0 200 OK\nContent-Type: application/json\r\n\r\n{"enabled":true}'
        self.assertEqual(repo_settings.parse_include(output), (200, {"enabled": True}))

    def test_newlines_already_translated(self) -> None:
        # Text mode turns CRLF into LF, on Windows and elsewhere.
        output = 'HTTP/2.0 404 Not Found\nX-Xss: 0\n\n{"message":"Not Found"}'
        self.assertEqual(repo_settings.parse_include(output), (404, {"message": "Not Found"}))

    def test_no_status_line(self) -> None:
        self.assertIsNone(repo_settings.parse_include(""))


class ModesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.gh = FakeGh()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.out = io.StringIO()

    def run_mode(self, mode: str, stdin: io.StringIO | None = None) -> int:
        stdin = stdin if stdin is not None else io.StringIO()
        with contextlib.redirect_stdout(self.out), mock.patch.object(sys, "stdin", stdin):
            return repo_settings.MODES[mode](self.gh, self.directory)

    def add_status_checks(self) -> None:
        path = self.directory / "ruleset-main.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        checks = [{"context": "CI passed", "integration_id": 15368}]
        document["rules"].append(
            {
                "type": "required_status_checks",
                "parameters": {
                    "do_not_enforce_on_create": False,
                    "required_status_checks": checks,
                    "strict_required_status_checks_policy": True,
                },
            }
        )
        path.write_text(dump(document), encoding="utf-8")

    def test_export_then_check_finds_no_drift(self) -> None:
        self.assertEqual(self.run_mode("export"), 0)
        self.assertEqual(
            sorted(path.name for path in self.directory.iterdir()),
            [REPOSITORY_FILE, "ruleset-main.json"],
        )
        exported = (self.directory / "ruleset-main.json").read_text(encoding="utf-8")
        self.assertNotIn(str(RULESET_ID), exported)
        self.assertNotIn("created_at", exported)
        self.assertEqual(self.run_mode("check"), 0)
        self.assertEqual(self.gh.writes, [])

    def test_check_reports_drift(self) -> None:
        self.run_mode("export")
        self.add_status_checks()
        self.assertEqual(self.run_mode("check"), 1)
        self.assertIn("ruleset-main.json: rules[required_status_checks]", self.out.getvalue())
        self.assertEqual(self.gh.writes, [])

    def test_guard_names_every_context_found(self) -> None:
        self.run_mode("export")
        self.add_status_checks()
        self.assertEqual(self.run_mode("guard"), 0)
        self.assertIn(f"{SHA}, the head commit of pull request #19", self.out.getvalue())
        self.assertIn("found    CI passed (app 15368)", self.out.getvalue())

    def test_apply_refuses_without_a_terminal(self) -> None:
        self.run_mode("export")
        self.add_status_checks()
        with self.assertRaisesRegex(SettingsError, "not a terminal"):
            self.run_mode("apply")
        self.assertEqual(self.gh.writes, [])

    def test_apply_refuses_a_context_that_never_ran(self) -> None:
        self.run_mode("export")
        path = self.directory / "ruleset-main.json"
        self.add_status_checks()
        text = path.read_text(encoding="utf-8").replace("CI passed", "CI pased")
        path.write_text(text, encoding="utf-8")
        with self.assertRaisesRegex(SettingsError, "CI pased .* never ran"):
            self.run_mode("apply", TtyInput())
        self.assertIn("MISSING  CI pased (app 15368)", self.out.getvalue())
        self.assertEqual(self.gh.writes, [])

    def test_apply_needs_y(self) -> None:
        self.run_mode("export")
        self.add_status_checks()
        with mock.patch("builtins.input", return_value="yes"):
            self.assertEqual(self.run_mode("apply", TtyInput()), 1)
        self.assertEqual(self.gh.writes, [])

    def test_apply_changes_only_what_differs_and_is_safe_twice(self) -> None:
        self.run_mode("export")
        self.add_status_checks()
        with mock.patch("builtins.input", return_value="y"):
            self.assertEqual(self.run_mode("apply", TtyInput()), 0)
            self.assertEqual(self.gh.writes, [("PUT", f"rulesets/{RULESET_ID}")])
            self.assertEqual(self.run_mode("apply", TtyInput()), 0)
        self.assertEqual(self.gh.writes, [("PUT", f"rulesets/{RULESET_ID}")])
        self.assertIn("Nothing to apply", self.out.getvalue())
        self.assertEqual(self.run_mode("check"), 0)


class PreflightTest(unittest.TestCase):
    def test_missing_gh_names_the_fix(self) -> None:
        with (
            mock.patch.object(repo_settings.shutil, "which", return_value=None),
            self.assertRaises(SettingsError) as raised,
        ):
            repo_settings.preflight("horkoshq/horkos")
        self.assertIn("cli.github.com", raised.exception.fix)

    def test_not_admin_is_refused(self) -> None:
        signed_in = mock.Mock(returncode=0)
        reader = {"permissions": {"admin": False, "push": True}}
        with (
            mock.patch.object(repo_settings.shutil, "which", return_value="gh"),
            mock.patch.object(repo_settings.subprocess, "run", return_value=signed_in),
            mock.patch.object(repo_settings.Gh, "get", return_value=reader),
            self.assertRaisesRegex(SettingsError, "no admin rights"),
        ):
            repo_settings.preflight("horkoshq/horkos")

    def test_main_prints_error_and_fix(self) -> None:
        err = io.StringIO()
        with (
            mock.patch.object(repo_settings.shutil, "which", return_value=None),
            contextlib.redirect_stderr(err),
        ):
            self.assertEqual(repo_settings.main(["check", "--repo", "horkoshq/horkos"]), 2)
        self.assertIn("error: The GitHub CLI", err.getvalue())
        self.assertIn("fix: Install it", err.getvalue())


if __name__ == "__main__":
    unittest.main()
