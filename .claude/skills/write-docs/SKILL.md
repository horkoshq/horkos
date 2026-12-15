---
name: write-docs
description: Write or change a page of the docs site, or a root Markdown file it publishes, in the house voice, in the nav, and passing the strict build. Use when you add or edit a page in docs, a reference page's Problems section, a diagram, an ADR, or a root file such as CONTRIBUTING.md.
---

# Write docs

The docs site is built from `docs/` in strict mode, so a broken link, a missing anchor or a
diagram without its labels fails the build. Every page reads in one voice, and a reference page
lists every refusal it can give with the code the error catalogue gives it.

## Read first

- [Documentation](../../../CONTRIBUTING.md#documentation): where pages live, the nav, front
  matter, includes, diagrams and the Docs check.
- The voice guide, `design/guidelines/04-voice-and-content.md`.
- A reference page to copy: `docs/reference/rooms.md`.

## Steps

1. Put a new page in its tab's folder under `docs/`, and add it to `docs/.nav.yml`, or to the
   folder's own `.nav.yml` where one lists that folder.
2. Start it with front matter holding a `title` and a `description`, then one `# ` heading that
   says what the page is.
3. Write in the voice guide's words: plain, exact and brief, built things in the present tense,
   and planned things with their phase.
4. Link other pages by their path in `docs/`, such as `../reference/errors.md#rooms`. In a root
   file, such as `CONTRIBUTING.md`, link by repository path: the site rewrites those links.
5. A root file is published by a page that includes it whole, as `docs/community/contributing.md`
   does: edit the root file, never the page.
6. A reference page ends with "Problems and fixes": a table of code, what happened and fix, one
   row per code its feature raises, taken from the catalogue entry in
   `server/src/horkos/errors/` (`server/src/horkos/errors/room_codes.py` for rooms), and a line
   linking that area's section of Errors.
7. Draw a diagram as a `mermaid` block with an `accTitle:` line and an `accDescr` block, and no
   colours or styles, as `docs/contributing/how-it-fits.md` does.
8. An ADR starts from `docs/adr/template.md` and follows `docs/adr/index.md`; `just check-adrs`
   checks it.
9. Never edit a generated page by hand, such as `docs/reference/configuration.md`,
   `docs/reference/errors.md`, `docs/reference/log-events.md` or `docs/contributing/code-map/`:
   the update-generated-files skill says which command writes each.
10. Build with `just docs-build`. To look at it, `just docs` serves it, after `just web-setup`
    when a page has a diagram.

## Done when

- `just docs-build` passes: strict build, links, anchors, diagram labels and no outside loads.
- The page is in the nav, with its title and description.
- Every code a reference page's feature raises has its row in Problems and fixes.
