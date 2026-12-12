"""Checks the desktop app's Rust formatting with `cargo fmt --check`.

It runs cargo in desktop/, so that rustup uses the toolchain pinned in
desktop/rust-toolchain.toml, and points it at the crate's manifest, as the `desktop-*` recipes
in the justfile do. pre-commit runs hooks from the repository root, and with no shell there is
no `cd`, so this script sets the directory instead.

    uv run --no-project python scripts/hooks/cargo_fmt.py
"""

from __future__ import annotations

import sys

from run_tool import ROOT, run


def main() -> int:
    manifest = ["--manifest-path", "src-tauri/Cargo.toml"]
    return run("cargo", ["fmt", *manifest, "--check"], cwd=ROOT / "desktop")


if __name__ == "__main__":
    sys.exit(main())
