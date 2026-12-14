"""Tests for the pure parts of scripts/docs_site_browser.py: the page list, what counts as local,
and the report. Standard library only: Playwright is imported only when the check runs, and the
check proves its own detection on every run with its canary page.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docs_site_browser import (
    CANARY_PAGE,
    CANARY_URL,
    PageResult,
    Report,
    is_local,
    serve,
    site_pages,
)

ORIGIN = "http://127.0.0.1:5000"


class IsLocalTest(unittest.TestCase):
    def test_the_local_server_and_non_network_schemes_are_local(self) -> None:
        for url in (
            f"{ORIGIN}/horkos/",
            f"{ORIGIN}/horkos/assets/vendor/mermaid/mermaid.tiny.js",
            "data:image/png;base64,iVBORw0KGgo=",
            "blob:http://127.0.0.1:5000/1234",
        ):
            with self.subTest(url=url):
                self.assertTrue(is_local(url, ORIGIN))

    def test_other_hosts_and_other_local_ports_are_not(self) -> None:
        for url in (
            "https://unpkg.com/mermaid@12/dist/mermaid.min.js",
            "https://horkoshq.github.io/horkos/",
            "http://127.0.0.1:6000/x.js",
            "http://localhost:5000/x.js",
        ):
            with self.subTest(url=url):
                self.assertFalse(is_local(url, ORIGIN))


class ReportTest(unittest.TestCase):
    def test_passes_when_only_the_canary_reached_out(self) -> None:
        report = Report(
            pages=[PageResult(page="/horkos/", requests=12, diagrams=1)],
            canary=PageResult(page=CANARY_PAGE, outside=[CANARY_URL]),
        )
        self.assertEqual(report.problems(), [])
        self.assertEqual((report.requests, report.diagrams), (12, 1))

    def test_lists_each_outside_request_and_error_with_its_page(self) -> None:
        page = PageResult(
            page="/horkos/cdn-test/",
            outside=["https://unpkg.com/x.js"],
            errors=["1 of 1 diagrams weren't drawn"],
        )
        report = Report(pages=[page], canary=PageResult(page=CANARY_PAGE, outside=[CANARY_URL]))
        self.assertEqual(
            report.problems(),
            [
                "/horkos/cdn-test/: requests https://unpkg.com/x.js",
                "/horkos/cdn-test/: 1 of 1 diagrams weren't drawn",
            ],
        )

    def test_fails_when_the_canary_wasnt_caught(self) -> None:
        report = Report(pages=[], canary=PageResult(page=CANARY_PAGE))
        (problem,) = report.problems()
        self.assertIn("wasn't caught", problem)


class SiteTest(unittest.TestCase):
    def test_lists_every_page_by_its_address(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            site = Path(folder)
            (site / "guide").mkdir()
            for path in ("index.html", "404.html", "guide/index.html"):
                (site / path).write_text("<p>page</p>", encoding="utf-8")
            self.assertEqual(site_pages(site), ["", "404.html", "guide/"])

    def test_serves_the_site_under_its_path_and_the_canary_from_memory(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            site = Path(folder)
            (site / "index.html").write_text("<p>home</p>", encoding="utf-8")
            with serve(site, "/horkos/") as origin:
                with urllib.request.urlopen(f"{origin}/horkos/") as response:  # noqa: S310
                    self.assertEqual(response.read(), b"<p>home</p>")
                with urllib.request.urlopen(f"{origin}/horkos/{CANARY_PAGE}") as response:  # noqa: S310
                    self.assertIn(CANARY_URL.encode(), response.read())
            self.assertFalse((site / CANARY_PAGE).exists())


if __name__ == "__main__":
    unittest.main()
