# Contributing to Horkos

Thank you for your interest in Horkos. This guide explains how to propose a change and what a change needs before it can be merged. Horkos is in early development and has one maintainer. Much of it does not exist yet. Read [ROADMAP.md](ROADMAP.md) to see what is planned and in what order.

## Ways to help

- **Report bugs.** Open an issue with the [bug report form](https://github.com/horkoshq/horkos/issues/new?template=bug_report.yml). Give the steps to reproduce, what you expected and what happened.
- **Improve the docs.** Fix anything that is wrong, unclear or missing, or report it with the [documentation form](https://github.com/horkoshq/horkos/issues/new?template=docs.yml).
- **Write code.** Pick an open issue, or propose a change as described below.
- **Give design feedback.** Comment on proposals and open questions in [GitHub Discussions](https://github.com/horkoshq/horkos/discussions), and on proposed ADRs in their pull requests.

If you think you have found a security issue, do not open an issue. Follow [SECURITY.md](SECURITY.md).

## Before you start

You can open a pull request directly for a small fix: a typo, a broken link or an obvious one-line bug. For anything bigger, open an issue or start a Discussion first. To propose a feature, use the [feature request form](https://github.com/horkoshq/horkos/issues/new?template=feature_request.yml). Describe the problem before the solution. A change is agreed when a maintainer confirms the problem and the approach in that issue or Discussion. Changes to the architecture also need an ADR, as described in [GOVERNANCE.md](GOVERNANCE.md): copy [the template](docs/adr/template.md) and follow the steps in the [ADR index](docs/adr/index.md). A pull request for a large change that was not agreed first may be closed, however good the code is. Asking first saves your time.

Issues and pull requests are labelled by type, area and status. Issues marked `good first issue` or `help wanted` are good places to start. The labels are defined in [`.github/labels.yml`](.github/labels.yml) and a workflow applies that file to the repository, so propose a label change in a pull request to that file.

## Development setup

Linux, macOS and native Windows are all supported, and everything below works on each. [docs/get-started/platforms.md](docs/get-started/platforms.md) lists the supported versions, what to install on each system, and the known limits.

You need:

- [Python](https://www.python.org/downloads/), at a version that `requires-python` in `server/pyproject.toml` allows. uv can also [install Python for you](https://docs.astral.sh/uv/guides/install-python/).
- [uv](https://docs.astral.sh/uv/getting-started/installation/), which manages the Python server's environment and dependencies.
- [Node.js](https://nodejs.org/en/download), at the version in `web/.node-version`, for the web UI.
- pnpm, through [Corepack](https://github.com/nodejs/corepack#readme). Node.js 25 and later no longer include Corepack, so install it with `npm install --global corepack@latest`, then run `corepack enable`. Corepack then uses the pnpm version pinned in `web/package.json`.
- [just](https://just.systems/man/en/packages.html), the task runner. CI and the dev container use the version in `.just-version`. To install that version, run `uv run --no-project python scripts/install-just.py ~/.local/bin`, or name any other directory on your `PATH`. The script checks the download against the SHA-256 pinned in `.just-checksums`, the one place the checksums live.
- [Rust through rustup](https://www.rust-lang.org/tools/install), for the desktop app. You don't need to pick a Rust version: rustup installs the toolchain pinned in `desktop/rust-toolchain.toml`, with rustfmt and Clippy, the first time a `desktop-*` recipe runs.
- [Tauri's system prerequisites](https://v2.tauri.app/start/prerequisites/), for the desktop app. On Linux that means WebKitGTK 4.1 and a few other system packages; the page gives the install command for each distribution. On macOS, the Xcode Command Line Tools are enough: run `xcode-select --install`. On Windows, install the Visual Studio Build Tools with **Desktop development with C++**, and use Rust's MSVC toolchain; WebView2 is already part of Windows. You don't need the Tauri CLI.

Then, from the repository root:

```sh
just setup
just check
```

`just setup` installs the server, web and desktop dependencies and the git hooks. `just check` runs the same checks a pull request must pass. For a ready-made setup, use the [dev container](docs/get-started/platforms.md#dev-container).

**On Windows**, install [Git for Windows](https://gitforwindows.org/) and work in PowerShell; you don't need bash. The commands are the same, except the folder you install `just` into:

```powershell
uv run --no-project python scripts/install-just.py "$HOME\.local\bin"
just setup
just check
```

`just` runs each recipe with Windows PowerShell there, and with bash on Linux and macOS. Every recipe line is one command that means the same in both, so a recipe never uses `&&`, pipes, redirection or `$(...)`: anything more goes in a standard-library Python script in `scripts/`.

Every task is a `just` recipe. Run `just` on its own to list them. Each recipe runs from the repository root. The `server-*` recipes work on the Python project in `server/`, the `web-*` recipes work on the web UI in `web/`, the `desktop-*` recipes work on the Tauri app in `desktop/`, and the aggregate recipes run them together. The parts of an aggregate recipe run in parallel.

| Recipe | What it does |
| --- | --- |
| `just setup` | Runs `server-setup`, `web-setup` and `desktop-setup`, then `hooks-install`. |
| `just lint` | Runs `server-lint`, `web-lint` and `desktop-lint`. It changes no files. |
| `just fmt` | Runs `server-fmt`, `web-fmt` and `desktop-fmt`. |
| `just typecheck` | Runs `server-typecheck` and `web-typecheck`. |
| `just test` | Runs `server-test`, `web-test`, `desktop-test` and `scripts-test`, which includes the hook tests. |
| `just check` | Runs `check-lines`, `check-hashes`, `check-adrs`, `docs-build`, `examples-check`, `lint`, `typecheck` and `test`, all in parallel. |
| `just build` | Runs `server-build`, `web-build` and `desktop-build`. |
| `just dev` | Starts the web dev server with `web-dev`. |
| `just hooks-install` | Installs the `pre-commit`, `commit-msg` and `pre-push` git hooks with `pre-commit install`. |
| `just hooks-run` | Runs every pre-commit hook on every file. |
| `just hooks-test` | Runs the tests for the git hook scripts in `scripts/hooks/`. |
| `just server-*` | `server-setup` installs the server and its dev tools from `server/uv.lock` with `uv sync --locked`. `server-lint` runs `ruff check` and `ruff format --check`, changing no files, and `server-fmt` applies Ruff's fixes and formats. `server-typecheck` runs Pyright in strict mode on `src/` and `tests/`. `server-test` runs pytest in parallel, one worker per CPU with pytest-xdist, and fails under 90% branch coverage. Extra arguments go to pytest: `just server-test -n 0` runs in one process, for a debugger, and `--no-cov --shard 1/3` runs the first of three shards, as CI does on Windows. `server-build` builds the wheel and the sdist into `server/dist/`. |
| `just web-*` | `web-setup` installs from `web/pnpm-lock.yaml` with `pnpm install --frozen-lockfile`. `web-lint` runs `biome ci`, changing no files, and `web-fmt` applies Biome's safe fixes and formats. `web-typecheck` runs `tsc -b` in strict mode. `web-test` runs Vitest and fails under 90% coverage. `web-build` type-checks, then builds into `web/dist/` with Vite. `web-dev` starts the Vite dev server. |
| `just desktop-*` | `desktop-setup` downloads the crates from `desktop/src-tauri/Cargo.lock` with `cargo fetch --locked`. `desktop-lint` runs `cargo fmt --check`, then Clippy with every warning an error, changing no files, and `desktop-fmt` formats. `desktop-test` runs `cargo test`. `desktop-build` builds in release and production mode into `desktop/src-tauri/target/release/`. `desktop-run` builds in debug mode and opens the window. |
| `just examples-check` | Validates every example in `examples/`, shows its models, checks its role files and renders every agent's role. |
| `just roles-copy` | Copies the role library into the package and the examples, and writes the Role library pages. |

The `desktop-*` recipes use plain `cargo`, run in `desktop/` so that rustup finds the pinned toolchain, and point cargo at `desktop/src-tauri/Cargo.toml`.

### Git hooks

The repository uses [pre-commit](https://pre-commit.com/) to run checks when you commit and push. You don't need to install it: the recipes run it with `uvx`. `just setup` installs the hooks, and `just hooks-install` installs them on their own. The hooks and their versions are pinned in `.pre-commit-config.yaml`.

When you commit, the hooks check the files you staged:

- Every file: merge conflict markers, files over 500 KB, YAML, TOML and JSON syntax, a newline at the end, trailing whitespace, LF line endings, private keys, a shebang on executable files, broken symlinks, and secrets, with gitleaks.
- `server/`: Ruff applies its lint fixes and formats the code, then Pyright type-checks the project.
- `web/`: Biome applies its safe fixes and formats the code.
- `desktop/`: `cargo fmt --check` checks the formatting. Clippy is too slow for a commit hook, so it runs in `just check` and CI.

The `commit-msg` hooks then check the message. They reject a commit with no `Signed-off-by:` trailer (see [Sign your commits](#sign-your-commits-dco)), a message with tool attribution (see [AI-assisted contributions](#ai-assisted-contributions)), and a first line that breaks the [commit rules](#commits).

This repository's own hooks are standard-library Python scripts in `scripts/hooks/`, run with `uv run --no-project python`, never through a shell or a shebang, so they work the same on Windows. `just hooks-test` runs their tests.

When you push, the `pre-push` hook scans what the push publishes for private terms. It passes at once unless you keep a private term list: see [Private term scan](#private-term-scan).

When a hook changes a file, the commit stops. Check the change, stage it and commit again. To run every hook on every file, run `just hooks-run`. To skip a hook for one commit, set `SKIP` to its id, for example `SKIP=pyright git commit -s`. CI runs the same checks, so a check you skip must still pass on the pull request.

## Continuous integration

The CI workflow, `.github/workflows/ci.yml`, runs on every pull request and every push to `main`. It runs on Linux (`ubuntu-latest`), macOS and Windows (`windows-latest`). macOS runs on Depot's Apple silicon runners (`depot-macos-latest`) for pushes to `main` and pull requests from this repository's own branches, and on GitHub's `macos-latest` for pull requests from forks, so no fork runs on the project's Depot account:

- **Server:** `server-lint`, `server-typecheck`, `server-test`, `examples-check`, `scripts-test` and `docs-build`, on Python 3.12 and 3.13 on Linux, and on Python 3.13 on macOS and Windows. Windows splits the tests into three shards, one job each, with `just server-test --no-cov --shard 1/3` and so on, so they finish as soon as the other systems' tests do; the Linux and macOS jobs keep the 90% coverage gate. One run uploads the coverage report as an artifact.
- **Web:** `web-setup`, `web-lint`, `web-typecheck`, `web-test` and `web-build`.
- **Desktop:** `desktop-lint` and `desktop-test`. On Linux, it first installs the system packages in `desktop/linux-packages.txt`, the same list the dev container installs. On Windows, Rust builds with the MSVC toolchain.
- **Hooks:** `hooks-test`, then every pre-commit hook on every file, on Linux and Windows.
- **Tooling:** on Linux, macOS, Windows x64 and Windows arm64 (`windows-11-arm`), `scripts/ci/prove_tooling.py` proves end to end what the tests can only simulate. It installs `just` from its release archive (a zip on Windows), checked against `.just-checksums`. In a temporary clone checked out with `core.autocrlf=true`, it runs `just check-hashes` and `just hooks-install`, has the commit-msg hooks reject an unsigned, non-Conventional commit and pass a signed-off one, and has the pre-push hook block a push holding a term from an invented private term list, then let the same push through with no list. It runs `just check-generated` on the clean checkout and checks that nothing changed. Finally it runs a real process tree past a `horkos check generated` timeout and checks that no process in it survives. You can run each part locally, from a clean checkout: `uv run --no-project python scripts/ci/prove_tooling.py hooks`, `generated`, `timeout` or `just`.

On Windows, `just` runs every recipe line with Windows PowerShell 5.1, the shell the `justfile` names, so the Windows legs also prove that the recipes mean the same there as in bash.

Each step runs the same `just` recipe you run locally, with the tool versions pinned in the repository, so passing locally and passing in CI mean the same thing. The check that matters is **CI passed**. It succeeds only when every job above succeeds on every platform, Windows legs and the Tooling job included, so it is the one to watch on your pull request. [docs/get-started/platforms.md](docs/get-started/platforms.md) lists what each system runs.

## Security checks

These workflows look for secrets, vulnerabilities and licence problems:

- **Security** (`.github/workflows/security.yml`) runs on every pull request, every push to `main`, weekly, and on demand. It has four jobs:
  - **Secrets:** [gitleaks](https://github.com/gitleaks/gitleaks) scans the pull request's commits, or the full history of every branch on the other events. It redacts any secret it finds, uploads its findings to code scanning, and fails the job. The gitleaks version is the one pinned on its pre-commit hook in `.pre-commit-config.yaml`.
  - **Licences:** `horkos check licenses` checks the licence of every Python, web and desktop dependency against `.horkos/licenses.toml`.
  - **Audit:** [pip-audit](https://github.com/pypa/pip-audit) checks every package in `server/uv.lock`, and `pnpm audit` checks the web dependencies. The job fails on any known vulnerability that has a fixed version, and lists the ones with no fix yet without failing.
  - **Dependency review:** on pull requests only, [dependency-review-action](https://github.com/actions/dependency-review-action) checks the dependencies the pull request adds or changes, as GitHub's dependency graph sees them. It fails on a vulnerability of high or critical severity, or on a licence outside the allow list in `.github/dependency-review-config.yml`, which must equal the one in `.horkos/licenses.toml`. A server test fails if the two lists differ.

  **Security passed** succeeds only when every job succeeds. Dependency review counts as passed outside pull requests.
- **CodeQL** (`.github/workflows/codeql.yml`) analyses the GitHub Actions workflows, the JavaScript and TypeScript, the Python and the Rust code with the `security-extended` queries, on every pull request, every push to `main`, and weekly. It builds nothing.
- **Scorecard** (`.github/workflows/scorecard.yml`) runs the [OpenSSF Scorecard](https://github.com/ossf/scorecard) checks on `main` and publishes the results.
- **Dependabot** (`.github/dependabot.yml`) proposes updates once a week for the uv, pnpm and Cargo dependencies, the actions, the pre-commit hooks and the dev container. Minor and patch updates come in one pull request per ecosystem, and each major update in its own. A new release must be 5 days old before it is proposed. The DCO check skips Dependabot's own commits in Dependabot's pull requests, because Dependabot cannot sign off.

All their results show in the repository's code scanning and Dependabot alerts.

Run the licence check and the audit locally with `just security`, or one at a time with `just licenses-check` and `just deps-audit`. They need the network, so `just check` leaves them out. The lowest severity of web advisory the audit shows is `web_audit_level` in the `justfile`.

**When the licence check fails**, follow [Licence check](docs/reference/licence-check.md): it says when the licence is one already allowed under another name, when to add an exception with its reason, and when to replace the dependency.

**Tool versions updated by hand.** Dependabot does not update these files, so update them in a pull request of their own: `web/.node-version`, `desktop/rust-toolchain.toml`, `.just-version` with the checksums in `.just-checksums`, `.age-version` with the checksums in `.age-checksums` (age, which CI installs with `scripts/install-age.py` for the encrypted backup tests), and `required-version` in `server/pyproject.toml`.

## Private term scan

Horkos is public, so names, IDs, emails and paths from private work must never reach it: not in files, file names, commit messages, author details, branch names, or pull request titles and bodies. A list of those terms can't live in the repository, because the list itself would leak what it protects. `horkos check terms` scans text against a private list that lives only on a maintainer's machine.

**Keeping a list.** Any maintainer can keep a list anywhere outside the repository and point at it with `horkos check terms --list <path>`, the `HORKOS_PRIVATE_TERMS` environment variable or `git config horkos.privateTerms <path>`; the first set wins. [Private term scan](docs/reference/private-terms.md) gives the list's format, how a path is read, and what each mode scans: files, a push's `--range`, `--all-history` and `--stdin`.

**The pre-push hook.** `just hooks-install` installs a `pre-push` hook that runs `horkos check terms --range` on exactly the commits being pushed, and scans the local and remote branch names too. `scripts/hooks/check_terms.py` explains how it reads the refs pre-commit gives it for an update, a new branch, a deleted branch and a first push. pre-commit checks only the first branch of a push that names several, so push one branch at a time when you have a list. **Contributors without a list aren't affected:** with no list set, the hook prints one notice line and passes.

**Before you post a pull request**, scan its title and body:

```sh
gh pr view <n> --json title,body --jq '.title + "\n" + .body' | horkos check terms --stdin
```

**CI has no job for it, by design.** No list exists in CI, and putting one there would publish it. The scan runs only where a maintainer keeps a list.

**If a term already reached a pushed branch**, rewrite the commits that hold it before the pull request merges (`git rebase -i`, and `git commit --amend --reset-author` for author details), then force-push the branch. If it reached `main`, don't open a public issue or pull request about it, because that would spread it further: report it to the maintainer privately, as `SECURITY.md` describes.

## Design files

`design/` is exported from the Horkos design system, byte for byte: tokens, the state vocabulary, fonts, logos, icons and guidelines. Don't edit those files by hand. `design/SHA256SUMS` lists the SHA-256 of every exported file, and `horkos check hashes design/SHA256SUMS --complete design` fails on any file that differs, is missing or is not listed. `just check` runs it, and so does the **Design files** job in `.github/workflows/repo-checks.yml`.

A design change starts in the design system. Its files are then exported again and replace the old ones together with `SHA256SUMS`, in one commit. `design/README.md` explains how. To propose a change, open an issue. Read the guidelines in `design/guidelines/` (start with `overview.md` and the state vocabulary) and the component guidelines in `design/components/`.

The `horkos` command reads `states.json` and the two CLI banners at run time, so the wheel ships copies of them in `server/src/horkos/data/`. After a design export, copy them again with `uv run --no-project python scripts/copy-design-data.py` and commit the copies with the export. They are listed in `.horkos/generated.txt`, so `horkos check generated` fails if a copy differs from its source.

## Documentation

The docs site, [horkoshq.github.io/horkos](https://horkoshq.github.io/horkos/), is built with [Zensical](https://zensical.org/) from `mkdocs.yml` and the pages in `docs/`. Zensical comes from the `docs` dependency group in `server/pyproject.toml`, so its only pin is `server/uv.lock`.

- `just docs` serves the site on http://localhost:8000/horkos/ and rebuilds it on every change. Adding a template to `docs/overrides/` or changing `mkdocs.yml` makes Zensical restart its server, which then can't bind its port; `just docs` starts it again for you.
- `just docs-build` builds it into `site/` in strict mode, so any warning fails, then checks every internal link, image and anchor in the built HTML, offline, and that nothing in it loads from another site. It takes about a second, so `just check` runs it.

Write every page in the voice of `design/guidelines/04-voice-and-content.md`: plain, exact and brief, with no hype and no exclamation marks. Describe what is built in the present tense; anything planned says so and names its phase.

**Where pages live.** Hand-written pages are in `docs/`, one folder per tab: `get-started/`, `concepts/`, `design/` and `community/`. `adr/` holds the architecture decision records, shown under Community. The nav is in `docs/.nav.yml`, not in `mkdocs.yml`: Zensical reads it with its built-in support for the awesome-nav plugin, and a folder entry such as `adr` takes its pages from that folder's own `.nav.yml`, which lists every ADR with one glob. Add a page to the nav, give it a `title` and a `description` in its front matter, and link other pages by their path in `docs/`. `docs/overrides/` holds the theme's template overrides and `docs/assets/stylesheets/extra.css` the theme's CSS, which uses design tokens only. `docs/assets/brand/` holds byte-exact copies of design files, written by `scripts/copy-docs-assets.py` and listed in `.horkos/generated.txt`: never edit them.

**Includes.** The design guidelines and the root files (this file, `SECURITY.md`, `ROADMAP.md` and the others) are published without copying them. A page in `docs/design/` or `docs/community/` holds front matter and one line, `--8<-- "CONTRIBUTING.md"`, which includes the file whole; its `source` front matter points its edit button at that file. Keep writing links in those files as repository paths, which work on GitHub. `scripts/docs_site_markdown.py` rewrites them for the site: a file that a page publishes, as `pages` in `mkdocs.yml` lists, leads to that page, and any other file leads to GitHub.

**Diagrams.** Draw a diagram as a ```` ```mermaid ```` block, so it reads as a diagram on GitHub too; `docs/reference/engines.md` has one. Give each an `accTitle:` line and an `accDescr:` line (or an `accDescr { ... }` block): screen readers announce the diagram by them, and `just docs-build` fails, naming the file and line, on a diagram without both. Never set colours, fonts or styles in a diagram (`style`, `classDef`, `%%{init}%%` or front matter): `docs/assets/javascripts/diagrams.js` draws every diagram from the design tokens, in all four themes, and again when the reader switches theme. Preview with `just docs`, after `just web-setup`: Mermaid is served from the site, copied from `web/node_modules` as `docs/assets/vendor/README.md` explains.

**The Docs check.** Nothing on the site loads from other sites, as `PRIVACY.md` promises, and two checks keep it so. `just docs-build` fails on any script, stylesheet, font, image, icon or frame the built HTML or CSS takes from another host; plain links are fine. `just docs-privacy-check` opens every page of the built site in headless Chromium and fails on any request to another host, naming the page and the URL; install its Chromium once with `uv --directory server run --locked --group docs playwright install --only-shell chromium`. To use something from another site, serve a copy from `docs/assets/`. The **Docs** job in `.github/workflows/docs.yml` runs both on every pull request, and on `main` it publishes the site to GitHub Pages. A weekly run checks the external links with lychee and fails on a broken one without blocking any pull request.

## Adding a command

Every `horkos` command prints through the output kit in `server/src/horkos/output/`, which follows `design/guidelines/05-terminal-and-cli.md`. Don't print with `print` or `typer.echo`, and don't write colours, symbols or state labels yourself: the kit takes them from the design system.

**Register it** with `horkos.output.command` on an app made with `horkos.output.new_app`. Give it a home group and a one-line description, in sentence case with no full stop, and the bare `horkos` home screen lists it. The groups are `GET_STARTED`, `EVERY_DAY`, `CHECKS` and `HISTORY`, for commands that look at what happened in the room, such as `horkos ledger`. The design system orders the first three; `HISTORY` and any new group name are shown after them, in the order they are first registered. Leave `group` out for a command that tools run rather than people. For a command that takes an argument, `usage` sets the line the home screen shows, such as `horkos go <turn>`.

```python
from horkos.output import EVERY_DAY, Console, ExitCode, command, state, state_item

@command(room_app, "status", help="Show push turns and units by state.",
         group=EVERY_DAY, description="Show push turns and units by state")
def status_command(out: Console) -> None:
    units = load_units()  # Your code.
    if units is None:
        out.fail("Can't reach the room server.", "start it with horkos serve, then retry.")
    out.items([state_item(state("unit", u.state), u.id, u.sha, u.title) for u in units])
    out.summary("2 units ready for GO.", "horkos go T-18", "to confirm")
```

The command's first parameter is the `Console` the kit passes it. Its other parameters are ordinary Typer options and arguments. The kit adds `--color`, `--ascii`, `--json` and `--quiet` to every command and to the root, so `horkos --json status` and `horkos status --json` mean the same thing.

**Print with the writers:**

- `out.items(rows)` prints item lines, aligned with spaces: a symbol, a label, an id, a 9-character SHA and a title. Build a row with `state_item(state(group, id), ...)` for a state from `states.json`, or `tone_item(ToneName.DANGER, ...)` for a tone. A check uses `go` for a pass, `danger` for a failure, `attention` for a warning and `neutral` for an exception.
- `out.heading(text)` prints a plain heading with a blank line before it.
- `out.summary(text, command, purpose)` prints the closing line and the next command to run, in the accent.
- `out.facts(rows)` prints lines of columns with no symbol, the first one dim as a label, such as `Default   8787`. The last column wraps to fit the terminal. It prints nothing with `--json`.
- `out.fail(what, fix, code)` prints `error: <what happened>` and `fix: <what to do>` on standard error and exits with `code`. A check ends with `out.finish(ok=..., summary=..., fix=...)`, which prints the summary, or the error and fix when it failed, and exits 1 on failure.
- `confirm_typed(out, value, 9, action="give GO")` asks the operator to type the first characters of a value. It refuses when standard input is not a terminal, and it has no flag that skips it.

Text from outside, such as file names, package names or command output, is cleaned of control characters by every writer. Pass it as it is.

**Exit with an `ExitCode`:** `OK` (0), `FAILED` (1) when a check or command failed or the environment stopped it, `USAGE` (2) for a usage error, `CONFIG` (3) when a config, policy or manifest file is invalid, and `REFUSED` (4) when a gate refused. In the checks, raise `CheckError`, `UsageError` or `ConfigError` from `horkos.checks.files` with the fix as the second argument: each carries its exit code.

**Support `--json`.** With `--json`, the writers print nothing; `out.finish` prints the items, the result and the summary as one JSON document, with the state ids from `states.json` and no symbols or colour. A command that doesn't end with `finish` prints its own document with `out.json(...)` when `out.json_mode` is set.

Test the command with `typer.testing.CliRunner` and check its output, its `--json` document and its exit codes. A command that needs an API key or token gets it with `horkos.secrets.get_secret` or `require_secret`, and adds its entry to `KNOWN_SECRETS` with the feature that needs it. A secret is a `SecretValue`: call `.reveal()` only at the one place that sends it, and never print, log or put one in `--json`, an error or the ledger. Start every process with `env=child_environment(...)`, passing a session only the one variable it needs through `extra`: `server/tests/secrets/test_conventions.py` fails on any process started without it. See [Secrets](docs/reference/secrets.md) and [ADR-0008](docs/adr/0008-secrets.md).

## Adding a config section

`horkos.yaml` is checked against the models in `server/src/horkos/config/`. `HorkosConfig` in `root.py` holds one field per top-level key, and each section is a model in `config/sections/`. The models only check shape and rules: they never read files, the environment or the clock.

**Add a section with the feature that uses it, never before.** A key that nothing reads yet is a promise the code can't keep.

**Write it** in one file, `config/sections/<key>.py`, as a class that inherits `ConfigModel` from `horkos.config.base`. `ConfigModel` refuses unknown keys, freezes the model, strips text and checks defaults. Give the class a docstring, and every field a docstring under it: the docstring becomes the field's description in the schema and the reference, so write it for the user, in the voice of `design/guidelines/04-voice-and-content.md`. Add `Field(examples=[...])` where an example helps.

```python
class ReviewSection(ConfigModel):
    """How changes are reviewed before the GO."""

    reviewers: StrictInt = Field(default=1, ge=1, examples=[2])
    """How many agents review each change, at least 1."""
```

- Keys are snake_case with no aliases and no double underscores, so each key path maps to one environment variable name. Never add a field for a token, key or password: credentials come from the secrets store.
- Each key path becomes an environment variable as `HORKOS_<SECTION>__<KEY>`: `server.port` is `HORKOS_SERVER__PORT`, and it overrides the file.
- Lists, such as `agents`, can't be overridden from the environment: users edit them in `horkos.yaml`. Neither can a mapping keyed by names the user chooses, such as `models.presets`: type it `dict[Identifier, Model]` with the `json_schema_extra` that `models.presets` has, so the schema checks every name, and the loader reads it as a `MapOf`, with the name as a part of each key path (`models.presets.careful.model`).
- Give every field a default unless the user must choose it. Use strict types for numbers and bools (`StrictInt`, `StrictBool`, or `Strict()` in `Annotated`), so YAML's `yes` or a quoted number is an error, not a silent change.
- Keep a field type in the section's file. Move it to `config/types.py` when a second section needs it.

**Wire it in.** Add a field to `HorkosConfig`, named exactly as the YAML key, with a docstring, and re-export the model in `config/__init__.py` and its `__all__`. Other code imports only from `horkos.config`. A rule that spans sections goes in `root.py`, in `HorkosConfig`'s validator. Raise `PydanticCustomError` with a stable error type and a message that names the values at fault and says what to do, and put the key path at fault in its ctx as `key_path`, such as `agents[2].id`, so the loader can point at its line.

**Test it** in `server/tests/config/test_<key>.py`: valid values, each rule broken once, and the exact text of each message you wrote. Add the section to `full_example()` in `config/schema/example.py`, which the reference page ends with and the tests use as `full()`, and to `minimal()` in `tests/config/examples.py` if it has required fields. `test_conventions.py` then checks the new models for you: the base class, a docstring on every class and field, snake_case keys, strict numbers and bools, and no I/O.

**Give a rule checked in code its schema form.** The JSON Schema in `docs/schema/horkos.schema.json` is written from these models, and editors check `horkos.yaml` against it as people type. Pydantic writes the shapes; a rule you check in code, in a validator, isn't in it unless you add it. Put its schema form beside the rule: `Field(json_schema_extra={...})` on the type or the field, such as a `pattern` with a `patternErrorMessage` in plain words, an `enum` or a `not`. Editors show the `patternErrorMessage`, and the reference prints it as the rule. A rule JSON Schema can't say, such as one that compares two values or reads the disk, goes in `CANT_EXPRESS` in `config/schema/build.py`, with a line that says it.

**Add a conformance case for every new field** in `server/tests/config/schema/cases.py`: at least one valid value and one invalid value of each rule. Each case is loaded by `load_config` and checked against the schema, and the two must agree, except a case tagged with the `CANT_EXPRESS` rule it shows. A test fails for any field with no case.

**Regenerate the schema and the reference** with `just config-docs`, and commit both. `docs/reference/configuration.md` is written from the docstrings, the types and their schema forms: never edit it, or the schema, by hand. Both are listed in `.horkos/generated.txt`, so `horkos check generated` fails in CI when they drift from the models.

## Changing the config format

`version` in `horkos.yaml` is the version of the file's format, and `CURRENT_VERSION` in `config/root.py` is the one this Horkos reads. An older or newer file is refused before anything else is checked, and `horkos config migrate` updates an older one. A new optional key with a default reads every existing file the same way, so it needs no new version: add it as in [Adding a config section](#adding-a-config-section). A rename, a move, a removal, or a change in what a value means needs one:

1. Bump `CURRENT_VERSION`, and add `config/migrations/v<N>_to_v<N+1>.py` with one `Migration`: `from_version` N, a one-line `description` with no full stop, such as `Rename engine.sign_in to engine.auth`, and an `apply(document)` that changes the file only with `set_value`, `rename_key`, `move_key` and `delete_key` from `config/document/edits.py`, which keep the user's comments and layout. Never edit the text. Append it to `MIGRATIONS` in `config/migrations/__init__.py`: `test_registry.py` checks the registry runs from 1 to the version before the current one, with one file per step.
2. Add a fixture of an old-version file, with comments, and its expected result, and test that `migrate` turns one into the other exactly. `horkos config migrate` checks its result before writing it, so a migration that leaves an invalid file is reported as a bug, not written.
3. Change the models, `full_example()`, the guide's examples and the conformance cases to the new format, then regenerate the schema and the reference with `just config-docs`.

The room's ledger has versions of its own: see [Changing the ledger](#changing-the-ledger). This section is only about `horkos.yaml`.

## Changing config from code

Code that changes `horkos.yaml` or a role file, such as a settings page or a command that adds an agent, goes through the config writer in `server/src/horkos/config/writer/`. It keeps the user's comments and layout, checks the whole result before writing, shows what changes, writes every file or none, and never writes over an edit made since the file was read.

1. **Build the edits**, in order: `SetValue`, `DeleteKey`, `RenameKey` and `MoveKey` by `KeyPath`, and `WriteRoleFile` for a role file. Each is frozen, checked when made, and has `to_json()` and `edit_from_json()`. `version` can't be edited: only `horkos config migrate` changes it.
2. **Plan the change** with `plan_change(config_file, edits)`. It makes the edits in memory and checks the result as `load_config` does, without the environment. Nothing is written.
3. **Show the plan**: `plan.diff`, or each file's `diff`, and `plan.problems`, which are the loader's `ConfigProblem`s, unchanged. Stop when `plan.ok` is false.
4. **Apply it** with `apply_plan(plan)`, after the person confirmed. It refuses a file changed since the plan read it, writes role files first, then `horkos.yaml`, and puts every file back if a write fails. It raises `WriteError` with a message and a fix.
5. **Record the `Applied` it returns** where your feature keeps history: its edits, and each file written with its diff. The writer never touches the ledger.

Never write YAML or a role file any other way: no `open(..., "w")`, no `write_text`, no `replace_file`. `tests/config/test_one_way_to_write.py` fails when a module other than the writer and `migrate` calls `replace_file`, or when any other module writes a file. Secrets never go through the writer.

## Changing the ledger

The ledger in `server/src/horkos/ledger/` is the room's audit trail: no code, migration or check ever updates or deletes a stored event. Each change to it has a version:

- **A schema change**, such as a new table, column, index or view, is a migration. Add `ledger/migrations/sql/NNNN_short_name.sql`, where `NNNN` is the version it produces, starting with a one-line comment that describes it; its rules, which the registry enforces, are in `migrations/sql/README.md`. Change `schema.sql` to match and bump `SCHEMA_VERSION` in `layout.py`. `test_schema_equivalence.py` then checks that `schema.sql` equals the frozen version 1 schema plus every migration, and that event rows are byte-identical after migrating.
- **A payload change**, such as a renamed field in `ask.created`, is an upcaster. Record new events at the next version, add an `Upcaster` to `UPCASTERS` in `ledger/upcasters.py` with a pure function from the old payload to the new one, and test it on a fixture of the old payload. Replay then reads every old event at the latest version, so read events through `iter_events` or `fold`, never straight from SQL.

The property tests in `server/tests/ledger/properties/` use [Hypothesis](https://hypothesis.readthedocs.io/). `just check` and CI run its `ci` profile: 40 examples each, derandomized, in a few seconds. Before you change the store, also run the `local` profile, ten times as many, randomized, in about a minute: `uv --directory server run --locked pytest tests/ledger/properties --no-cov --hypothesis-profile local`. A failure prints the example and a `@reproduce_failure` line to replay it.

## Writing a book on the ledger

A book is a kind of thing Horkos keeps on the ledger, such as rooms, and later asks, the queue and units. Each is built the same way, recorded in [ADR-0010](docs/adr/0010-books-on-the-ledger.md); copy `server/src/horkos/rooms/`, the first one. Test it as `server/tests/rooms/` does: a table of every action from every state, one test per pair of problems in the order of checks, and a Hypothesis state machine that checks, after every step, that rebuilding from the ledger gives exactly the service's book.

- **`evolve(book, event)`** is pure, and the only code that turns events into state. Replay runs it at start and the service after every write, so the two can't drift. It refuses an impossible history with a `ReplayError` naming the event's seq, and the server won't start on one.
- **`decide(book, action, settings, now)`** is pure: it reads no clock, file or config of its own. It returns the events to write, "unchanged" with nothing to write, or a refusal with what happened, the fix, a code and an HTTP status. Its order of checks is fixed and written in its docstring and the reference page, so two problems always get the same answer. A retry carries a ledger key, and the book remembers the keys it has seen, so a retry is answered from the book.
- **One service** is the book's only writer. Inside one lock, it decides, writes in one `store.transaction()` (taking numbers there with `next_number`), evolves, swaps the book and tells its listeners. Reads take the immutable book without the lock. Build it in `open_context`, never in `create_app`, and call it from routes through `asyncio.to_thread`. A book that belongs to a room, such as threads, takes the room service's lock, `rooms.serialized()`, instead of one of its own, so the room's status can't change between its decision and its write: see [ADR-0011](docs/adr/0011-one-lock-for-a-rooms-books.md).
- **The CLI reads** by rebuilding the book from the ledger, read-only, with the same loader, and **changes** only through the server's API. Logs keep facts, not words: no title, reason or other text people typed goes in a record.

## Engines

An engine runs an agent's session. `server/src/horkos/engines/` holds the interface every engine implements, standard library only, and `engines/contract/`, the contract suite that tests one; it imports pytest, so only tests may import it. [ADR-0006](docs/adr/0006-engine-interface.md) records the design, and [the engines reference](docs/reference/engines.md) describes each type and rule and how to run the suite against a new engine. A change to the interface or to a rule needs a new ADR, and every existing engine must still pass the whole suite. Each rule is one test whose docstring states it: after changing one, run `uv run --no-project python scripts/engine_rules.py` and commit `docs/reference/engine-rules.md`, which `horkos check generated` checks. A new rule needs a variant in `server/tests/engines/broken_engines.py` that fails it and no other rule.

## The room server

`server/src/horkos/server/` is the HTTP server that `horkos serve` runs. Its package docstring lists the middleware chain in order, and [ADR-0007](docs/adr/0007-room-server-security-model.md) says what each step stops. Register a route in `routes.py`, inside the chain: never add one that skips a step, and never add a setting that turns a check off. A setting may only widen a check to names the operator lists, as `server.allowed_hosts` does. A route that upgrades to a WebSocket adds the socket to the app's `WEBSOCKETS` registry, so the shutdown closes it with 1001. Each security check has a test in `server/tests/server/test_security.py` that is one attack, named in its docstring. A new check needs one too. Routes that exist only for tests, such as a slow request or one that raises, live in `server/tests/server/kit.py` and are never shipped. The tests run the real app on a loopback port with aiohttp's test client, in `pytest-asyncio`'s strict mode.

## Writing logs

Logs are for the person debugging at 2 a.m. with nothing else to go on: each record says what happened, and an error also why, what it touched, what Horkos did and what to do. Log only through `horkos.logs`; `tests/logs/test_events.py` fails on any other use of `logging`. [Logs](docs/guides/logs.md) is the user's side.

- **Pick the level by what it means.** `debug`: internals, off by default. `info`: something worth knowing happened, such as the server started or an agent started. `warning`: degraded but working, and someone may need to act. `error`: an operation failed and the user sees it. `critical`: Horkos can't go on and is stopping.
- **Register the event** in `server/src/horkos/logs/events.py`, with its level, its area and one line on when it's written, then run `uv run --project server --locked python -m horkos.errors.docs` for [Log events](docs/reference/log-events.md). Names are dotted and stable, such as `ledger.migrated`: rename one only as you would a public API. In tests, `HORKOS_LOG_STRICT=1` makes an unregistered event, a bad field or a logging mistake raise.
- **Write the message as one plain sentence with its values in it**, in the voice of `design/guidelines/04-voice-and-content.md`. Pass each value as a field too, `event("ledger.migrated", f"Migrated the ledger from version {old} to {new}.", from_version=old, to_version=new)`, so it can be filtered on: a value only inside the text can't be.
- **Enter `log_context(...)` where the work starts**, with the request, room, thread, agent, unit, turn or session it's about, and every record inside carries it, across `await` and `run_in_thread_with_context`. Never pass those as fields.
- **Log an error once, at the boundary that handles it,** never where it's raised and again on the way up: `error_id = log_error(error, event=..., affected="the request GET /rooms", action="answered 500")`, then show the user `error_id`. The error carries its code from `server/src/horkos/errors/catalogue.py`, with what it means, its causes and its fix; add the code with the error that raises it, then regenerate [Errors](docs/reference/errors.md) with the same command. An error with no code is logged as `internal.unexpected`, a bug.
- **Never log a secret, a request or response body, a header, a query string or a cookie.** The secret filter replaces any value read from the secrets store, and known token formats, with `[secret]`, but it's the last defence, not the first: log the path, not the URL, and a name, not a value.
- **No `info` in a hot loop.** A record per request is the most a busy path writes at `info`; per-item detail is `debug`.
- **Test the key events.** The `logs` fixture in `server/tests/conftest.py` captures every record: assert the event, its fields and, for an error, its code, `affected` and `action`. `tests/errors/test_catalogue.py` fails on a code nothing raises, on a user-facing error with no code, and on a catalogue entry that is vague or isn't a plain sentence.

```python
# Good: logged once where the request is answered, with what, where, why and what next.
except LedgerError as error:
    error_id = log_error(error, event="request.failed",
                         affected=f"the turn {turn} of {agent}",
                         action="answered 503; the turn stays queued")
    return problem(request, 503, error.message, error_id=error_id)

# Bad: logged where it's raised, again by every caller, with no code, no fix, and the cause lost.
except sqlite3.Error as error:
    logger.error(f"db error: {error}")
    raise LedgerError("failed") from None
```

## The sample repo

Review by Hash is tested on real git history, so `server/src/horkos/sample/` builds one: Acme Platform, a made-up project with an API, Terraform, migrations, binary files, an annotated tag, rebased and amended branches and SSH-signed commits. It is the same byte for byte on every build, on Linux, macOS and Windows, so every commit hash is known in advance: `tests/sample/test_reproducible.py` builds it twice and compares both builds with each other and with the golden file, `server/tests/data/sample_repo_manifest.json`, on all three systems in CI. [The sample repo reference](docs/reference/sample-repo.md) lists what it holds, and `horkos sample create <folder>` builds it for a demo.

**In tests**, ask for the `sample_repo` fixture, from `server/tests/sample/fixtures.py`: each test gets its own fresh copy of one build per session, `sample_repo.repo`, a `SampleRepo`, and the build's manifest, `sample_repo.manifest`, which lists every ref, branch tree and situation. Refer to a situation by its name and read its refs from the manifest, such as `sample_repo.manifest.situation("shifted").after`: never hardcode a SHA. Extend your copy through the builder's methods, such as `repo.commit(...)` or `repo.rebase_onto(...)`, never with git directly, and never change the shared `sample_build`.

**To add a situation**, add a step to `tell_story` in `server/src/horkos/sample/history.py`, with a comment that says why the protocol needs it and a `situation(...)` line naming its before and after branches; make a rewrite on a new branch named after the old one, such as `feature/clean-shifted`, so both stay. Take every input from the package, never from the machine. Then run `just sample-manifest`, which rewrites the golden file and `docs/reference/sample-situations.md`, and review every hash that moved in the diff: a new branch only adds lines, so a changed SHA on an existing ref means the story changed under it. When the reproducibility test fails, it names the first ref whose SHA differs and prints both commits.

**The signing key is test-only.** `server/src/horkos/sample/data/test_signing_key` is published on purpose, so that signed commits are reproducible, and it is never to be trusted: only each sample repo's own `.git/allowed_signers` trusts it, and a test fails if its public key is in any other allowed signers file. gitleaks and the `detect-private-key` hook skip that one path, as `.gitleaks.toml` and `.pre-commit-config.yaml` say.

## Writing a role

A role file tells an agent what its job is, so the library in `templates/roles/` is held to one bar: each role reads as a job description a strong lead would hand a capable new teammate. Every line changes what the agent does; a line that would fit any role belongs in the room's rules, not here. Roles say what the job is, in the discipline's current practice, and never how to call a tool. [Role files](docs/reference/role-files.md) describes the format: the front matter, the sections in order, one discipline section for a specialist, and the variables. The role lint in `server/src/horkos/templates/lint.py` checks all of it, and the length (60 to 180 lines), filler such as TODO, unfilled placeholders, tool names, call syntax and em dashes; `horkos roles check` runs it. Cite a standard by name and version, such as WCAG 2.2 AA, only after checking its current source.

Edit `templates/roles/` only, then run `just roles-copy`. `scripts/copy-roles.py` copies every role byte for byte into `server/src/horkos/templates/data/roles/`, which the wheel ships, and into each example that uses it, and writes the [Role library](docs/reference/roles/index.md) pages. Each copy is listed in `.horkos/generated.txt`, so `horkos check generated` fails when one drifts. A new role also goes in `ORDER` in the script. `tests/templates/test_library.py` lints every library role and renders it in every example.

## Adding an example

An example is a folder in `examples/` with a `horkos.yaml` at the current version, a `roles/` folder and a `README.md`, for a team someone would really run, with Acme as the project and Dana as the operator. Its README says who it's for, gives the team as a table of agent, role, preset and why, walks one unit through the agents in five or six steps, and shows how to try it and adapt it. List its library roles under `EXAMPLES` in `scripts/copy-roles.py` and in `.horkos/generated.txt`. A role the example writes itself starts its front matter with a comment saying why it differs from the library's: keep those rare. Publish the README with a page in `docs/get-started/examples/`, add it to the nav and to `pages` in `mkdocs.yml`, and run `just examples-check`, which `just check` and CI run on every example.

## Branches

Name your branch `type/short-description`, where `type` is one of the commit types below. Use lowercase words joined by hyphens. For example:

- `fix/queue-board-sort-order`
- `docs/clarify-dco-steps`

## Commits

Commit messages follow [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/):

```text
<type>[optional scope][!]: <description>

[optional body]

[optional footer(s)]
```

These are the types we use:

| Type | Use it for |
| --- | --- |
| `feat` | A new feature |
| `fix` | A bug fix |
| `docs` | Documentation only |
| `refactor` | A code change that neither fixes a bug nor adds a feature |
| `perf` | A change that improves performance |
| `test` | Adding or fixing tests |
| `build` | The build system or dependencies |
| `ci` | CI configuration and scripts |
| `chore` | Maintenance that fits no other type |
| `revert` | Reverting an earlier commit |

The scope is optional. It names the part of the project the change touches, and must be one of: `server`, `web`, `desktop`, `docs`, `adr`, `design`, `cli`, `ci`, `deps` or `release`.

Mark a breaking change with `!` after the type or scope, or with a `BREAKING CHANGE:` footer that explains what breaks and how to migrate:

```text
feat(server)!: require a token for the local terminal endpoint

BREAKING CHANGE: clients must now send the token in the Authorization header.
```

Write the description in the imperative mood ("add", not "added"). Releases and the changelog are generated from these messages, so write them for someone reading the changelog.

The header, the first line, is at most 72 characters. Start the description with a lowercase letter and don't end it with a full stop.

These rules live in one file, `.horkos/commits.toml`: the types, the scopes, the length limit and the exemptions. The table and the scope list above must match it, and a server test fails if they differ. Two checks read it: the `commit-msg` hook checks every commit you make, and the **PR title** workflow checks every pull request title. The hook exempts the messages git writes itself (`Merge ...` and `Revert "..."`) and `fixup!`, `squash!` and `amend!` commits. A pull request title is never exempt.

To check a title before you use it:

```sh
uv --directory server run --locked horkos check commit-title "feat(web): add the queue board"
```

It prints each problem on its own line, a corrected title where it can build one, and exits with 1 if anything is wrong. `--stdin` reads the title from standard input, and `--message-file <path>` checks the first line of a commit message file, as the hook does.

## Sign your commits (DCO)

Every commit must be signed off under the [Developer Certificate of Origin 1.1](https://developercertificate.org/). By signing off, you certify that you wrote the change or have the right to submit it under the project's licence.

Sign off with `git commit -s`. Git adds a line like this to the message, using your `user.name` and `user.email`:

```text
Signed-off-by: Jane Doe <jane@example.com>
```

The name and email in the sign-off must match the commit author.

If you forgot to sign off:

- For the last commit, run `git commit --amend --no-edit -s`.
- For every commit on your branch, run `git rebase --signoff main`. Use the branch your work started from in place of `main` if it differs.

Then update your pull request with `git push --force-with-lease`.

The DCO check runs on every pull request. It looks at every commit except merge commits and fails if a commit has no `Signed-off-by:` line that matches the commit author's name and email. When it fails, its log lists each failing commit and the command to fix it.

A pull request with any commit that lacks a sign-off cannot be merged.

## Pull requests

- Fill in the [pull request template](.github/pull_request_template.md). Its checklist follows the definition of done below.
- Keep each pull request small and focused on one change. Split unrelated changes into separate pull requests.
- The pull request title becomes the commit message when it is squash merged, so it must follow the [commit rules](#commits) in `.horkos/commits.toml`, for example `fix(web): keep the queue board sorted after a refresh`. The **PR title** workflow checks it when you open the pull request, push to it or edit its title, and shows each problem as an annotation on the run. To fix a title, edit it, and the check runs again:

  ```sh
  gh pr edit <number> --title "fix(web): keep the queue board sorted after a refresh"
  ```
- Link the issue it resolves in the description, for example `Closes #123`.
- Say what changed, why, and how you tested it.
- Open a draft pull request if you want early feedback.

## Definition of done

A pull request is ready for review when:

- New logic has tests.
- Type checks and linters pass with no new warnings.
- Docs affected by the change are updated in the same pull request.
- It contains no secrets: no keys, tokens, passwords or private hostnames.
- It follows the 500-line rule.

**The 500-line rule.** Every hand-written file is at most 500 lines. There are no exceptions. If a file grows past the limit, split it. Generated files are exempt only when they are listed in `.horkos/generated.txt` together with the command that writes them.

`horkos check lines` (or `just check-lines`, which `just check` runs) fails if any file is over the limit. It checks the tracked files and the untracked files that are not ignored, or only the paths you pass it. It skips binary files and symlinks.

Each line of `.horkos/generated.txt` is `<glob> | <command>`: a path relative to the repository root, where `*` and `?` match within one directory and `**` matches any number of directories, then the command that writes the matching files. Blank lines and lines starting with `#` are ignored.

The command is one program and its arguments, run without a shell, so it works the same on Linux, macOS and Windows. It is split into arguments with POSIX shell quoting on every system, so write paths with `/`. It runs from the repository root, or from the directory a leading `in <directory>:` names. Shell operators and expansions (`&`, `|`, `;`, `<`, `>`, `$` and backticks) are refused with exit code 3 and the line number: put anything more in a standard-library Python script in `scripts/`. For example:

```text
server/uv.lock | uv --directory server lock
desktop/src-tauri/Cargo.lock | in desktop: cargo update --workspace --manifest-path src-tauri/Cargo.toml
```

`horkos check generated` (or `just check-generated`) reruns every command and fails if the files differ from what is committed, or if a command runs past its timeout (it then stops the command and everything it started), or if a glob matches no tracked file, so no hand-written file can hide on that list. It may change your working tree and never reverts anything, so `just check` leaves it out. Its output tells you how to restore the files with `git restore`.

Both checks are enforced for you. The `check-lines` pre-commit hook runs `horkos check lines` on the files you stage, and it runs first, so a file over the limit is reported before any other hook changes files, and the commit fails. On every pull request and every push to `main`, the Repository checks workflow checks every file in the repository with `horkos check lines --format github`, and reruns the commands in `.horkos/generated.txt` with `horkos check generated`. With `--format github`, each file over the limit is printed as a GitHub error annotation, so it shows inline on the pull request, next to the file. If the generated-file check fails, the job log shows `git status --porcelain` and `git diff --stat`, so you can see which files the commands changed.

A third layer gives Claude Code feedback before a file is written. The project's `.claude/settings.json` runs `horkos hooks line-cap` as a PreToolUse hook on every `Write` and `Edit` call. It refuses a call that would leave a file over the limit and longer than it was, and tells Claude when a change leaves a file that was already over the limit still over it. It skips files exempt in `.horkos/generated.txt` and files git ignores. It does not see files written through shell commands, such as a heredoc, `sed -i` or a generator, and it lets a call through whenever it cannot judge it, so the pre-commit hook and CI remain the gate.

## AI-assisted contributions

You are welcome to use AI tools to help write your contribution. The same rules apply as for any other change:

- You are the author. You are responsible for every line you submit, and you must understand it well enough to explain and defend it in review.
- Your DCO sign-off applies to the whole change, whatever tools you used.
- Commit messages, pull request titles and pull request descriptions do not name the tools you used. They carry no tool attribution and no co-author trailers for tools.
- The repository's Claude Code settings in `.claude/settings.json` turn off tool attribution, and the `commit-msg` hook rejects attribution trailers.

## Reviews and merging

Reviewers look at whether the change:

- Solves the problem that was agreed in the issue or Discussion.
- Is correct, with tests that would catch a regression.
- Keeps the security boundaries intact, especially the agent command guard and the handling of credentials.
- Is easy to read and fits the existing design.
- Meets the definition of done.

During a review, push new commits rather than rewriting history, so reviewers can see what changed. All commits are squashed when the pull request is merged.

Pull requests are merged with squash merge only. A maintainer may edit the pull request title before merging so that the history stays consistent.

## Repository settings

The ruleset that protects `main`, the checks a pull request needs before it merges, and the repository's other settings live in `.github/repo-settings/`, with `just` recipes that compare them with the live repository and apply a change. [.github/repo-settings/README.md](.github/repo-settings/README.md) explains each file, the required checks, and how a maintainer changes a setting.

## Reporting security issues

Never report a security issue in a public issue, Discussion or pull request. Follow [SECURITY.md](SECURITY.md).

## Code of Conduct

Everyone who takes part in this project agrees to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Licence of contributions

Horkos is licensed under the [Apache License 2.0](LICENSE). Contributions are licensed under the same terms: inbound equals outbound. As section 5 of the licence states, any contribution you intentionally submit for inclusion in Horkos is licensed under the Apache License 2.0, with no additional terms. There is no contributor licence agreement.
