"""Tests for scripts/adr_check.py, the check on the ADRs in docs/adr/.

Each test copies the real docs/adr/ into a temporary folder, breaks the copy in one way, and
checks that the problem is found and that its message says what to fix. Standard library only.
"""

from __future__ import annotations

import contextlib
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import adr_check

REAL = adr_check.ADR_DIR
FIRST = "0001-one-monorepo.md"
SECOND = "0002-jsonl-ledger.md"


class AdrCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name) / "adr"
        shutil.copytree(REAL, self.dir)

    def edit(self, name: str, old: str, new: str) -> None:
        path = self.dir / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text, f"{old!r} is not in {name}")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def problems(self) -> list[str]:
        return [str(problem) for problem in adr_check.check(self.dir)[1]]

    def assert_problem(self, *parts: str) -> None:
        problems = self.problems()
        matching = [p for p in problems if all(part in p for part in parts)]
        self.assertTrue(matching, f"no problem with {parts}; got:\n" + "\n".join(problems))
        for problem in matching:
            self.assertRegex(problem, r"^error: .+\nfix: .+$")

    def test_the_real_adrs_pass(self) -> None:
        adrs, problems = adr_check.check(REAL)
        self.assertEqual([str(p) for p in problems], [])
        self.assertGreaterEqual(len(adrs), 4)

    def test_a_status_outside_the_allowed_set_fails(self) -> None:
        self.edit(FIRST, "status: Accepted", "status: Approved")
        self.assert_problem(
            FIRST, 'the status "Approved" is not allowed', "fix: use one of: Proposed"
        )

    def test_a_duplicate_number_fails(self) -> None:
        shutil.copy(self.dir / SECOND, self.dir / "0002-another-ledger.md")
        self.assert_problem(
            "0002-jsonl-ledger.md", "same number as 0002-another-ledger.md", "next free number"
        )

    def test_an_adr_missing_from_the_index_fails(self) -> None:
        self.edit("index.md", "| [0002](0002-jsonl-ledger.md) |", "| [0002](elsewhere.md) |")
        self.assert_problem(
            "index.md", f"the row for {SECOND} is missing", "add this row to the table: | [0002]"
        )

    def test_an_index_row_that_disagrees_fails(self) -> None:
        self.edit("index.md", "| One monorepo | Accepted |", "| One monorepo | Proposed |")
        self.assert_problem(
            "index.md", f"the row for {FIRST} does not match it", "| One monorepo | Accepted |"
        )

    def test_a_gap_in_the_numbers_fails(self) -> None:
        # Move the newest ADR one number up, so the test holds however many ADRs there are.
        newest = sorted(self.dir.glob("[0-9][0-9][0-9][0-9]-*.md"))[-1]
        number = int(newest.name[:4])
        moved = f"{number + 1:04d}{newest.name[4:]}"
        newest.rename(self.dir / moved)
        self.assert_problem(moved, f"there is no ADR {number:04d}", f"rename it to {number:04d}-")

    def test_a_file_not_named_like_an_adr_fails(self) -> None:
        (self.dir / "notes.md").write_text("---\ntitle: x\n---\n", encoding="utf-8")
        self.assert_problem("notes.md", "not NNNN-slug.md", "0007-short-title.md")

    def test_missing_front_matter_fails(self) -> None:
        self.edit(FIRST, "---\ntitle:", "title:")
        self.assert_problem(FIRST, "no front matter", "template.md")

    def test_a_missing_status_fails(self) -> None:
        self.edit(FIRST, "status: Accepted\n", "")
        self.assert_problem(FIRST, "the front matter has no status", "add `status:`")

    def test_a_title_with_the_wrong_number_fails(self) -> None:
        self.edit(FIRST, 'title: "ADR-0001:', 'title: "ADR-0009:')
        self.assert_problem(FIRST, 'does not start with "ADR-0001: "')

    def test_decided_after_date_fails(self) -> None:
        self.edit(FIRST, "decided: 2026-12-11", "decided: 2027-01-01")
        self.assert_problem(FIRST, "decided is later than date")

    def test_a_date_that_is_not_a_date_fails(self) -> None:
        self.edit(FIRST, "date: 2026-12-12", "date: 12 Dec 2026")
        self.assert_problem(FIRST, 'date "12 Dec 2026" is not a date', "YYYY-MM-DD")

    def test_a_status_line_that_disagrees_fails(self) -> None:
        self.edit(FIRST, "**Status:** Accepted.", "**Status:** Proposed.")
        self.assert_problem(
            FIRST, "the line under the heading", "make it read: **Status:** Accepted."
        )

    def test_a_heading_that_is_not_the_title_fails(self) -> None:
        self.edit(FIRST, "# ADR-0001: One monorepo", "# One monorepo")
        self.assert_problem(FIRST, "the first heading is not the title", "# ADR-0001: One monorepo")

    def supersede_first_with_second(self) -> None:
        self.edit(FIRST, "status: Accepted", "status: Superseded by ADR-0002")
        line = "**Status:** Superseded by [ADR-0002](0002-jsonl-ledger.md)."
        self.edit(FIRST, "**Status:** Accepted.", line)
        self.edit(
            "index.md", "| One monorepo | Accepted |", "| One monorepo | Superseded by ADR-0002 |"
        )

    def test_a_superseded_adr_whose_successor_links_back_passes(self) -> None:
        self.supersede_first_with_second()
        self.edit(SECOND, "## Links\n", f"## Links\n\n- Supersedes [ADR-0001]({FIRST}).\n")
        self.assertEqual(self.problems(), [])

    def test_a_successor_that_does_not_link_back_fails(self) -> None:
        self.supersede_first_with_second()
        self.assert_problem(
            SECOND, "supersedes ADR-0001 but does not say so", f"Supersedes [ADR-0001]({FIRST})"
        )

    def test_superseded_by_an_adr_that_does_not_exist_fails(self) -> None:
        self.edit(FIRST, "status: Accepted", "status: Superseded by ADR-0042")
        self.assert_problem(FIRST, "superseded by ADR-0042, which is not another ADR here")

    def test_a_nav_that_names_adrs_must_name_every_one(self) -> None:
        self.edit(".nav.yml", f"- {adr_check.NAV_GLOB}", f"- {FIRST}")
        self.assert_problem(".nav.yml", f"leaves out {SECOND}", adr_check.NAV_GLOB)

    def test_main_prints_error_and_fix_and_exits_1(self) -> None:
        self.edit(FIRST, "status: Accepted", "status: Approved")
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            status = adr_check.main(["--adr-dir", str(self.dir)])
        self.assertEqual(status, 1)
        self.assertIn(f"error: {FIRST}: the status", stderr.getvalue())
        self.assertIn("fix: use one of:", stderr.getvalue())

    def test_main_passes_on_the_real_adrs(self) -> None:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            status = adr_check.main([])
        self.assertEqual(status, 0)
        self.assertIn("ADRs: ", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
