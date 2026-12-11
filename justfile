# Every project task starts here. Run `just` to list the recipes.
# Recipes run from the repository root. `server-*` recipes target the Python project in server/,
# `web-*` recipes target the web UI in web/, and the aggregate recipes run both.

set shell := ["bash", "-euo", "pipefail", "-c"]

# `--locked` fails if uv.lock is out of date instead of silently rewriting it.
uv_run := "uv --directory server run --locked"

# List the recipes
default:
    @just --list --unsorted

# Install the server and web dependencies from their lockfiles
[parallel]
setup: server-setup web-setup

# Lint and check formatting of the server and web without changing files
[parallel]
lint: server-lint web-lint

# Apply lint fixes and format the server and web code
[parallel]
fmt: server-fmt web-fmt

# Type-check the server and web in strict mode
[parallel]
typecheck: server-typecheck web-typecheck

# Run the server and web tests with coverage
[parallel]
test: server-test web-test

# Run lint, then typecheck, then test, for the server and web
check: lint typecheck test

# Build the server packages and the web bundle
[parallel]
build: server-build web-build

# Start the web dev server
dev: web-dev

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
