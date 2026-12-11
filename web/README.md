# Gatehouse web UI

This folder holds the Gatehouse web interface: a React app built with Vite and written in TypeScript.

It is a placeholder for now. It renders a single page that says the web interface is coming soon. The real interface arrives in later changes.

## Run it

From the repository root:

```sh
just web-setup
just web-dev
```

`just web-dev` starts the Vite dev server and prints the local URL to open.

Before you open a pull request, run `just check` from the repository root. It lints and checks formatting with Biome, type-checks with `tsc`, and runs the tests with Vitest, for both the server and the web UI.

See [CONTRIBUTING.md](../CONTRIBUTING.md) for the tools you need and the full list of recipes, and the [root README](../README.md) for what Gatehouse is.
