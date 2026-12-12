# Platforms

Horkos treats Linux, macOS and native Windows as equals. Everything a contributor runs locally works the same on all three, with no bash needed on Windows: the `just` recipes, the git hooks, the install script for `just` and the generated-file check. This page lists the supported systems, what to install on each, and the known limits.

## Supported systems

| System | Versions | Architectures | Tested in CI |
| --- | --- | --- | --- |
| Linux | Distributions with glibc and the Tauri 2 packages, such as Ubuntu 22.04 and later and Debian 12 and later | x86_64, aarch64 | Ubuntu (`ubuntu-latest`) |
| macOS | The releases Apple still updates | Apple silicon (arm64), Intel (x86_64) | `macos-latest`, Apple silicon |
| Windows | Windows 10 (22H2) and Windows 11 | x86_64, arm64 | Not yet: P0.5-5 adds it |

Windows means native Windows, not WSL. WSL runs the Linux setup and works as Linux does.

## What to install

Every system needs the same tools. Their versions are pinned in the repository, as [CONTRIBUTING.md](../CONTRIBUTING.md#development-setup) describes, so you install the tool and the repository picks the version.

| Tool | Linux | macOS | Windows |
| --- | --- | --- | --- |
| Git | Your package manager | Xcode Command Line Tools (`xcode-select --install`) or Homebrew | [Git for Windows](https://gitforwindows.org/) |
| uv | [Installer](https://docs.astral.sh/uv/getting-started/installation/) | Installer or Homebrew | Installer (PowerShell) or `winget install --id=astral-sh.uv -e` |
| Node.js | The version in `web/.node-version`, from [nodejs.org](https://nodejs.org/en/download) or a version manager | Same | Same, with the Windows installer |
| pnpm | Corepack, as CONTRIBUTING.md says | Same | Same, from a terminal opened as administrator if Node.js is under `Program Files` |
| Rust | [rustup](https://www.rust-lang.org/tools/install) | rustup | rustup, with the MSVC toolchain (`rustup default stable-msvc`) |
| C/C++ build tools | `build-essential` and the Tauri packages in `desktop/linux-packages.txt` | Xcode Command Line Tools | [Visual Studio Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/) with **Desktop development with C++** |
| Webview | WebKitGTK 4.1, in `desktop/linux-packages.txt` | Built in | Microsoft Edge WebView2, built into Windows 11 and Windows 10 since 1803. If it is missing, install the [Evergreen runtime](https://developer.microsoft.com/en-us/microsoft-edge/webview2/#download-section) |
| just | The install script, or a package manager | Same | Same |

[Tauri's prerequisites](https://v2.tauri.app/start/prerequisites/) give the details for the desktop app on each system.

### just

The install script puts the version in `.just-version` wherever you say, after it checks the download against the SHA-256 pinned in `.just-checksums`. It runs on Linux, macOS and Windows, on x86_64 and aarch64:

```sh
uv run --no-project python scripts/install-just.py ~/.local/bin
```

In PowerShell, name a folder on your `PATH`, for example:

```powershell
uv run --no-project python scripts/install-just.py "$HOME\.local\bin"
```

Package managers work too (`brew install just`, `winget install --id Casey.Just`, `scoop install just`, or your Linux distribution's package), but they may give you another version than the one CI uses.

## How the tooling stays cross-platform

- **Recipes.** The `justfile` runs recipes with bash on Linux and macOS and with Windows PowerShell on Windows. Each recipe line is one command that means the same in both shells. Anything that needs more, such as `deps-audit`, is a standard-library Python script in `scripts/`.
- **Git hooks.** Every local hook in `.pre-commit-config.yaml` names a program, never a shell or a shebang. The scripts in `scripts/hooks/` are standard-library Python, run with `uv run --no-project python`.
- **Generated files.** The commands in `.horkos/generated.txt` run without a shell, with POSIX-style quoting on every system. A leading `in <directory>:` sets the folder a command runs in. When a command takes too long, `horkos check generated` stops it and everything it started: through the process group on Linux and macOS, and with `taskkill /F /T` on Windows.
- **Line endings.** `.gitattributes` stores every text file with LF and checks it out with LF on every system, whatever `core.autocrlf` says. So the design exports and their copies stay byte for byte the same on Windows.
- **No symlinks.** Windows checkouts often turn a symlink into a small text file, so the repository has none, and a test fails if one comes back. Files that must exist in two places are copies, written by a script listed in `.horkos/generated.txt`. `server/LICENSE` and `server/NOTICE` work this way.
- **Paths.** The `horkos` checks print and compare repository paths with `/` on every system, as git does.

Only two scripts stay in bash. `scripts/ci/without-workflow-commands.sh` runs only on GitHub's runners, and every runner has bash, Windows runners included. `.devcontainer/install-tool.sh` runs only inside the Linux dev container.

## Known limits

- **CI does not run on Windows yet.** The Windows code paths are covered by tests that simulate Windows on Linux and macOS: the process group flags, stopping a process tree with `taskkill`, `just.exe` from a zip, and `pnpm.cmd` found through `PATHEXT`. The recipes were also run under PowerShell 7 on Linux. Only real Windows runners can prove the rest (see below).
- **Windows PowerShell 5.1 is not yet tested.** It is the shell `just` uses on Windows. Every recipe line splits into the same arguments in PowerShell 7 as in bash, but 5.1 passes arguments to native programs in its older way.
- **`taskkill /T` reaches only descendants it can trace by parent process id.** A grandchild whose parent has already exited can outlive a timeout on Windows. Linux and macOS stop the whole process group.
- **Symlink tests skip on Windows without Developer Mode.** Creating a symlink there needs Developer Mode or an elevated shell.
- **Long paths.** Deep `node_modules` and Rust `target` folders can pass the old 260-character limit. Turn on long paths in Windows, and run `git config --global core.longpaths true`.
- **The dev container is Linux only.** On Windows it runs through Docker Desktop or WSL, like any Linux container.
- **Claude Code's line-cap hook** in `.claude/settings.json` is a shell command, so on Windows it needs Git Bash. Running Claude Code on native Windows is P1.8-5.
- **Runtime behaviour on Windows** (the server's state paths, file locks and signals) is P1.1-3. **The desktop installer** for Windows is P4.12-4.

## What P0.5-5 adds

P0.5-5 adds Windows runners (x86_64 and arm64) to the CI workflow, so **CI passed** covers Windows too. They will run, on real Windows:

- `just` with Windows PowerShell 5.1: `setup`, `check`, `hooks-run`, `hooks-test`, `check-generated` and `security`;
- the git hooks through pre-commit, including the commit-msg and pre-push hooks on real commits and pushes;
- `scripts/install-just.py` downloading and checking the Windows zip;
- the server tests, including the generated-file timeout stopping a real process tree with `taskkill`, and the Windows console code in `horkos.output.terminal`;
- a checkout that keeps `design/` byte for byte, with `core.autocrlf=true`.
