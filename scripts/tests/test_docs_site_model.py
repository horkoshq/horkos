"""Tests for scripts/docs_site_model.py: rewriting repository links, and checking a built site.

Standard library only, so `just scripts-test` runs them without Zensical. The docs build itself
exercises docs_site_markdown.py, which wraps these functions.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docs_site_model import LinkMap, check_site, missing_published, plain_path, rewrite_links

REPO = "https://github.com/horkoshq/horkos"
LINKS = LinkMap(
    docs_dir="docs",
    pages={
        "CONTRIBUTING.md": "community/contributing.md",
        "SECURITY.md": "community/security.md",
    },
    blob_url=f"{REPO}/blob/main/",
    tree_url=f"{REPO}/tree/main/",
    is_dir=lambda path: path in {".github", "design/guidelines"},
)


def rewrite(text: str, source: str = "CONTRIBUTING.md", page: str = "community/x.md") -> str:
    return "\n".join(rewrite_links(text.split("\n"), source, page, LINKS))


class RewriteLinksTest(unittest.TestCase):
    def test_published_file_leads_to_its_page(self) -> None:
        self.assertEqual(rewrite("See [it](SECURITY.md)."), "See [it](security.md).")

    def test_fragment_is_kept(self) -> None:
        self.assertEqual(
            rewrite("[x](CONTRIBUTING.md#commits)", page="get-started/install.md"),
            "[x](../community/contributing.md#commits)",
        )

    def test_file_in_docs_leads_to_its_page(self) -> None:
        self.assertEqual(
            rewrite("[p](docs/get-started/platforms.md)"), "[p](../get-started/platforms.md)"
        )

    def test_other_files_lead_to_github(self) -> None:
        self.assertEqual(rewrite("[l](LICENSE)"), f"[l]({REPO}/blob/main/LICENSE)")
        self.assertEqual(
            rewrite("[t](.github/pull_request_template.md#x)"),
            f"[t]({REPO}/blob/main/.github/pull_request_template.md#x)",
        )

    def test_folders_lead_to_the_tree(self) -> None:
        self.assertEqual(rewrite("[g](.github)"), f"[g]({REPO}/tree/main/.github)")

    def test_links_resolve_from_the_including_file(self) -> None:
        self.assertEqual(
            rewrite("[c](../../CONTRIBUTING.md)", source="design/guidelines/07-docs-site.md"),
            "[c](contributing.md)",
        )

    def test_page_links_inside_docs_are_unchanged(self) -> None:
        text = "[i](../get-started/install.md#upgrade)"
        self.assertEqual(rewrite(text, source="docs/community/x.md"), text)

    def test_urls_anchors_and_absolute_paths_are_left_alone(self) -> None:
        for text in (
            "[a](https://example.org/x.md)",
            "[b](mailto:someone@example.org)",
            "[c](#commits)",
            "[d](/abs/path.md)",
        ):
            self.assertEqual(rewrite(text), text)

    def test_titles_images_and_reference_definitions(self) -> None:
        self.assertEqual(rewrite('[t](SECURITY.md "Policy")'), '[t](security.md "Policy")')
        self.assertEqual(rewrite("![i](LICENSE)"), f"![i]({REPO}/blob/main/LICENSE)")
        self.assertEqual(rewrite("[ref]: SECURITY.md#top"), "[ref]: security.md#top")

    def test_code_is_left_alone(self) -> None:
        text = "```md\n[x](SECURITY.md)\n```\n~~~\n[y](LICENSE)\n~~~\nSee `[z](LICENSE)` here."
        self.assertEqual(rewrite(text), text)

    def test_text_after_a_fence_is_rewritten(self) -> None:
        rewritten = rewrite("```\ncode\n```\n[x](SECURITY.md)")
        self.assertEqual(rewritten.split("\n")[-1], "[x](security.md)")

    def test_a_link_outside_the_repository_is_left_for_the_build_to_report(self) -> None:
        self.assertEqual(rewrite("[x](../elsewhere.md)"), "[x](../elsewhere.md)")


class PlainPathTest(unittest.TestCase):
    def test_verbatim_prefix_is_removed(self) -> None:
        self.assertEqual(plain_path(r"\\?\D:\a\horkos"), r"D:\a\horkos")
        self.assertEqual(plain_path(r"\\?\UNC\server\share\x"), r"\\server\share\x")

    def test_other_paths_are_unchanged(self) -> None:
        for path in (r"D:\a\horkos", r"\\server\share", "/work/horkos", "docs"):
            self.assertEqual(plain_path(path), path)


class CheckSiteTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.site = Path(self.temp.name)

    def page(self, path: str, body: str) -> None:
        target = self.site / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"<!doctype html><html><body>{body}</body></html>", encoding="utf-8")

    def test_a_clean_site_passes(self) -> None:
        links = '<a href="guide/">g</a><a href="guide/#part">p</a><a href="#top">t</a>'
        self.page("index.html", f'{links}<h1 id="top">T</h1>')
        self.page("guide/index.html", '<h2 id="part">P</h2><a href="../">home</a>')
        (self.site / "logo.svg").write_text("<svg/>", encoding="utf-8")
        external = '<a href="https://example.org">x</a>'
        self.page("about/index.html", f'<img src="../logo.svg" alt="">{external}')
        self.assertEqual(check_site(self.site), [])

    def test_missing_page_and_anchor_are_reported(self) -> None:
        self.page("index.html", '<a href="nope/">n</a><a href="#gone">g</a><img src="x.png">')
        problems = [str(problem) for problem in check_site(self.site)]
        self.assertEqual(
            sorted(problems),
            [
                "index.html: #gone: no anchor #gone",
                "index.html: nope/: no such file",
                "index.html: x.png: no such file",
            ],
        )

    def test_anchor_on_another_page(self) -> None:
        self.page("index.html", '<a href="b.html#here">ok</a><a href="b.html#there">bad</a>')
        self.page("b.html", '<p id="here">x</p><a name="named">n</a>')
        problems = [str(problem) for problem in check_site(self.site)]
        self.assertEqual(problems, ["index.html: b.html#there: no anchor #there"])

    def test_link_leaving_the_site_is_reported(self) -> None:
        self.page("index.html", '<a href="../../etc/passwd">x</a>')
        self.assertEqual(check_site(self.site)[0].reason, "leads outside the site")

    def test_canonical_links_and_skipped_pages_are_not_checked(self) -> None:
        self.page("index.html", '<link rel="canonical" href="/not/built/yet/">')
        self.page("404.html", '<a href="/horkos/">home</a>')
        self.assertEqual(check_site(self.site, skip=["404.html"]), [])

    def test_srcset_and_escaped_paths(self) -> None:
        (self.site / "a b.png").write_bytes(b"")
        self.page("index.html", '<img srcset="a%20b.png 1x, missing.png 2x" alt="">')
        problems = [str(problem) for problem in check_site(self.site)]
        self.assertEqual(problems, ["index.html: missing.png: no such file"])


class MissingPublishedTest(unittest.TestCase):
    def test_a_published_file_must_be_in_the_site(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            site = Path(folder)
            self.assertEqual(missing_published(site), ["schema/horkos.schema.json"])
            (site / "schema").mkdir()
            (site / "schema" / "horkos.schema.json").write_text("{}\n", encoding="utf-8")
            self.assertEqual(missing_published(site), [])


if __name__ == "__main__":
    unittest.main()
