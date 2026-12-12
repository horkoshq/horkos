"""The run-time half of the docs site's privacy check: open every page and watch the network.

`scripts/docs_site_privacy.py` reads the built HTML and CSS. A script can still fetch from another
host once the page runs, as the theme would for Mermaid from unpkg.com. So this serves the built
site on 127.0.0.1, opens every page in headless Chromium through Playwright, and records every
request each page makes (`page.on("request")`, https://playwright.dev/python/docs/network). Any
request to a host other than the local server fails the check, naming the page and the URL. Such
requests are recorded, then aborted, so the check never reaches the network.

It also fails when a diagram isn't drawn or a page throws, since both mean diagrams.js is broken.

To prove it can fail, every run also opens a canary page, served from memory and never written
to docs/ or site/, that loads a script from another host. The check fails if the canary's
request isn't caught. Playwright comes from the `docs` dependency group; Chromium is installed
with `playwright install --only-shell chromium` (https://playwright.dev/python/docs/browsers).
"""

from __future__ import annotations

import asyncio
import os
import threading
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from docs_site_privacy import outside_host

if TYPE_CHECKING:
    from playwright.async_api import Browser, Request, Route

CANARY_PAGE = "__privacy-canary__/"
CANARY_URL = "https://canary.example/privacy-canary.js"
_CANARY_HTML = f'<!doctype html><title>Canary</title><script src="{CANARY_URL}"></script>'.encode()
# Pages open a few at a time, each in a renderer process of its own: half the cores, at most 8.
CONCURRENCY = max(2, min(8, (os.cpu_count() or 2) // 2))
# A page that hasn't settled in this long is reported, not waited on forever.
PAGE_TIMEOUT_MS = 30_000
INSTALL_FIX = (
    "fix: install Chromium with "
    "`uv --directory server run --locked --group docs playwright install --only-shell chromium`."
)


@dataclass
class PageResult:
    page: str
    requests: int = 0
    outside: list[str] = field(default_factory=list[str])
    errors: list[str] = field(default_factory=list[str])
    diagrams: int = 0


@dataclass
class Report:
    pages: list[PageResult]
    canary: PageResult

    @property
    def requests(self) -> int:
        return sum(page.requests for page in self.pages)

    @property
    def diagrams(self) -> int:
        return sum(page.diagrams for page in self.pages)

    def problems(self) -> list[str]:
        found = [f"{page.page}: requests {url}" for page in self.pages for url in page.outside]
        found += [f"{page.page}: {error}" for page in self.pages for error in page.errors]
        if self.canary.outside != [CANARY_URL]:
            found.append(
                f"the canary page's request to {CANARY_URL} wasn't caught, so this check can't "
                f"see outside requests (it saw {self.canary.outside or 'none'})"
            )
        return found


def site_pages(site: Path) -> list[str]:
    """The address of every page in the built site, relative to its root: `a/` for a/index.html."""
    return sorted(
        path.relative_to(site).as_posix().removesuffix("index.html")
        for path in site.rglob("*.html")
    )


def is_local(url: str, origin: str) -> bool:
    """Whether a request stays on the local server, or never touches the network at all."""
    host = urlsplit(origin).hostname or ""
    return outside_host(url, [host]) is None and not _other_port(url, origin)


def _other_port(url: str, origin: str) -> bool:
    parts, own = urlsplit(url), urlsplit(origin)
    return parts.hostname == own.hostname and parts.port is not None and parts.port != own.port


def _handler(site: Path, prefix: str) -> type[SimpleHTTPRequestHandler]:
    class Handler(SimpleHTTPRequestHandler):
        """Serves the site under its published path, such as /horkos/, and the canary page."""

        def do_GET(self) -> None:
            if self.path.split("?")[0] == prefix + CANARY_PAGE:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(_CANARY_HTML)))
                self.end_headers()
                self.wfile.write(_CANARY_HTML)
                return
            if not self.path.startswith(prefix):
                self.send_error(404)
                return
            self.path = "/" + self.path[len(prefix) :]
            super().do_GET()

        def log_message(self, format: str, *args: object) -> None:
            pass

    return partial(Handler, directory=str(site))  # type: ignore[return-value]


@contextmanager
def serve(site: Path, prefix: str) -> Generator[str]:
    """Serve `site` on a free local port, and yield the origin, such as http://127.0.0.1:5000."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(site, prefix))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


async def _visit(
    browser: Browser, origin: str, address: str, gate: asyncio.Semaphore
) -> PageResult:
    from playwright.async_api import Error as PlaywrightError  # noqa: PLC0415 - docs group only.

    result = PageResult(page=address)

    async def route(handled: Route) -> None:
        if is_local(handled.request.url, origin):
            await handled.continue_()
        else:
            await handled.abort("blockedbyclient")

    def record(request: Request) -> None:
        result.requests += 1
        if not is_local(request.url, origin):
            result.outside.append(request.url)

    async with gate:
        context = await browser.new_context()
        try:
            await context.route("**/*", route)
            page = await context.new_page()
            page.on("request", record)
            page.on("pageerror", lambda error: result.errors.append(f"script error: {error}"))
            try:
                await page.goto(origin + address, wait_until="networkidle", timeout=PAGE_TIMEOUT_MS)
                found, drawn = await page.evaluate(
                    "() => [document.querySelectorAll('.horkos-diagram').length,"
                    " document.querySelectorAll('.horkos-diagram > svg').length]"
                )
            except PlaywrightError as error:
                result.errors.append(f"didn't load: {str(error).splitlines()[0]}")
                return result
            result.diagrams = drawn
            if found != drawn:
                result.errors.append(f"{found - drawn} of {found} diagrams weren't drawn")
        finally:
            await context.close()
    return result


async def _check(site: Path, prefix: str) -> Report:
    from playwright.async_api import async_playwright  # noqa: PLC0415

    addresses = [prefix + page for page in [*site_pages(site), CANARY_PAGE]]
    with serve(site, prefix) as origin:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch()
            try:
                gate = asyncio.Semaphore(CONCURRENCY)
                results = await asyncio.gather(
                    *(_visit(browser, origin, address, gate) for address in addresses)
                )
            finally:
                await browser.close()
    return Report(pages=list(results[:-1]), canary=results[-1])


def check(site: Path, prefix: str) -> Report:
    """Open every page of the built site in Chromium and report what each requested."""
    return asyncio.run(_check(site, prefix))


def missing_browser(error: Exception) -> bool:
    return "Executable doesn't exist" in str(error) or "playwright install" in str(error)
