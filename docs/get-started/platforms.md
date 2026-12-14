# Platforms

Horkos treats Linux, macOS and native Windows as equals. Everything a contributor runs locally works the same on all three, with no bash needed on Windows: the `just` recipes, the git hooks, the install script for `just` and the generated-file check. CI proves it on every pull request. This page lists the supported systems, what to install on each, what CI tests on each, and the known limits.

## Supported systems

| System | Versions | Architectures | Tested in CI |
| --- | --- | --- | --- |
| Linux | Distributions with glibc and the Tauri 2 packages, such as Ubuntu 22.04 and later and Debian 12 and later | x86_64, aarch64 | Ubuntu x86_64 (`ubuntu-latest`) |
| macOS | The releases Apple still updates | Apple silicon (arm64), Intel (x86_64) | Apple silicon: Depot's `depot-macos-latest` for this repository's own branches, GitHub's `macos-latest` for forks |
| Windows | Windows 10 (22H2) and Windows 11 | x86_64, arm64 | Windows Server x86_64 (`windows-latest`), Windows 11 arm64 (`windows-11-arm`) |

Windows means native Windows, not WSL. WSL runs the Linux setup and works as Linux does.

## What to install

Every system needs the same tools. Their versions are pinned in the repository, as [CONTRIBUTING.md](../community/contributing.md#development-setup) describes, so you install the tool and the repository picks the version.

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

## Dev container

For a ready-made setup, the repository has a [dev container](https://containers.dev/) in `.devcontainer/`. It has uv, Node.js with Corepack, Rust through rustup, just, and the system packages Tauri needs, each at the version pinned in the repository: the same files CI reads. uv installs the Python version in `server/.python-version` when `just setup` runs. Open the repository in VS Code and choose **Reopen in Container**, or use any other tool that supports dev containers. The container runs `just setup` when it is created, so `just check` works straight away, and VS Code installs the recommended extensions.

The desktop app builds and its tests run in the container, but the container does not forward a display, so its window cannot open there. Run `just desktop-run` on your own machine.

The container keeps its own `server/.venv`, `web/node_modules` and Rust build output in Docker volumes, so it does not change the ones on your machine. The git hooks are shared, because they live in `.git/hooks/`, and they point at the copy of pre-commit that installed them. If you commit both inside and outside the container, run `just hooks-install` again each time you switch.

## Tested in CI

Every job feeds **CI passed**, the one required check, so a pull request can't merge unless all of this passes on every system. See "Continuous integration" in [CONTRIBUTING.md](../community/contributing.md#continuous-integration).

| Job | Linux | macOS | Windows x86_64 | Windows arm64 |
| --- | --- | --- | --- | --- |
| Server: lint, type-check, the whole test suite, the script tests | Python 3.12 and 3.13 | 3.13 | 3.13 | |
| Web: install, lint, type-check, test, build | Yes | Yes | Yes | |
| Desktop: rustfmt, Clippy, tests | Yes | Yes | Yes, MSVC | |
| Hooks: the hook tests, every pre-commit hook on every file | Yes | | Yes | |
| Tooling: `scripts/ci/prove_tooling.py` | Yes | Yes | Yes | Yes |

What real Windows runners now prove, which the tests used to simulate:

- **Recipes under Windows PowerShell 5.1.** Every Windows leg runs its `just` recipes, so each recipe line runs in `powershell.exe`, the shell the `justfile` names, which passes arguments to programs in its older way.
- **pre-commit on Windows.** The Hooks job runs every hook on every file. The Tooling job installs the hooks with `just hooks-install` in a fresh clone and makes real commits and pushes: the commit-msg hooks reject an unsigned, non-Conventional commit and pass a signed-off one, and the pre-push hook blocks a push holding a term from an invented private term list, then lets it through with no list.
- **Installing `just`.** The Tooling job's setup runs `scripts/install-just.py`, which downloads the release archive, checks it against `.just-checksums` and installs it: the zip on Windows x86_64 and arm64, the tar.gz elsewhere. Then it checks `just --version` against `.just-version`.
- **The generated-file runner.** The Tooling job runs `just check-generated` on a clean checkout and checks that the working tree is unchanged afterwards. That finds `pnpm.cmd` through `PATHEXT` and runs cargo `in desktop:`. Then it runs a real process tree, a command and the child it starts, past a `horkos check generated` timeout and checks that neither survives: `taskkill /F /T` on Windows, the process group elsewhere.
- **Line endings.** The Tooling job clones with `core.autocrlf=true` and runs `just check-hashes`: every file in `design/` matches `design/SHA256SUMS` byte for byte.
- **The Windows console.** `server/tests/output/test_windows_console.py` opens a real console, as a terminal window does, and checks that `horkos.output.terminal` turns on virtual terminal processing there, and that the home screen's banner shows in colour with no escape codes left on screen. On Linux and macOS, the same banner check runs in a pseudo-terminal.
- **Output into a pipe or a file.** On Windows it is encoded with the ANSI code page, such as cp1252. Symbols then fall back to ASCII, and any character the code page can't hold is written as an escape, such as `\u2713`, so a file name stays whole. The tests check a pipe and a file on every system.
- **Paths typed in another case.** macOS and Windows file systems ignore case by default, so there `horkos check hashes --complete Design` finds `design/` and reports it as git spells it. On Linux, `Design` is another folder and matches nothing. The tests check whichever the file system does.
- **The whole server test suite** passes on Windows.
- **Stopping the server.** Separate `horkos serve` processes are stopped for real on every system and checked to close the ledger and free the state folder: by `horkos stop` everywhere, by SIGTERM, SIGINT and SIGHUP on Linux and macOS, and by Ctrl+Break and the named stop event on Windows. The console handler that closing the window calls is checked to close the ledger before Windows' deadline.
- **Long state paths.** On Windows, with long paths on, a state folder deeper than 260 characters holds the lock, `server.json` and a working ledger. With them off, Horkos stops with how to turn them on.
- **State folders.** Each system's standard state root, and a root whose name has spaces and accents, such as `Estado del proyecto ñ`.

## Known limits

- **`taskkill /T` reaches only descendants it can trace by parent process id.** A grandchild whose parent has already exited can outlive a timeout on Windows. Linux and macOS stop the whole process group. The Tooling job's timeout check keeps the parent alive, so it proves the case `taskkill` can reach.
- **Windows arm64 runs only the Tooling job.** The server, web, desktop and hooks jobs run on Windows x86_64.
- **`just setup` and `just security` don't run on Windows in CI.** The jobs run the recipes `setup` is made of, but not `setup` itself, and the security workflow runs on Linux only.
- **Symlink tests skip on Windows without Developer Mode.** Creating a symlink there needs Developer Mode or an elevated shell. CI's Windows runners run elevated, so the tests run there.
- **Tests of what only POSIX has skip on Windows,** each with the reason in its skip message: process groups and `killpg` (the Windows path is the `taskkill` test and the Tooling job's timeout check), pseudo-terminals (the console test covers Windows), file names with control characters, which Windows refuses, running a file with no extension as a program, which Windows does by extension only, and the `gh pr edit` quoting through bash and sh (on Windows it is quoted for PowerShell, and tested through Windows PowerShell 5.1 and PowerShell 7).
- **The `gh pr edit` fix for a PR title with a `"`, or ending in `\`.** On Windows, the fix line then asks you to rename the pull request to the title above instead of printing a command, because Windows PowerShell 5.1 and PowerShell 7 read those quotes differently. Other titles get single quotes, which bash, zsh and both PowerShells read the same.
- **Long paths.** Deep `node_modules` and Rust `target` folders can pass the old 260-character limit. Turn on long paths in Windows, and run `git config --global core.longpaths true`.
- **The dev container is Linux only.** On Windows it runs through Docker Desktop or WSL, like any Linux container.
- **Claude Code's line-cap hook** in `.claude/settings.json` is a shell command, so on Windows it needs Git Bash. Running Claude Code on native Windows is P1.8-5.
- **The desktop installer** for Windows, and setting up the console for an installed `horkos.exe`, are P4.12-4. Playwright on Windows is P4.11-3.
