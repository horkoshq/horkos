<!-- The AGENTS.md format: plain Markdown at the repository root, no required fields; the nearest
AGENTS.md to a file wins (agents.md, checked 2026-12-14). Keep it short: it points, CONTRIBUTING rules. -->

# Working in this repository

Horkos is an open source control room for coding agents: agents plan and review, a human operator
gives the GO, and nothing lands without a review by hash. This repository holds the server and CLI
(Python, `server/`), the web app (`web/`), the desktop app (`desktop/`) and the docs site (`docs/`).

## Read first

Read the map before searching the repo.

1. [docs/contributing/code-map/index.md](docs/contributing/code-map/index.md), then the one package
   page you need. It's written from the code, so it's always current. Don't read the whole map.
2. [docs/contributing/how-it-fits.md](docs/contributing/how-it-fits.md), once: the layers, how a
   request, a ledger event and a command move through them, and where to add things.
3. The [CONTRIBUTING.md](CONTRIBUTING.md) sections for what you're changing.

## Skills

A skill is a short, checked procedure for one job this repository does again and again, pointing
to the rules and files it relies on instead of repeating them. Each is
`.claude/skills/<name>/SKILL.md`; read the one whose job you're doing.

- `ship-a-unit`: building a unit from its spec, start to pull request.
- `review-a-change`: before finishing any change, and when reviewing a pull request.
- `verify-tool-docs`: before configuring a tool, or relying on what a library, RFC or standard says.
- `update-generated-files`: after changing anything a generated file is built from.
- `write-tests`: writing or changing tests.
- `write-docs`: writing or changing a page in `docs/` or a root Markdown file.
- `change-the-ledger`: adding a ledger event type, changing a payload, or adding a stream.
- `write-a-book`: adding state rebuilt from the ledger, such as rooms, threads or files.
- `add-a-config-key`: adding a key or a section to `horkos.yaml`.
- `add-an-error-code`: adding a refusal users can see.
- `add-a-log-event`: logging something new.
- `add-an-api-route`: adding an HTTP route to the room server.
- `add-a-cli-command`: adding a `horkos` command.

## Hard rules

Each rule names the check that enforces it. The rules themselves live in CONTRIBUTING.md.

- 500 lines at most per hand-written file: `just check-lines`, and the line-cap hook.
- Modules stay under about 150 lines: review.
- Generated files change only through their command in `.horkos/generated.txt`, never by hand:
  `horkos check generated`.
- One version pin per tool: review.
- No new dependency without a reason in the pull request: review, and `just security`.
- Everything works on Linux, macOS and Windows: CI runs on all three.
- Never edit `design/` by hand: `just check-hashes`.
- Every source file says what it is in its first lines, a docstring or a leading comment:
  `just code-map` refuses a file that doesn't.
- Commits are signed off (DCO) and follow Conventional Commits: the `commit-msg` hook and the DCO
  check.
- Pull requests are squash merged, so the title is the commit message: the PR title check.
- Commits, pull request titles and descriptions credit no tool, and the only trailer is
  `Signed-off-by`: the `commit-msg` hook.
- Check a tool's current docs before configuring it, and cite them where you rely on them: review.

## Commands

| Command | What it does |
| --- | --- |
| `just check` | Every check, test, lint and type check, and the docs build |
| `just hooks-run` | Every pre-commit hook on every file |
| `just check-skills` | Checks every skill: its front matter, length, links, paths and recipes, and its line here |
| `just check-generated` | Runs `horkos check generated`: reruns each generated file's command, fails on a difference |
| `just security` | The licence check and the dependency audit |
| `just code-map` | Rewrites the code map from the code |
| `just docs` | Serves the docs site on http://localhost:8000 |

Run `just` to list every recipe.

## Before you finish

- Run the checks above, and fix what they find.
- Regenerate what's generated, with the command `.horkos/generated.txt` names, such as
  `just code-map` after adding, moving or renaming a module or changing its docstring.
- Keep the change small: one unit, one pull request. See
  [Definition of done](CONTRIBUTING.md#definition-of-done).
