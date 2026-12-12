---
title: Install the CLI
description: "Install the horkos command from the repository with uv, then upgrade or remove it."
---

<!-- P1.17-1 switches this page to `uv tool install horkos-cli`, with the first versioned
     release on PyPI. -->

# Install the CLI

The `horkos` command is the part of Horkos you can run today. It opens with a home screen and holds the checks this repository runs on itself. The room, the agents and GO come in later phases: see the [roadmap](../community/roadmap.md).

## Install from the repository

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). uv installs Python 3.12 or later for the tool if your system has none. Then run:

```sh
uv tool install "git+https://github.com/horkoshq/horkos#subdirectory=server"
```

uv builds the command from the `main` branch and installs it as the tool `horkos-cli`, with one executable, `horkos`. If your shell can't find `horkos` afterwards, run `uv tool update-shell` and open a new terminal.

Releases on PyPI start with the first versioned release.

## Open the home screen

Run `horkos` with no arguments:

```text
$ horkos
   .-----------.
   |  .-----.  |   |                 |
   '-( @@@@@ )-'   |.-.  .--.  .--   | .'  .--.  .---
   .-( @@@@@ )-.   |  |  |  |  |     |<    |  |  '--.
   |  '-----'  |   '  '  '--'  '     ' '.  '--'  ---'
   '-----------'

   horkos <version>
   Every verdict is bound to the commit it was sworn on.

   Get started
     horkos config validate        Check horkos.yaml and list every problem
     horkos config explain [key]   Explain a key and where its value was set
     horkos config schema          Print the JSON Schema for editors
   Checks
     horkos check lines            Find hand-written files over the line limit
     horkos check generated        Rerun the commands that write generated files
     horkos check licenses         Check dependency licences against the policy
     horkos check audit            Find dependencies with a fixable
                                   vulnerability
     horkos check hashes           Prove exported files match their SHA-256
                                   manifest
     horkos check terms            Find private terms before they leave this
                                   machine
     horkos check commit-title     Check a commit or PR title against the commit
                                   rules

   Run horkos <command> --help for details.
```

This is the screen in an 80-column terminal, with the installed version in place of `<version>`. The seal in the banner is cyan, and narrower terminals get a smaller banner. `horkos --help` lists every option, and `horkos <command> --help` explains one command.

| Option | What it does |
| --- | --- |
| `--version` | Print the version and exit. |
| `--color auto`, `always` or `never` | When to use colour. `auto` uses it only in a terminal, and not with `NO_COLOR` or `TERM=dumb`. |
| `--ascii` | Print ASCII symbols instead of Unicode ones. |
| `--json` | Print machine-readable JSON, with no symbols or colour. |
| `--quiet` | Print only what needs attention, and no banner. |

## Upgrade

To move to the latest commit on `main`:

```sh
uv tool upgrade horkos-cli
```

Running the install command again with `--reinstall` does the same:

```sh
uv tool install --reinstall "git+https://github.com/horkoshq/horkos#subdirectory=server"
```

## Uninstall

```sh
uv tool uninstall horkos-cli
```

This removes the `horkos` executable and the tool's environment.

## Next

- [Configuration](configuration.md): set up `horkos.yaml` and check it.
- [Platforms](platforms.md): the systems Horkos supports, and what each one needs for development.
- [How Horkos works](../concepts/how-horkos-works.md): the operator, agents, rooms and review by hash.
