"""Tests for scripts/skills_check.py, the check on the agent skills in .claude/skills/.

Each test copies fixtures/skills/, a small repository with one valid skill, into a temporary
folder, breaks the copy in one way, and checks that the problem is found with an `error:` and a
`fix:` line naming the file. The recipes are passed in, so no test needs just. Standard library
only.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import skills_check

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "skills"
SKILL = "skills/good-skill/SKILL.md"
RECIPES = {"check"}


class SkillsCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "repo"
        shutil.copytree(FIXTURE, self.root)

    def edit(self, name: str, old: str, new: str) -> None:
        path = self.root / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, f"{old!r} is not in {name}")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def problems(self) -> list[str]:
        root = self.root
        return skills_check.check(root / "skills", root, root / "AGENTS.md", RECIPES)[1]

    def assert_problem(self, *parts: str) -> None:
        problems = self.problems()
        matching = [p for p in problems if all(part in p for part in parts)]
        self.assertTrue(matching, f"no problem with {parts}; got:\n" + "\n".join(problems))
        for problem in matching:
            self.assertRegex(problem, r"^error: .+\nfix: .+$")

    def test_a_valid_skill_passes(self) -> None:
        """A check that refuses a good skill would be switched off, and then check nothing."""
        self.assertEqual(self.problems(), [])

    def test_a_name_that_is_not_the_folder_name_fails(self) -> None:
        """An agent finds a skill by its folder and names it by its name: the two must agree."""
        self.edit(SKILL, "name: good-skill", "name: great-skill")
        self.assert_problem(f"{SKILL}:2", "'great-skill' isn't the folder's", "'good-skill'")

    def test_a_description_that_is_too_long_fails(self) -> None:
        """An agent reads every description at once, so a long one crowds out the others."""
        self.edit(SKILL, "before it breaks one.", "before it breaks one." + " Again." * 40)
        self.assert_problem(f"{SKILL}:3", "the description is", "100 to 300 characters")

    def test_a_description_with_an_angle_bracket_fails(self) -> None:
        """An angle bracket in a description can read as markup where an agent lists it."""
        self.edit(SKILL, "needs a skill", "needs a <skill>")
        self.assert_problem(f"{SKILL}:3", "holds < or >", "no angle brackets")

    def test_an_extra_front_matter_field_fails(self) -> None:
        """A field one agent defines makes the skill rely on that agent: only two are allowed."""
        self.edit(SKILL, "name: good-skill\n", "name: good-skill\nlicense: Apache-2.0\n")
        self.assert_problem(f"{SKILL}:3", "the field 'license' isn't allowed")

    def test_a_body_over_90_lines_fails(self) -> None:
        """A skill too long to read whole stops being a short procedure an agent follows."""
        self.edit(SKILL, "## Done when\n", "## Done when\n" + "- More.\n" * 50)
        self.assert_problem(f"{SKILL}:5", "the body is 96 lines", "40 to 90 lines")

    def test_a_link_to_a_missing_file_fails(self) -> None:
        """A skill that sends an agent to a file that's gone leaves it to guess."""
        (self.root / "docs" / "guide.md").rename(self.root / "docs" / "moved.md")
        self.assert_problem(f"{SKILL}:12", "the link ../../docs/guide.md leads nowhere")

    def test_an_anchor_to_a_missing_heading_fails(self) -> None:
        """A renamed heading breaks every anchor to it, and the skill points at nothing."""
        self.edit("docs/guide.md", "## A real heading", "## A renamed heading")
        self.assert_problem(f"{SKILL}:12", "guide.md has no heading #a-real-heading")

    def test_a_missing_path_in_a_code_span_fails(self) -> None:
        """A path that moved makes the skill wrong without anyone noticing: the rot this stops."""
        self.edit(SKILL, "- `docs/guide.md`, the", "- `docs/gone.md`, the")
        self.assert_problem(f"{SKILL}:13", "docs/gone.md doesn't exist")

    def test_a_pattern_in_a_code_span_is_skipped(self) -> None:
        """A pattern names many files or none, so checking it as a path would fail a true skill."""
        self.edit(SKILL, "- `docs/guide.md`, the", "- `docs/<page>.md` and `docs/*.yml`, the")
        self.assertEqual(self.problems(), [])

    def test_an_unknown_just_recipe_fails(self) -> None:
        """A step that runs a recipe that's gone fails the agent at the moment it relies on it."""
        self.edit(SKILL, "```sh\njust check", "```sh\njust check-everything")
        self.assert_problem(f"{SKILL}:20", "just check-everything isn't a recipe")

    def test_a_skill_missing_from_agents_md_fails(self) -> None:
        """An agent that doesn't read skills folders finds a skill only through AGENTS.md."""
        self.edit("AGENTS.md", "- `good-skill`: the one", "- the one")
        self.assert_problem("AGENTS.md", "doesn't list good-skill", "- `good-skill`:")

    def test_a_skill_listed_in_agents_md_that_does_not_exist_fails(self) -> None:
        """AGENTS.md sending an agent to a skill that isn't there wastes its first step."""
        self.edit("AGENTS.md", "## Commands", "- `lost-skill`: gone.\n\n## Commands")
        self.assert_problem("AGENTS.md:7", "lost-skill isn't a skill")


if __name__ == "__main__":
    unittest.main()
