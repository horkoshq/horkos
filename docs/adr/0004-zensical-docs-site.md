---
title: "ADR-0004: Zensical for the docs site"
description: "The docs site is built with Zensical from mkdocs.yml, pinned in server/uv.lock, with a strict build and link check as a required check."
status: Accepted
date: 2026-12-12
decided: 2026-12-11
---

# ADR-0004: Zensical for the docs site

**Status:** Accepted. **Date:** 12 Dec 2026. **Decided:** 11 Dec 2026.

## Context and problem

Horkos needs a docs site that publishes the pages in `docs/`, the root files such as `CONTRIBUTING.md` and the design guidelines, without copying them. The question is which tool builds it.

The site must wear the design system: its fonts, colour tokens and logo, served from the site itself. A broken page or link must fail the pull request that causes it, so the build must be strict and run in CI as a required check. The site must load no third-party scripts or fonts. And the content must stay in this repository, reviewed like any other change.

## Decision drivers

- The design system's theme, from its tokens, in light and dark.
- A strict build and an internal link check, run by `just docs-build` and required on every pull request.
- No third-party scripts, fonts or trackers.
- Content and config in the repository, with no hosted editor as a second source.
- One toolchain the repository already has, pinned once.

## Options considered

### Material for MkDocs

- Good: the theme the design spec was written against, mature, and configured by `mkdocs.yml`.
- Bad: in maintenance mode, with critical fixes only, until its end of life on 5 May 2027, after a six-month extension. A new site would start on a tool with months left.

### Zensical

- Good: built by the team behind Material for MkDocs as its successor. It reads `mkdocs.yml`, keeps Material's look and supports the same Markdown extensions.
- Good: a Python package, so it comes from the `docs` dependency group in `server/pyproject.toml` and adds no toolchain.
- Good: a strict build, link validation in `mkdocs.yml`, and native support for the awesome-nav plugin's `.nav.yml` files.
- Bad: pre-1.0. Version 0.1.6 is current, and the project says it stays on the 0.x line while its module system takes shape.
- Bad: no native versioned docs yet. A transitional fork of mike covers them until native support lands, with no date given.

### Starlight on Astro

- Good: a full docs theme with search, i18n and components, on a widely used framework.
- Bad: a second Node.js build in CI for docs. It does not read `mkdocs.yml` or the Markdown extensions the site uses, so the theme and the includes of root files would be rebuilt from scratch.

### Docusaurus

- Good: built on React, like the web UI, with versioned docs built in.
- Bad: it needs Node.js 20 or later and ships a React app to every page. As with Starlight, the theme, the includes and the link rewriting would be rebuilt from scratch.

### GitBook

- Good: a hosted editor that non-developers can use, with Git Sync to a repository.
- Bad: Git Sync needs the GitBook app allowed to bypass branch protection on the synced branch, so changes could reach `main` without the required checks.
- Bad: no custom CSS, HTML or JS on any plan, so the design system's theme cannot be applied.
- Bad: GitBook publishes the site from its own service. No build runs in CI, so a broken link cannot fail a pull request.

## Decision

Chosen: Zensical, because it meets every driver today with the Python toolchain the repository already has, and it keeps `mkdocs.yml` as the config.

- Zensical is pinned once, in `server/uv.lock`, through the `docs` dependency group.
- `just docs-build` builds in strict mode and checks every internal link and anchor in the built HTML. The required Docs check runs it on every pull request.
- The theme maps Zensical's variables to design tokens only, in `docs/assets/stylesheets/extra.css`. Fonts are served from the site.
- `scripts/docs_site_markdown.py` rewrites repository links in included files so they lead to the right page on the site.

## Consequences

- Good: one build for the site, from the same lockfile as the server's tools, run the same way locally and in CI.
- Good: the content stays in the repository, and every change to it passes the required checks.
- Bad: Zensical is pre-1.0, so a minor version may break the build. Read its changelog on every bump of `server/uv.lock`, and build and look at the site before merging the bump.
- Bad: versioned docs will go through the transitional mike fork until Zensical supports them natively. That work is P1.17-1.
- Bad: `docs_site_markdown` is a Markdown extension the project writes and maintains, with its own tests.
- Good: `mkdocs.yml` compatibility keeps an exit path. The config, the pages, the awesome-nav `.nav.yml` files and the Markdown extensions are MkDocs formats, so another MkDocs-compatible tool could build the site.
- Watch: a Zensical release that drops `mkdocs.yml` support, or a long gap in releases. Either calls for a new ADR.

## Links

- [Material for MkDocs](https://squidfunk.github.io/mkdocs-material/): "End of life on May 5, 2027", checked 12 Dec 2026.
- [Zensical: upcoming changes](https://zensical.org/upcoming-changes/): the six-month extension, and the 0.x release line, checked 12 Dec 2026.
- [zensical on PyPI](https://pypi.org/project/zensical/): 0.1.6, released 8 Dec 2026, checked 12 Dec 2026.
- [Zensical: mike](https://zensical.org/docs/compatibility/mkdocs/mike/) and [roadmap](https://zensical.org/roadmap/): the transitional fork and planned native versioning, checked 12 Dec 2026.
- [Zensical: MkDocs plugins, awesome-nav](https://zensical.org/docs/compatibility/mkdocs/plugins/#awesome-nav), checked 12 Dec 2026.
- [Starlight](https://starlight.astro.build/getting-started/), [Docusaurus installation](https://docusaurus.io/docs/installation) and [versioning](https://docusaurus.io/docs/versioning), checked 12 Dec 2026.
- [GitBook: Git Sync troubleshooting](https://gitbook.com/docs/getting-started/git-sync/troubleshooting) and [customization](https://gitbook.com/docs/publishing-documentation/customization), checked 12 Dec 2026.
- [Docs site](../design/docs-site.md): how the site maps the tokens onto its theme.
