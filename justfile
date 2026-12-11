# Every project task starts here. Run `just` to list the recipes.
# Recipes run from the repository root and target the Python project in server/.

set shell := ["bash", "-euo", "pipefail", "-c"]

# `--locked` fails if uv.lock is out of date instead of silently rewriting it.
uv_run := "uv --directory server run --locked"

# List the recipes
default:
    @just --list --unsorted

# Install the server and its dev tools from uv.lock
setup:
    uv --directory server sync --locked --group dev

# Lint and check formatting without changing files
lint:
    {{ uv_run }} ruff check
    {{ uv_run }} ruff format --check

# Apply lint fixes, then format the code
fmt:
    {{ uv_run }} ruff check --fix
    {{ uv_run }} ruff format

# Type-check the server in strict mode
typecheck:
    {{ uv_run }} pyright

# Run the tests with branch coverage, failing under 90%
test:
    {{ uv_run }} pytest

# Run lint, then typecheck, then test
check: lint typecheck test

# Build the wheel and sdist into server/dist/
build:
    uv --directory server build --clear
