# Gatehouse desktop app

This folder holds the Gatehouse desktop app, built with [Tauri 2](https://v2.tauri.app/). It will be a native window onto the room's web UI, with a tray icon, notifications and a count of what needs you.

For now it is a placeholder. It opens one window on the bundled page in `ui/index.html` and connects to nothing. The icons in `src-tauri/icons/` are placeholders too.

Run it from the repository root with:

```sh
just desktop-run
```

You need Rust and Tauri's system prerequisites first. [CONTRIBUTING.md](../CONTRIBUTING.md#development-setup) lists them. For an overview of the project, see the [root README](../README.md).
