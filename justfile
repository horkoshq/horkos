# Every project task starts here. Run `just` to list the recipes.
# Recipes run from the repository root. `server-*` recipes target the Python project in server/,
# `web-*` recipes target the web UI in web/, `desktop-*` recipes target the Tauri app in desktop/,
# and the aggregate recipes run them together.

set shell := ["bash", "-euo", "pipefail", "-c"]

# `--locked` fails if uv.lock is out of date instead of silently rewriting it.
uv_run := "uv --directory server run --locked"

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

# Check the 500-line rule and the design file hashes, then run lint, typecheck and test for the server, web and desktop, then the hook tests
check: check-lines check-hashes lint typecheck test hooks-test

# Build the server packages, the web bundle and the desktop app
[parallel]
build: server-build web-build desktop-build

# Start the web dev server
dev: web-dev

# Fail if any hand-written file is over 500 lines
check-lines:
    {{ uv_run }} horkos check lines

# Fail if any file in design/ differs from design/SHA256SUMS, is missing, or is not listed
check-hashes:
    {{ uv_run }} horkos check hashes design/SHA256SUMS --complete design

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
    {{ uv_run }} horkos check licenses

# Audit the server and web dependencies for known vulnerabilities, failing on any with a fix
deps-audit:
    #!/usr/bin/env bash
    set -euo pipefail
    work="$(mktemp -d)"
    trap 'rm -rf "$work"' EXIT
    # Every package in server/uv.lock, every dependency group included, pinned and hashed.
    uv --directory server export --locked --all-groups --no-emit-project --quiet \
        --format requirements-txt --output-file "$work/requirements.txt"
    # Both tools exit with 1 when they find an advisory. `horkos check audit` decides what fails,
    # and fails with 1 if a tool stopped without writing its report.
    {{ uv_run }} pip-audit --disable-pip --requirement "$work/requirements.txt" \
        --progress-spinner off --format json --output "$work/pip-audit.json" || true
    pnpm --dir web audit --json --audit-level {{ web_audit_level }} >"$work/pnpm-audit.json" || true
    {{ uv_run }} horkos check audit \
        --pip-audit "$work/pip-audit.json" --pnpm-audit "$work/pnpm-audit.json"

# Install the pre-commit, commit-msg and pre-push git hooks
hooks-install:
    {{ pre_commit }} install

# Run every pre-commit hook on every file
hooks-run:
    {{ pre_commit }} run --all-files --show-diff-on-failure

# Run the tests for the commit-msg checker
hooks-test:
    scripts/hooks/test-check-commit-msg.sh

# Run the tests for the Python scripts in scripts/, with the standard library's unittest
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

# Run the server tests with branch coverage, failing under 90%
server-test:
    {{ uv_run }} pytest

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
    cargo clippy {{ desktop_manifest }} --all-targets --locked -- -D warnings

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
