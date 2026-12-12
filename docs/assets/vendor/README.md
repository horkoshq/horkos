# Third-party files the docs site serves

The docs site loads nothing from a third party: it serves the scripts it needs from this folder.
Every file in it except this README is copied, never committed and never edited.

- `mermaid/` holds Mermaid's single-file browser build, `mermaid.tiny.js`, with its `LICENSE` and
  `THIRD_PARTY_NOTICES`, which draw the site's diagrams. They come from `@mermaid-js/tiny` in
  `web/node_modules`, a devDependency of `web/package.json` that is there for the docs site only;
  `web/pnpm-lock.yaml` pins its version. `scripts/copy-docs-vendor.py` copies them here when
  `just docs` or `just docs-build` runs, and `.gitignore` keeps them out of git.

To update Mermaid, run `pnpm --dir web add --save-dev @mermaid-js/tiny@<version>`, which changes
`web/package.json` and the lockfile together, then `just docs-build`. See "Diagrams" in
CONTRIBUTING.md.
