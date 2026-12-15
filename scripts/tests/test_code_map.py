"""Tests for scripts/code_map.py, which writes the code map in docs/contributing/code-map/.

They run the reader and the writer on a small fake repository built in a temporary folder, and
check the real repository's map against what's committed, with the standard library only.
"""

from __future__ import annotations

import contextlib
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import code_map
from code_map_files import comment
from code_map_read import LIMIT, read_code, summary
from code_map_write import HEADER, offers

ROOMS_INIT = '''"""horkos.rooms: rooms, and the one writer of their events.

The package, in the order a change flows through it:

    model.py     the model
    text.py      the text rules
    missing.py   a module that isn't there
    errors.py),  not a listing: the first word isn't a file name
"""

from horkos.rooms.model import Room

__all__ = ("Room", "VERSION")
'''
SERVICE = '''"""The service: it imports every way there is.

More text.
"""

import horkos.rooms
from horkos.rooms.model import Room
from horkos import text_rules, __version__
from . import sibling
import json
import horkos


def handle():
    from horkos.config.sections import rooms
'''
FAKE = {
    "mkdocs.yml": "site_name: Fake\nrepo_url: https://example.org/fake/\n",
    "server/src/horkos/__init__.py": '"""Fake: the root."""\n\n__version__ = "0"\n',
    "server/src/horkos/text_rules.py": '"""The text rules.\n\nSee below."""\n\nX = 1\n',
    "server/src/horkos/rooms/__init__.py": ROOMS_INIT,
    "server/src/horkos/rooms/model.py": '"""The model."""\nclass Room: ...\nclass _Hidden: ...\n',
    "server/src/horkos/rooms/text.py": '"""Text."""\nfrom horkos.text_rules import X\n'
    "def clean(): ...\nasync def fetch(): ...\ndef _private(): ...\n",
    "server/src/horkos/rooms/extra.py": '"""Extra, not listed."""\n__all__ = sorted(["a"])\n',
    "server/src/horkos/rooms/errors.py": '"""Errors."""\n__all__ = ["RoomError", "ended"]\n',
    "server/src/horkos/threads/__init__.py": '"""Threads."""\n',
    "server/src/horkos/threads/service.py": SERVICE,
    "server/src/horkos/config/__init__.py": '"""horkos.yaml: the config."""\n',
    "server/src/horkos/config/sections/__init__.py": '"""The sections (a.*, b|c, <d>)."""\n',
    "server/src/horkos/config/sections/rooms.py": '"""Rooms."""\nimport horkos.text_rules\n',
    "server/src/horkos/data/not_a_module.py": "no docstring, and not in a package\n",
    "server/tests/rooms/test_model.py": "",
    "web/src/App.tsx": "// The root component.\nexport function App() {}\n",
    "web/src/api.ts": "/**\n * The API client.\n */\nexport {};\n",
    "web/src/index.css": "/* The   global styles. */\n:root {}\n",
    "web/src/App.test.tsx": "import { App } from './App';\n",
    "web/src/notes.md": "not a source file\n",
    "desktop/src-tauri/src/lib.rs": "//! The desktop app.\n//!\n//! More.\n",
    "desktop/src-tauri/src/main.rs": "\n// The entry point.\nfn main() {}\n",
}


class CodeMapTest(unittest.TestCase):
    def fake(self, **changes: str) -> Path:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for path, text in {**FAKE, **changes}.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(text, encoding="utf-8")
        return root

    def run_map(self, root: Path) -> tuple[int, str]:
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            status = code_map.main(root)
        return status, errors.getvalue()

    def page(self, root: Path, name: str) -> str:
        return (root / code_map.FOLDER / name).read_text(encoding="utf-8")

    def test_a_summary_is_the_first_sentence_of_the_first_paragraph(self) -> None:
        """A summary that ran on past its sentence, or kept a line break, would mislead."""
        self.assertEqual(summary("One line."), "One line.")
        self.assertEqual(
            summary("A first line that\n  wraps mid-sentence.\n\nMore."),
            "A first line that wraps mid-sentence.",
        )
        self.assertEqual(summary("Ends here. Then more text."), "Ends here.")
        self.assertEqual(summary("Spaces   and\ttabs\n collapse"), "Spaces and tabs collapse")
        self.assertEqual(summary("horkos.yaml: the config"), "horkos.yaml: the config")

    def test_a_long_summary_is_cut_at_a_word_boundary(self) -> None:
        """A cut mid-word, or a summary over the limit, would read as broken."""
        cut = summary(" ".join(["word"] * 60))
        self.assertLessEqual(len(cut), LIMIT)
        self.assertTrue(cut.endswith("word…"))
        self.assertEqual(summary("x" * 300), "x" * (LIMIT - 1) + "…")
        self.assertEqual(summary("y" * LIMIT), "y" * LIMIT)

    def test_offers_shows_eight_names_then_how_many_more(self) -> None:
        """A module with many names would flood its row."""
        names = tuple(f"n{index}" for index in range(11))
        self.assertEqual(offers(names), ", ".join(f"`n{i}`" for i in range(8)) + " and 3 more")
        self.assertEqual(offers(()), "nothing")

    def test_names_uses_and_reading_order_on_a_fake_tree(self) -> None:
        """Wrong names, uses or order would send a reader to the wrong module."""
        code = read_code(self.fake(), [])
        packages = {package.path: package for package in code.packages}
        rooms = packages["rooms"]
        order = [module.path.removeprefix("rooms/") for module in rooms.modules]
        self.assertEqual(order, ["__init__.py", "model.py", "text.py", "errors.py", "extra.py"])
        names = {module.path: module.names for module in rooms.modules}
        self.assertEqual(names["rooms/__init__.py"], ("Room", "VERSION"))
        self.assertEqual(names["rooms/errors.py"], ("RoomError", "ended"))
        self.assertEqual(names["rooms/model.py"], ("Room",))
        self.assertEqual(names["rooms/text.py"], ("clean", "fetch"))
        self.assertEqual(names["rooms/extra.py"], ())
        service = packages["threads"].modules[1]
        self.assertEqual(service.uses, ("config", "horkos", "rooms", "text_rules"))
        self.assertEqual(rooms.modules[0].uses, ())
        self.assertEqual(rooms.purpose, "Rooms, and the one writer of their events.")
        self.assertEqual(packages["config"].purpose, "horkos.yaml: the config.")
        self.assertEqual(rooms.tests, "server/tests/rooms/")
        self.assertIsNone(packages["threads"].tests)
        self.assertNotIn("data", packages)

    def test_depends_on_and_used_by_are_computed_both_ways(self) -> None:
        """A one-sided dependency would hide who breaks when a package changes."""
        code = read_code(self.fake(), [])
        packages = {package.path: package for package in code.packages}
        self.assertEqual(packages["threads"].depends, ("config", "horkos", "rooms", "text_rules"))
        self.assertEqual(packages["rooms"].used_by, ("threads",))
        self.assertEqual(packages["rooms"].depends, ("text_rules",))
        self.assertEqual(packages["config"].depends, ("text_rules",))
        self.assertEqual(packages["config/sections"].used_by, ("threads",))
        self.assertEqual(packages["config"].used_by, ("threads",))
        self.assertEqual(code.used_by["text_rules"], ("config", "rooms", "threads"))
        self.assertEqual(code.used_by["horkos"], ("threads",))

    def test_the_pages_show_packages_nested_packages_and_files(self) -> None:
        """The pages are what people and agents read: each part must be where they look."""
        root = self.fake()
        self.assertEqual(self.run_map(root), (0, ""))
        rooms = self.page(root, "rooms.md")
        self.assertTrue(
            rooms.startswith('---\ntitle: "Code map: rooms"\ndescription: "horkos.rooms: rooms,')
        )
        self.assertIn(HEADER, rooms)
        self.assertIn("**Used by:** threads.", rooms)
        self.assertIn(
            "[`rooms/text.py`](https://example.org/fake/blob/main/server/src/horkos/rooms/text.py)",
            rooms,
        )
        self.assertIn(
            "[`server/tests/rooms/`](https://example.org/fake/tree/main/server/tests/rooms/)", rooms
        )
        config = self.page(root, "config.md")
        self.assertIn('description: "horkos.config: horkos.yaml: the config.', config)
        self.assertIn("\n## config/sections\n\nThe sections (a.\\*, b\\|c, &lt;d>).\n", config)
        self.assertIn("**Tests:** none", config)
        index = self.page(root, "index.md")
        self.assertIn(
            "| [threads](threads.md) | Threads. | service"
            " | config, horkos, rooms, text_rules | none | none |",
            index,
        )
        self.assertIn("| [config](config.md) | horkos.yaml: the config. | sections/ |", index)
        self.assertIn(
            "| [`web/src/api.ts`](https://example.org/fake/blob/main/web/src/api.ts)"
            " | The API client. |",
            index,
        )
        self.assertIn("| The global styles. |", index)
        self.assertIn("| The desktop app. |", index)
        self.assertIn("| The entry point. |", index)
        self.assertIn("Their tests: [`web/src/App.test.tsx`]", index)
        self.assertNotIn("notes.md", index)
        modules = self.page(root, "modules.md")
        self.assertIn("| The text rules. | nothing | none | config, rooms, threads |", modules)
        self.assertIn("| Fake: the root. | nothing | none | threads |", modules)
        nav = [line.split(": ")[-1] for line in self.page(root, ".nav.yml").splitlines()[2:]]
        self.assertEqual(nav, ["  - index.md", "config.md", "rooms.md", "threads.md", "modules.md"])

    def test_comments_in_each_style_and_files_without_one(self) -> None:
        """Each language says what it is its own way; a file in none of them says nothing."""
        self.assertEqual(comment("//! Inner.\nfn x() {}", "/"), "Inner.")
        self.assertEqual(comment("/* One line. */", "*"), "One line.")
        self.assertEqual(comment("/**\n *\n * Second line.\n */", "/*"), "Second line.")
        self.assertEqual(comment("// Rust has no block here.", "*"), "")
        self.assertEqual(comment("/* CSS block. */", "/"), "")
        self.assertEqual(comment("/* */", "*"), "")
        self.assertEqual(comment("import x;", "/*"), "")
        self.assertEqual(comment("", "/*"), "")

    def test_a_file_that_does_not_say_what_it_is_is_refused(self) -> None:
        """A map built over a silent file would show a blank, and the rule would rot."""
        root = self.fake(
            **{
                "server/src/horkos/rooms/text.py": "X = 1\n",
                "server/src/horkos/rooms/model.py": '""" """\n',
                "web/src/App.tsx": "export function App() {}\n",
                "desktop/src-tauri/src/main.rs": "fn main() {}\n",
            }
        )
        status, errors = self.run_map(root)
        self.assertEqual(status, 1)
        for path in (
            "server/src/horkos/rooms/text.py",
            "server/src/horkos/rooms/model.py",
            "web/src/App.tsx",
            "desktop/src-tauri/src/main.rs",
        ):
            self.assertIn(f"  {path}: no ", errors)
        self.assertIn("Fix: open it with a docstring", errors)
        self.assertIn("Fix: open it with a one-line comment", errors)
        self.assertIn("just code-map", errors)
        self.assertFalse((root / code_map.FOLDER).exists())

    def test_without_a_repo_url_it_fails(self) -> None:
        """Links to nowhere would be worse than none."""
        status, errors = self.run_map(self.fake(**{"mkdocs.yml": "site_name: Fake\n"}))
        self.assertEqual(status, 1)
        self.assertIn("mkdocs.yml: no repo_url", errors)

    def test_two_runs_give_the_same_bytes_with_nothing_that_changes_on_every_edit(self) -> None:
        """A map that changed on every run, or held counts and dates, would conflict in every PR."""
        root = self.fake()
        self.run_map(root)
        first = {path.name: path.read_bytes() for path in (root / code_map.FOLDER).iterdir()}
        self.run_map(root)
        second = {path.name: path.read_bytes() for path in (root / code_map.FOLDER).iterdir()}
        self.assertEqual(first, second)
        for name, data in first.items():
            text = data.decode("utf-8")
            self.assertNotIn("\r", text, name)
            self.assertIsNone(re.search(r"\\(?![|*])", text), name)
            self.assertNotIn(str(root), text, name)
            self.assertNotIn(root.as_posix(), text, name)
            self.assertIsNone(
                re.search(r"\d{4}-\d\d-\d\d|\b\d+ (lines|files|modules)\b", text), name
            )
            self.assertIsNone(re.search(r"\b[0-9a-f]{40}\b|\b[0-9a-f]{64}\b", text), name)

    def test_a_stale_page_is_removed_and_nothing_outside_is_touched(self) -> None:
        """A deleted package must not leave its page behind, and the map owns only its folder."""
        root = self.fake()
        folder = root / code_map.FOLDER
        folder.mkdir(parents=True)
        (folder / "gone.md").write_text("old", encoding="utf-8")
        (folder / "sub").mkdir()
        outside = root / "docs/contributing/how-it-fits.md"
        outside.write_text("kept", encoding="utf-8")
        self.run_map(root)
        self.assertFalse((folder / "gone.md").exists())
        self.assertTrue((folder / "sub").is_dir())
        self.assertEqual(outside.read_text(encoding="utf-8"), "kept")

    def test_the_committed_map_is_what_the_code_gives(self) -> None:
        """The map in the repository must match the code, as `horkos check generated` checks."""
        pages = code_map.pages(code_map.ROOT)
        folder = code_map.ROOT / code_map.FOLDER
        self.assertEqual(sorted(path.name for path in folder.iterdir()), sorted(pages))
        for name, text in pages.items():
            self.assertEqual((folder / name).read_text(encoding="utf-8"), text, name)

    def test_every_module_path_in_how_it_fits_exists(self) -> None:
        """A hand-written page that names a moved module would send readers nowhere."""
        page = (code_map.ROOT / "docs/contributing/how-it-fits.md").read_text(encoding="utf-8")
        paths = set(re.findall(r"`([\w/]+\.py)`", page))
        self.assertGreater(len(paths), 20)
        source = code_map.ROOT / "server/src/horkos"
        self.assertEqual([path for path in sorted(paths) if not (source / path).is_file()], [])


if __name__ == "__main__":
    unittest.main()
