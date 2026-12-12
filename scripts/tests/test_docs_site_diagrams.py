"""Tests for scripts/docs_site_diagrams.py, the check that every Mermaid diagram has a title and a
description. Standard library only, so `just scripts-test` runs them without the docs group.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docs_site_diagrams import check_sources, check_text, mermaid_blocks

LABELLED = """\
# Page

```mermaid
sequenceDiagram
    accTitle: A turn
    accDescr: The room asks, the engine answers.
    Room->>Engine: turn
```
"""


def problems(text: str) -> list[str]:
    return [str(problem) for problem in check_text("docs/page.md", text)]


class CheckTextTest(unittest.TestCase):
    def test_a_diagram_with_both_lines_passes(self) -> None:
        self.assertEqual(problems(LABELLED), [])

    def test_a_block_description_counts(self) -> None:
        text = "```mermaid\nflowchart LR\n  accTitle: Flow\n  accDescr {\n    A to B.\n  }\n```\n"
        self.assertEqual(problems(text), [])

    def test_names_the_file_line_and_what_is_missing(self) -> None:
        text = (
            "Intro\n\n```mermaid\nflowchart LR\n  A --> B\n```\n\n"
            "~~~mermaid\nflowchart LR\n  accTitle: Only a title\n~~~\n"
        )
        self.assertEqual(
            problems(text),
            [
                "docs/page.md:3: this Mermaid diagram has no accTitle and accDescr",
                "docs/page.md:8: this Mermaid diagram has no accDescr",
            ],
        )

    def test_the_words_inside_a_label_dont_count(self) -> None:
        text = (
            "```mermaid\nflowchart LR\n  A[accTitle: not a line] --> B[accDescr: nor this]\n```\n"
        )
        self.assertEqual(
            problems(text), ["docs/page.md:1: this Mermaid diagram has no accTitle and accDescr"]
        )

    def test_indented_diagrams_in_tabs_and_admonitions_are_checked(self) -> None:
        text = '=== "Diagram"\n\n    ```mermaid\n    flowchart LR\n      A --> B\n    ```\n'
        self.assertEqual(
            problems(text), ["docs/page.md:3: this Mermaid diagram has no accTitle and accDescr"]
        )

    def test_a_mermaid_example_inside_a_longer_fence_is_not_a_diagram(self) -> None:
        text = "````markdown\n```mermaid\nflowchart LR\n  A --> B\n```\n````\n"
        self.assertEqual(list(mermaid_blocks(text)), [])

    def test_other_languages_are_ignored(self) -> None:
        self.assertEqual(problems("```text\nRoom --> Engine\n```\n"), [])


class CheckSourcesTest(unittest.TestCase):
    def test_reads_docs_and_the_files_they_include(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "docs" / "community").mkdir(parents=True)
            (root / "docs" / "index.md").write_text(LABELLED, encoding="utf-8")
            (root / "docs" / "community" / "contributing.md").write_text(
                '---\ntitle: Contributing\n---\n\n--8<-- "CONTRIBUTING.md"\n', encoding="utf-8"
            )
            (root / "CONTRIBUTING.md").write_text(
                "# Contributing\n\n```mermaid\nflowchart LR\n  A --> B\n```\n", encoding="utf-8"
            )
            (root / "NOT_INCLUDED.md").write_text("```mermaid\nflowchart LR\n```\n", "utf-8")
            found = [str(problem) for problem in check_sources(root)]
        self.assertEqual(
            found, ["CONTRIBUTING.md:3: this Mermaid diagram has no accTitle and accDescr"]
        )


if __name__ == "__main__":
    unittest.main()
