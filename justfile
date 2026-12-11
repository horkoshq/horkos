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

# uvx runs pre-commit at this version without a global install. The hooks are pinned in
# .pre-commit-config.yaml.
pre_commit := "uvx pre-commit@4.7.0"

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

# Run the server and web tests with coverage, and the desktop tests
[parallel]
test: server-test web-test desktop-test

# Check the 500-line rule, then run lint, typecheck and test for the server, web and desktop, then the hook tests
check: check-lines lint typecheck test hooks-test

# Build the server packages, the web bundle and the desktop app
[parallel]
build: server-build web-build desktop-build

# Start the web dev server
dev: web-dev

# Fail if any hand-written file is over 500 lines
check-lines:
    {{ uv_run }} gatehouse check lines

# `check-generated` reruns the lockfile commands listed in .gatehouse/generated.txt and may change
# the working tree, so `check` leaves it out. It never reverts anything: see its output to restore.

# Rerun each command in .gatehouse/generated.txt and fail if its files differ from what is committed
check-generated:
    {{ uv_run }} gatehouse check generated

# Install the pre-commit and commit-msg git hooks
hooks-install:
    {{ pre_commit }} install

# Run every pre-commit hook on every file
hooks-run:
    {{ pre_commit }} run --all-files --show-diff-on-failure

# Run the tests for the commit-msg checker
hooks-test:
    scripts/hooks/test-check-commit-msg.sh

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
