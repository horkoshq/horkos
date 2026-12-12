"""Tests for scripts/docs_site_privacy.py, the scan for anything the site loads from elsewhere.

Standard library only, so `just scripts-test` runs them without the docs group. The run-time check
in docs_site_browser.py proves itself on every run with its canary page; its pure parts are tested
in test_docs_site_browser.py.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docs_site_privacy import outside_host, page_requests, scan_site, stylesheet_requests

OWN = ("horkoshq.github.io",)


def urls(html: str) -> list[str]:
    return [request.url for request in page_requests("page.html", html, OWN)]


class OutsideHostTest(unittest.TestCase):
    def test_other_hosts_are_outside(self) -> None:
        self.assertEqual(outside_host("https://unpkg.com/mermaid@12", OWN), "unpkg.com")
        self.assertEqual(
            outside_host("http://fonts.googleapis.com/css", OWN), "fonts.googleapis.com"
        )
        self.assertEqual(outside_host("wss://example.com/socket", OWN), "example.com")

    def test_protocol_relative_urls_are_outside(self) -> None:
        self.assertEqual(outside_host("//cdn.jsdelivr.net/npm/x.js", OWN), "cdn.jsdelivr.net")

    def test_the_sites_own_host_is_inside_whatever_its_case_or_port(self) -> None:
        self.assertIsNone(outside_host("https://horkoshq.github.io/horkos/a.png", OWN))
        self.assertIsNone(outside_host("https://HorkosHQ.github.io:443/horkos/", OWN))

    def test_relative_paths_and_local_schemes_never_leave_the_site(self) -> None:
        for url in (
            "assets/x.js",
            "../x.css",
            "/horkos/x.png",
            "#top",
            "data:image/svg+xml;base64,PHN2Zy8+",
            "blob:https://horkoshq.github.io/1234",
            "about:blank",
            "",
        ):
            with self.subTest(url=url):
                self.assertIsNone(outside_host(url, OWN))


class PageRequestsTest(unittest.TestCase):
    def test_links_to_other_sites_are_navigation_and_pass(self) -> None:
        html = """
            <a href="https://github.com/horkoshq/horkos">GitHub</a>
            <link rel="canonical" href="https://example.com/page/">
            <link rel="alternate" href="https://example.com/feed.xml">
            <meta property="og:image" content="https://example.com/card.png">
            <form action="https://example.com/search"></form>
        """
        self.assertEqual(urls(html), [])

    def test_every_loading_element_from_another_host_fails(self) -> None:
        html = """
            <script src="https://unpkg.com/mermaid@12/dist/mermaid.min.js"></script>
            <link rel="stylesheet" href="https://fonts.googleapis.com/css2">
            <link rel="preload" as="font" href="https://fonts.gstatic.com/a.woff2">
            <link rel="preconnect" href="https://fonts.gstatic.com">
            <link rel="shortcut icon" href="https://example.com/favicon.ico">
            <link rel="manifest" href="https://example.com/site.webmanifest">
            <img src="https://example.com/a.png" srcset="b.png 1x, https://example.com/c.png 2x">
            <iframe src="https://www.youtube.com/embed/x"></iframe>
            <video poster="https://example.com/poster.jpg"></video>
            <svg><use href="https://example.com/sprite.svg#icon"></use></svg>
        """
        self.assertEqual(
            urls(html),
            [
                "https://unpkg.com/mermaid@12/dist/mermaid.min.js",
                "https://fonts.googleapis.com/css2",
                "https://fonts.gstatic.com/a.woff2",
                "https://fonts.gstatic.com",
                "https://example.com/favicon.ico",
                "https://example.com/site.webmanifest",
                "https://example.com/a.png",
                "https://example.com/c.png",
                "https://www.youtube.com/embed/x",
                "https://example.com/poster.jpg",
                "https://example.com/sprite.svg#icon",
            ],
        )

    def test_protocol_relative_scripts_fail(self) -> None:
        self.assertEqual(urls('<script src="//cdn.example/x.js"></script>'), ["//cdn.example/x.js"])

    def test_local_and_data_resources_pass(self) -> None:
        html = """
            <script src="../assets/javascripts/diagrams.js"></script>
            <link rel="stylesheet" href="https://horkoshq.github.io/horkos/assets/x.css">
            <img src="data:image/png;base64,iVBORw0KGgo=">
            <div style="background: url(data:image/svg+xml,%3Csvg%3E)"></div>
        """
        self.assertEqual(urls(html), [])

    def test_css_in_style_elements_and_attributes_is_read(self) -> None:
        html = """<p>
            <style>
              @import "https://example.com/a.css";
              body { background: url('https://example.com/b.png'); }
            </style>
            <div style="background-image: url(//example.com/c.png)"></div>
        """
        found = page_requests("page.html", html, OWN)
        self.assertEqual(
            [(request.line, request.url) for request in found],
            [
                (4, "https://example.com/b.png"),
                (3, "https://example.com/a.css"),
                (6, "//example.com/c.png"),
            ],
        )

    def test_a_request_names_its_file_line_and_source(self) -> None:
        html = '<html>\n<head>\n<script src="https://unpkg.com/x.js"></script>'
        (request,) = page_requests("reference/engines/index.html", html, OWN)
        self.assertEqual(
            str(request),
            "reference/engines/index.html:3: <script src> loads https://unpkg.com/x.js",
        )


class StylesheetRequestsTest(unittest.TestCase):
    def test_css_urls_from_other_hosts_fail_and_others_pass(self) -> None:
        css = (
            '@font-face { src: url("../../fonts/a.woff2") format("woff2"); }\n'
            ".icon { mask-image: url('data:image/svg+xml;charset=utf-8,<svg/>'); }\n"
            ".hero { background: url(https://example.com/hero.jpg); }\n"
            '@import url("//fonts.googleapis.com/css2?family=Inter");\n'
        )
        found = stylesheet_requests("assets/x.css", css, OWN)
        self.assertEqual(
            [(request.line, request.url) for request in found],
            [(3, "https://example.com/hero.jpg"), (4, "//fonts.googleapis.com/css2?family=Inter")],
        )


class ScanSiteTest(unittest.TestCase):
    def test_reads_every_html_page_and_stylesheet_but_not_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            site = Path(folder)
            (site / "guide").mkdir()
            (site / "index.html").write_text(
                '<a href="https://example.com">x</a>', encoding="utf-8"
            )
            (site / "guide" / "index.html").write_text(
                '<script src="https://unpkg.com/x.js"></script>', encoding="utf-8"
            )
            (site / "site.css").write_text("a { background: url(https://e.com/a.png) }", "utf-8")
            (site / "app.js").write_text('fetch("https://example.com/")', encoding="utf-8")
            requests, files = scan_site(site, OWN)
        self.assertEqual(files, 3)
        self.assertEqual(
            [(request.path, request.url) for request in requests],
            [("guide/index.html", "https://unpkg.com/x.js"), ("site.css", "https://e.com/a.png")],
        )


if __name__ == "__main__":
    unittest.main()
