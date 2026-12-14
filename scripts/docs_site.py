#!/usr/bin/env python3
"""Build, serve and check the docs site with Zensical.

    uv --directory server run --locked --group docs python ../scripts/docs_site.py MODE

Modes:
- build: build the site into site/ in strict mode, so any warning fails it, including every
  internal link or anchor that leads nowhere. Then check every link, image and anchor in the
  built HTML, offline.
- serve: build the site and serve it on http://localhost:8000, rebuilding on every change. When
  Zensical's server stops after a change to mkdocs.yml or a new template, it starts it again.
- serve-once: what `serve` runs in a child process: Zensical's server, once.
- links: check the links of the site already built in site/.
- privacy: open every page of the site already built in site/, or in the folder --site names, in
  headless Chromium and fail on any request to another host. See scripts/docs_site_browser.py.

Before building, `build` fails on any Mermaid diagram without an accTitle and an accDescr (see
scripts/docs_site_diagrams.py). After the link check, it fails on anything the built HTML or CSS
would load from another host (see scripts/docs_site_privacy.py).

It runs Zensical from the repository root, whatever folder it starts in, with this folder on the
import path, so mkdocs.yml can use the docs_site_markdown extension. Zensical comes from the `docs`
dependency group in server/pyproject.toml; this script needs nothing else. Exit codes: 0 done,
1 a failed build or broken links. See "Documentation" in CONTRIBUTING.md.
"""

from __future__ import annotations

import argparse
import os
import re
import signal
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

from docs_site_diagrams import check_sources
from docs_site_model import check_site, missing_published
from docs_site_privacy import RULE, scan_site

ROOT = Path(__file__).resolve().parent.parent
CONFIG = "mkdocs.yml"
SITE = ROOT / "site"
# Served at any missing address, so its links are absolute and only resolve once published.
NOT_FOUND_PAGE = "404.html"
# Zensical 0.1.6 restarts its server when mkdocs.yml changes or a template is added, and the
# restart fails to bind the port it just left ("Address already in use"). `serve` runs it in a
# child process and starts it again when it stops after running at least this long.
RESTART_AFTER_SECONDS = 5.0
_SITE_URL = re.compile(r"^site_url:\s*(?P<url>\S+)\s*$", re.MULTILINE)


def site_url() -> urllib.parse.SplitResult:
    """site_url from mkdocs.yml: its host is the site's own, its path where pages are served."""
    found = _SITE_URL.search((ROOT / CONFIG).read_text(encoding="utf-8"))
    if not found:
        raise SystemExit(f"error: {CONFIG} sets no site_url.")
    return urllib.parse.urlsplit(found["url"])


def zensical(args: list[str]) -> int:
    """Run a Zensical command in this process, so it can import this folder's extension."""
    import click  # noqa: PLC0415 - only the build and serve modes need the docs group.
    from zensical.main import cli  # noqa: PLC0415

    try:
        cli.main(args=args, prog_name="zensical", standalone_mode=False)
    except click.ClickException as error:
        error.show()
        return 1
    except click.exceptions.Abort:
        return 1
    except SystemExit as error:
        return error.code if isinstance(error.code, int) else 1
    except Exception as error:  # noqa: BLE001 - Zensical reports build errors as exceptions.
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def _site_missing(site: Path = SITE) -> bool:
    if (site / "index.html").is_file():
        return False
    print(f"error: {site} holds no built site.", file=sys.stderr)
    print("fix: run `just docs-build`.", file=sys.stderr)
    return True


def check_diagrams() -> int:
    problems = check_sources(ROOT)
    for problem in problems:
        print(f"error: {problem}.", file=sys.stderr)
    if problems:
        print(
            "fix: add an `accTitle:` line and an `accDescr:` line (or an `accDescr { ... }` block) "
            'to each diagram, so screen readers can announce it. See "Diagrams" in '
            "CONTRIBUTING.md.",
            file=sys.stderr,
        )
        return 1
    return 0


def check_static_privacy() -> int:
    started = time.perf_counter()
    requests, files = scan_site(SITE, [site_url().hostname or ""])
    for request in requests:
        print(f"outside request: {request}", file=sys.stderr)
    if requests:
        print(f"{len(requests)} outside request(s) in {files} files. {RULE}", file=sys.stderr)
        print(
            "fix: serve the file from docs/assets/ and load it by a relative path.",
            file=sys.stderr,
        )
        return 1
    elapsed = time.perf_counter() - started
    print(
        f"Privacy: no HTML page or stylesheet of {files} loads from another host ({elapsed:.1f} s)."
    )
    return 0


def check_runtime_privacy(site: Path) -> int:
    if _site_missing(site):
        return 1
    from docs_site_browser import INSTALL_FIX, check, missing_browser  # noqa: PLC0415

    started = time.perf_counter()
    try:
        report = check(site, site_url().path or "/")
    except Exception as error:  # noqa: BLE001 - Playwright reports a missing browser this way.
        if not missing_browser(error):
            raise
        print("error: Playwright's Chromium isn't installed.", file=sys.stderr)
        print(INSTALL_FIX, file=sys.stderr)
        return 1
    problems = report.problems()
    elapsed = time.perf_counter() - started
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    drawn = f"{report.diagrams} diagram{'' if report.diagrams == 1 else 's'}"
    counts = f"{len(report.pages)} pages, {report.requests} requests, {drawn} drawn"
    if problems:
        print(f"{len(problems)} problem(s) in {counts} ({elapsed:.1f} s).", file=sys.stderr)
        print(f"{RULE} Serve it from docs/assets/ instead.", file=sys.stderr)
        return 1
    print(
        f"Privacy in Chromium: {counts}, every request to the local server; "
        f"the canary page's outside request was caught ({elapsed:.1f} s)."
    )
    return 0


def check_links() -> int:
    if _site_missing():
        return 1
    started = time.perf_counter()
    problems = check_site(SITE, skip=[NOT_FOUND_PAGE])
    pages = sum(1 for _ in SITE.rglob("*.html"))
    for problem in problems:
        print(f"broken link: {problem}", file=sys.stderr)
    for path in missing_published(SITE):
        print(f"error: the site doesn't serve {path}, whose address is published.", file=sys.stderr)
        print("fix: restore it under docs/, or run `just config-docs`.", file=sys.stderr)
        return 1
    elapsed = time.perf_counter() - started
    if problems:
        print(f"{len(problems)} broken link(s) in {pages} pages.", file=sys.stderr)
        print("fix: correct each link in its Markdown source, then build again.", file=sys.stderr)
        return 1
    print(f"Links: every internal link and anchor in {pages} pages resolves ({elapsed:.1f} s).")
    return 0


def _stop(signum: int, _frame: object) -> None:
    raise SystemExit(128 + signum)


def serve(extra: list[str]) -> int:
    """Run Zensical's server, and start it again each time it stops on its own after running."""
    command = [sys.executable, str(Path(__file__).resolve()), "serve-once", *extra]
    # Stopped by a signal, this process stops the server too, so none is left behind.
    signal.signal(signal.SIGTERM, _stop)
    while True:
        started = time.monotonic()
        child = subprocess.Popen(command)  # noqa: S603 - this script, with our own arguments.
        try:
            status = child.wait()
        except KeyboardInterrupt:
            return 0
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
        if status == 0 or time.monotonic() - started < RESTART_AFTER_SECONDS:
            return status
        print("Zensical's server stopped after a change; starting it again.", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build, serve and check the docs site.")
    parser.add_argument("mode", choices=["build", "serve", "serve-once", "links", "privacy"])
    parser.add_argument("--dev-addr", default=None, help="serve on this IP:PORT")
    parser.add_argument(
        "--site", type=Path, default=SITE, help="privacy: check the built site in this folder"
    )
    args = parser.parse_args(argv)
    site = args.site.resolve()
    os.chdir(ROOT)
    if args.mode == "links":
        return check_links()
    if args.mode == "privacy":
        return check_runtime_privacy(site)
    extra = ["--dev-addr", args.dev_addr] if args.dev_addr else []
    if args.mode == "serve-once":
        return zensical(["serve", "--config-file", CONFIG, *extra])
    if args.mode == "serve":
        return serve(extra)
    if check_diagrams() != 0:
        return 1
    started = time.perf_counter()
    status = zensical(["build", "--config-file", CONFIG, "--strict", "--clean"])
    if status != 0:
        print("error: the strict docs build failed; see the warnings above.", file=sys.stderr)
        return status
    print(f"Built the site into site/ in {time.perf_counter() - started:.1f} s.")
    return check_links() or check_static_privacy()


if __name__ == "__main__":
    sys.exit(main())
