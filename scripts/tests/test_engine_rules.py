"""Tests for scripts/engine_rules.py, which lists the engine contract rules for the docs site.

They read the real contract suite, and a small fake one in a temporary folder, with the standard
library only.
"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import engine_rules

FAKE_INIT = '''
class EngineContract(FirstRules):
    """All of them."""
'''
FAKE_RULES = '''"""Rules for the fake suite: one of each kind."""

SOME = (Scenario.TEXT_REPLY, Scenario.TOOL_CALL)


class FirstRules:
    @pytest.mark.parametrize("scenario", SOME)
    def test_shaped(self, harness, scenario):
        """Every turn is
        well shaped."""

    def test_plain(self, harness):
        """One rule."""

    def helper(self):
        """Not a rule."""
'''


class EngineRulesTest(unittest.TestCase):
    def fake(self, rules: str = FAKE_RULES) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        (folder / "__init__.py").write_text(FAKE_INIT, encoding="utf-8")
        (folder / "first.py").write_text(rules, encoding="utf-8")
        return folder

    def test_the_real_suite_lists_every_rule_with_its_docstring(self) -> None:
        groups = engine_rules.read_groups()
        names = [rule.name for group in groups for rule in group.rules]
        self.assertGreaterEqual(len(names), 20)
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(rule.text for group in groups for rule in group.rules))

    def test_the_committed_list_is_up_to_date(self) -> None:
        written = engine_rules.OUTPUT.read_text(encoding="utf-8")
        self.assertEqual(written, engine_rules.render(engine_rules.read_groups()))

    def test_a_fake_suite_renders_in_order_with_its_scenarios(self) -> None:
        text = engine_rules.render(engine_rules.read_groups(self.fake()))
        self.assertIn("The suite has 2 rules, in 1 groups.", text)
        self.assertIn("### First rules\n\nRules for the fake suite: one of each kind.", text)
        self.assertIn(
            "- `test_shaped`: Every turn is well shaped. Runs on each of: text_reply, tool_call.",
            text,
        )
        self.assertIn("- `test_plain`: One rule.\n", text)
        self.assertNotIn("helper", text)

    def test_a_rule_without_a_docstring_fails(self) -> None:
        folder = self.fake(FAKE_RULES.replace('"""One rule."""', "pass"))
        errors = io.StringIO()
        with (
            mock.patch.object(engine_rules, "CONTRACT", folder),
            contextlib.redirect_stderr(errors),
        ):
            self.assertEqual(engine_rules.main(), 1)
        self.assertIn("test_plain", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
