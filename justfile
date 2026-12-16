# Every project task starts here. Run `just` to list the recipes.
# Recipes run from the repository root. `server-*` recipes target the Python project in server/,
# `web-*` recipes target the web UI in web/, `desktop-*` recipes target the Tauri app in desktop/,
# and the aggregate recipes run them together.

# Linux and macOS run each line with bash, Windows with Windows PowerShell, which every Windows 10
# and 11 has. So every line is one command, written to mean the same in both shells: a program and
# its arguments, with no `&&`, `|`, `;`, redirection, `$(...)`, `$VAR`, glob or backslash, and
# single quotes where a word needs quoting. `--` is written '--', so no PowerShell version can
# take it as its own end-of-parameters token. Anything more goes in a standard-library Python
# script in scripts/. A failed command stops the recipe in both shells.
[unix]
set shell := ["bash", "-euo", "pipefail", "-c"]

[windows]
set shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command"]

# `--locked` fails if uv.lock is out of date instead of silently rewriting it.
uv_run := "uv --directory server run --locked"

# Runs scripts/docs_site.py with Zensical. uv's --directory makes the path relative to server/.
docs_run := "uv --directory server run --locked --group docs python ../scripts/docs_site.py"

# rustup picks the toolchain from the current directory, so the `desktop-*` recipes run in desktop/
# to use the version pinned in desktop/rust-toolchain.toml. They point cargo at the crate's manifest.
desktop_manifest := "--manifest-path src-tauri/Cargo.toml"

# The lowest severity of web advisory that `deps-audit` shows: info, low, moderate, high or
# critical. pnpm leaves out the advisories below it, so they never fail the audit.
web_audit_level := "low"

# uvx runs pre-commit at this version without a global install. The hooks are pinned in
# .pre-commit-config.yaml.
pre_commit := "uvx pre-commit@4.7.0"

# The repository that the settings in .github/repo-settings/ describe.
settings_repo := "horkoshq/horkos"

# List the recipes
default:
    @just --list --unsorted

# Install the server, web and desktop dependencies from their lockfiles, then the git hooks
[parallel]
setup: server-setup web-setup desktop-setup && hooks-install

# Lint and check formatting of the server, web and desktop without changing files
[parallel]
lint: server-lint web-lint desktop-lint

# Apply lint fixes and format the server and web code, and format the desktop code
[parallel]
fmt: server-fmt web-fmt desktop-fmt

# Type-check the server and web in strict mode
[parallel]
typecheck: server-typecheck web-typecheck

# Run the server and web tests with coverage, and the desktop and script tests
[parallel]
test: server-test web-test desktop-test scripts-test

# Check the 500-line rule, the design file hashes, the ADRs and the agent skills, build the docs site, check the examples, and run lint, typecheck and test for the server, web, desktop and scripts, all at once: none reads what another writes
[parallel]
check: check-lines check-hashes check-adrs check-skills docs-build examples-check lint typecheck test

# Build the server packages, the web bundle and the desktop app
[parallel]
build: server-build web-build desktop-build

# Start the web dev server
dev: web-dev

# The docs site is built with Zensical, from the `docs` dependency group in server/pyproject.toml.
# scripts/docs_site.py runs it from the repository root. The build is offline and takes about a
# second, so `check` runs it. See "Documentation" in CONTRIBUTING.md.

# Both copy Mermaid from web/node_modules into docs/assets/vendor/ first, so they need
# `just web-setup`. The privacy check opens every page in Chromium, which Playwright installs
# once: `uv --directory server run --locked --group docs playwright install --only-shell chromium`.

# Serve the docs site on http://localhost:8000, rebuilding on every change
docs:
    uv run --no-project python scripts/copy-docs-vendor.py
    {{ docs_run }} serve

# Build the docs site into site/ in strict mode, then check its links, diagram labels and outside loads
docs-build:
    uv run --no-project python scripts/copy-docs-vendor.py
    {{ docs_run }} build

# Open every page built in site/ in headless Chromium, failing on any request to another host
docs-privacy-check:
    {{ docs_run }} privacy

# The schema and the reference are listed in .horkos/generated.txt with these same commands, so
# `check-generated` fails when they drift from the models. See "Adding a config section".

# Write the JSON Schema of horkos.yaml and the configuration reference page from the config models
config-docs:
    uv run --project server --locked horkos config schema --output docs/schema/horkos.schema.json
    uv run --project server --locked horkos config schema --reference docs/reference/configuration.md

# The golden manifest and the situations table are listed in .horkos/generated.txt with this same
# command, so `check-generated` fails when they drift from the story. See "The sample repo" in
# CONTRIBUTING.md.

# Write the sample repo's golden manifest and the docs site's situations table from its story
sample-manifest:
    uv run --project server --locked horkos sample manifest --output server/tests/data/sample_repo_manifest.json --situations docs/reference/sample-situations.md

# The role library in templates/roles/ is copied into the package, into the examples and into the
# docs site's Role library pages by this command, listed in .horkos/generated.txt, so
# `check-generated` fails when a copy drifts. See "Writing a role" in CONTRIBUTING.md.

# Copy the role library into the package and the examples, and write its docs pages
roles-copy:
    uv run --project server --locked python scripts/copy-roles.py

# The code map in docs/contributing/code-map/ is listed in .horkos/generated.txt with this same
# command, so `check-generated` fails when the code's shape changes without it. It reads the code
# without running it, and refuses, naming each, a source file that doesn't say what it is.

# Write the code map: every package and module, what each is for, offers and uses, in reading order
code-map:
    uv run --no-project python scripts/code_map.py

# Validate every example in examples/, show its models, check its roles and render every agent
examples-check:
    uv run --project server --locked python scripts/examples_check.py

# Fail if any hand-written file is over 500 lines
check-lines:
    {{ uv_run }} horkos check lines

# Fail if any file in design/ differs from design/SHA256SUMS, is missing, or is not listed
check-hashes:
    {{ uv_run }} horkos check hashes design/SHA256SUMS --complete design

# Fail if an ADR in docs/adr/ is misnamed, misnumbered or malformed, or missing from the index or nav
check-adrs:
    uv run --no-project python scripts/adr_check.py

# Fail if an agent skill in .claude/skills/ is malformed, names a path, link or recipe that isn't
# there, or is missing from AGENTS.md
check-skills:
    uv run --no-project python scripts/skills_check.py

# The private term scan reads a list kept outside the repository, so `check` and CI leave it out.
# With no list set, both recipes skip and pass. See "Private term scan" in CONTRIBUTING.md.

# Fail if a private term is in any file that isn't ignored, any file name or the branch name
check-terms:
    {{ uv_run }} horkos check terms

# Fail if a private term is anywhere in the history any ref reaches, before a release
check-terms-history:
    {{ uv_run }} horkos check terms --all-history

# `check-generated` reruns the lockfile commands listed in .horkos/generated.txt and may change
# the working tree, so `check` leaves it out. It never reverts anything: see its output to restore.

# Rerun each command in .horkos/generated.txt and fail if its files differ from what is committed
check-generated:
    {{ uv_run }} horkos check generated

# The security recipes read package registries and advisory databases over the network, so `check`
# leaves them out. CI runs them in .github/workflows/security.yml.

# Check every dependency's licence, then audit the dependencies for known vulnerabilities
security: licenses-check deps-audit

# Fail if any server, web or desktop dependency's licence breaks .horkos/licenses.toml
licenses-check: web-setup
    {{ uv_run }} --all-groups horkos check licenses

# Audit the server and web dependencies for known vulnerabilities, failing on any with a fix
deps-audit:
    uv run --no-project python scripts/deps_audit.py --web-audit-level {{ web_audit_level }}

# Install the pre-commit, commit-msg and pre-push git hooks
hooks-install:
    {{ pre_commit }} install

# Run every pre-commit hook on every file
hooks-run:
    {{ pre_commit }} run --all-files --show-diff-on-failure

# Run the tests for the git hooks in scripts/hooks/
hooks-test:
    uv run --no-project python -m unittest discover --start-directory scripts/tests --pattern 'test_hook_*.py'

# Run the tests for the Python scripts in scripts/, the hooks' included, with unittest
scripts-test:
    uv run --no-project python -m unittest discover --start-directory scripts/tests --verbose

# The repo-settings recipes call the GitHub API as an admin of the repository, so `check` leaves
# them out. See "Repository settings" in CONTRIBUTING.md.

# Write the live repository settings and rulesets into .github/repo-settings/
repo-settings-export:
    uv run --no-project python scripts/repo_settings.py export --repo {{ settings_repo }}

# Show each difference between the live repository and .github/repo-settings/, failing on drift
repo-settings-check:
    uv run --no-project python scripts/repo_settings.py check --repo {{ settings_repo }}

# Check that every required status check ran on the last merged pull request
repo-settings-guard:
    uv run --no-project python scripts/repo_settings.py guard --repo {{ settings_repo }}

# Make the live repository match .github/repo-settings/, after the guard and a confirmation
repo-settings-apply:
    uv run --no-project python scripts/repo_settings.py apply --repo {{ settings_repo }}

# Install the server and its dev tools from uv.lock
server-setup:
    uv --directory server sync --locked --group dev

# Lint the server and check its formatting without changing files
server-lint:
    {{ uv_run }} ruff check
    {{ uv_run }} ruff format --check

# Apply lint fixes to the server, then format its code
server-fmt:
    {{ uv_run }} ruff check --fix
    {{ uv_run }} ruff format

# Type-check the server in strict mode
server-typecheck:
    {{ uv_run }} pyright

# Run the server tests with branch coverage, failing under 90%. Extra arguments go to pytest, as
# CI's Windows legs pass `--no-cov --shard 1/3` (see server/tests/shard_kit.py).
server-test *args:
    {{ uv_run }} pytest {{ args }}

# Build the server wheel and sdist into server/dist/
server-build:
    uv --directory server build --clear

# Install the web dependencies from pnpm-lock.yaml
web-setup:
    pnpm --dir web install --frozen-lockfile

# Lint the web code with Biome and check its formatting without changing files
web-lint:
    pnpm --dir web lint

# Apply Biome's lint fixes and format the web code
web-fmt:
    pnpm --dir web fix

# Type-check the web code in strict mode with tsc
web-typecheck:
    pnpm --dir web typecheck

# Run the web tests with coverage, failing under 90%
web-test:
    pnpm --dir web test:coverage

# Type-check and build the web bundle into web/dist/
web-build:
    pnpm --dir web build

# Start the Vite dev server for the web UI
web-dev:
    pnpm --dir web dev

# Download the desktop app's crates from Cargo.lock
[working-directory: 'desktop']
desktop-setup:
    cargo fetch --locked {{ desktop_manifest }}

# Check the desktop code's formatting and lint it with Clippy, failing on any warning
[working-directory: 'desktop']
desktop-lint:
    cargo fmt {{ desktop_manifest }} --check
    cargo clippy {{ desktop_manifest }} --all-targets --locked '--' -D warnings

# Format the desktop code with rustfmt
[working-directory: 'desktop']
desktop-fmt:
    cargo fmt {{ desktop_manifest }}

# Run the desktop tests
[working-directory: 'desktop']
desktop-test:
    cargo test {{ desktop_manifest }} --locked

# Build the desktop app in release and production mode into desktop/src-tauri/target/release/
[working-directory: 'desktop']
desktop-build:
    cargo build {{ desktop_manifest }} --locked --release --features custom-protocol

# Build and open the desktop app in a debug build
[working-directory: 'desktop']
desktop-run:
    cargo run {{ desktop_manifest }} --locked
