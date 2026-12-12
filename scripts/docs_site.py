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

It runs Zensical from the repository root, whatever folder it starts in, with this folder on the
import path, so mkdocs.yml can use the docs_site_markdown extension. Zensical comes from the `docs`
dependency group in server/pyproject.toml; this script needs nothing else. Exit codes: 0 done,
1 a failed build or broken links. See "Documentation" in CONTRIBUTING.md.
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from docs_site_model import check_site, missing_published

ROOT = Path(__file__).resolve().parent.parent
CONFIG = "mkdocs.yml"
SITE = ROOT / "site"
# Served at any missing address, so its links are absolute and only resolve once published.
NOT_FOUND_PAGE = "404.html"
# Zensical 0.1.6 restarts its server when mkdocs.yml changes or a template is added, and the
# restart fails to bind the port it just left ("Address already in use"). `serve` runs it in a
# child process and starts it again when it stops after running at least this long.
RESTART_AFTER_SECONDS = 5.0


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


def check_links() -> int:
    if not (SITE / "index.html").is_file():
        print("error: site/ holds no built site.", file=sys.stderr)
        print("fix: run `just docs-build`.", file=sys.stderr)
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
    parser.add_argument("mode", choices=["build", "serve", "serve-once", "links"])
    parser.add_argument("--dev-addr", default=None, help="serve on this IP:PORT")
    args = parser.parse_args(argv)
    os.chdir(ROOT)
    if args.mode == "links":
        return check_links()
    extra = ["--dev-addr", args.dev_addr] if args.dev_addr else []
    if args.mode == "serve-once":
        return zensical(["serve", "--config-file", CONFIG, *extra])
    if args.mode == "serve":
        return serve(extra)
    started = time.perf_counter()
    status = zensical(["build", "--config-file", CONFIG, "--strict", "--clean"])
    if status != 0:
        print("error: the strict docs build failed; see the warnings above.", file=sys.stderr)
        return status
    print(f"Built the site into site/ in {time.perf_counter() - started:.1f} s.")
    return check_links()


if __name__ == "__main__":
    sys.exit(main())
