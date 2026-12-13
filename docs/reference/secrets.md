---
title: Secrets
description: "Where Horkos keeps API keys and tokens: your OS keychain, or HORKOS_SECRET_ variables and owner-only files on servers and in containers. Never horkos.yaml, never a plaintext file."
---

# Secrets

Horkos keeps API keys and tokens in your operating system's keychain, or reads them from your environment on a server or in a container. Never in `horkos.yaml`, never in a file Horkos writes, never in the state folder. No Horkos command prints a value. [ADR-0008](../adr/0008-secrets.md) records the design.

When Horkos needs a secret, it takes the first of these that has it:

| Order | Source | For |
| --- | --- | --- |
| 1 | `HORKOS_SECRET_<NAME>`, such as `HORKOS_SECRET_GITHUB_TOKEN` | CI, containers, servers |
| 2 | `HORKOS_SECRET_<NAME>_FILE`, a path to an owner-only file | Docker, Compose, Kubernetes |
| 3 | Your keychain, for this project | A key one project uses |
| 4 | Your keychain, for all your projects | A key you use everywhere |

A secret's name is lowercase words joined by hyphens: `github-token` is `HORKOS_SECRET_GITHUB_TOKEN`. Each feature that needs one lists it in `horkos secret list`. A plugin's secret has a name of its own: pass `--custom` to set it.

## Set a secret

```console
$ horkos secret set github-token
Value for github-token (hidden):
Again, to confirm github-token (hidden):
✓ Saved github-token to the macOS Keychain, for this project.
```

You type or paste the value at a hidden prompt, twice. Horkos never takes a value as an argument: arguments stay in your shell history, and other users can see them in the process list. To pipe a value in from a password manager or a script, use `--stdin`, which reads one line:

```console
$ op read op://acme/github/token | horkos secret set github-token --stdin
```

Horkos refuses an empty value, one with spaces at either end, a line break or a NUL, and one too large for the keychain. It reads the value back once to check it was stored, and says nothing about it: no length, no first or last characters.

- **macOS:** the login Keychain. The first time, macOS may ask whether Python can use it.
- **Windows:** Credential Manager, under Windows Credentials. A value can be at most 1280 characters (2560 bytes, as Windows stores it).
- **Linux:** the Secret Service: GNOME Keyring, KWallet or KeePassXC, unlocked when you log in to your desktop.

## This project or all of yours

A secret is stored for this project or for all your projects. `--project` and `--user` choose; without either, Horkos uses the scope the feature asks for, or all your projects for a custom name. A project's entry wins over yours, so one project can use its own key. The project is the one whose `horkos.yaml` is in this folder or above; its id is its state folder's name, such as `acme-4efcd6`, so the entry follows the project when `paths.state` moves its ledger.

## See what's set

```console
$ horkos secret list
✓ set       github-token     keychain for this project   GitHub integration
  keychain for this project wins over the keychain for you.
✓ set       tracker-token    environment                 Tracker integration
· missing   anthropic-key    -                           Anthropic API engine

2 of 3 secrets set, for project acme-4efcd6. Run horkos secret set <name> to set one.
```

Each secret is set, missing or refused, with the source that wins and what needs it. A source another one wins over is noted under it, so an old exported variable can't win unnoticed. `--json` gives the same, with every source. Nothing in either shows a value.

`horkos secret check` says which keychain Horkos uses, and proves it works by saving, reading back and removing a throwaway entry. If none works, it says why, and what to do.

## Remove a secret

```console
$ horkos secret unset github-token --project
Remove github-token from the macOS Keychain, for this project? [y/N] y
✓ Removed github-token in the macOS Keychain, for this project.
```

`--yes` skips the question, for scripts. If a variable or file also sets the secret, Horkos says so: it can't remove those, and they still win.

## On a server or in a container

Set `HORKOS_SECRET_<NAME>` in the service's environment, or point `HORKOS_SECRET_<NAME>_FILE` at a file that holds the value. Horkos strips one trailing newline and reads the rest; a file over 8 KiB is refused. On Linux and macOS, the file must be readable by its owner alone, `0600` or `0400`, or Horkos refuses it with the `chmod` to run. Docker, Compose and Kubernetes mount secrets readable by everyone unless you ask otherwise, so set the mode:

```yaml
# compose.yaml
services:
  horkos:
    image: acme/horkos
    user: "1000"
    environment:
      HORKOS_SECRET_GITHUB_TOKEN_FILE: /run/secrets/github_token
    secrets:
      - source: github_token
        uid: "1000"
        mode: 0400
secrets:
  github_token:
    environment: GITHUB_TOKEN
```

Compose applies `uid` and `mode` only to a secret made from an environment variable. A secret from a `file:` is mounted with the host file's own mode: run `chmod 600` on it there. In Kubernetes, set `defaultMode: 0400` on the secret volume; Horkos follows the symlinks Kubernetes mounts and checks the file itself.

On Windows, Horkos can't check who may read the file: keep it in a folder only you can open, such as one under your user profile.

## Headless Linux

A server, an SSH session or WSL often has no unlocked Secret Service. Horkos then says no secure keychain is available. It never falls back to a file. Either:

- set `HORKOS_SECRET_<NAME>` or `HORKOS_SECRET_<NAME>_FILE`, as above; or
- install and unlock a Secret Service: [GNOME Keyring](https://wiki.gnome.org/Projects/GnomeKeyring), or [KeePassXC](https://keepassxc.org/docs/KeePassXC_UserGuide#_secret_service_integration) with its Secret Service integration on.

Horkos uses only the OS keychain: the macOS Keychain, Windows Credential Manager, the Secret Service or KWallet. If `PYTHON_KEYRING_BACKEND` or keyring's own `keyringrc.cfg` names another backend, such as one of keyrings.alt's files, Horkos refuses it by name, says why, and uses the OS keychain anyway.

## macOS Keychain prompts after an upgrade

The Keychain trusts the program that saved an entry. Horkos runs on Python, so after Python is upgraded or reinstalled, macOS may ask again whether it can use the entry. Choose **Always Allow** to stop the questions for that Python, or **Deny** if you didn't expect it. To make every program ask, remove Python from the entry's Access Control list in Keychain Access.

## Rotate a secret

1. Make a new key at the service it belongs to.
2. `horkos secret set <name>` with the new value, in the same scope. It replaces the old one.
3. `horkos secret check`, then run what uses it.
4. Revoke the old key at the service.

## If you committed a secret

Rotate it first, then remove it. Once a key has been pushed anywhere, treat it as public: forks, clones and caches keep it after you rewrite history.

1. Revoke the key at the service, and make a new one.
2. Store the new one with `horkos secret set`.
3. Remove the old one from `horkos.yaml` or wherever it was, and commit.
4. Rewriting history is optional, and only after the key is revoked.

`horkos config validate` refuses a `horkos.yaml` that holds a token in a format its vendor documents, such as Anthropic, GitHub and Slack keys, or a key named like a secret, such as `api_key`, at its line, without printing the value.

## Why there's no get or show

Secrets go into Horkos and stay there. A command that printed one would put it in your scrollback, terminal logs and screen shares, and, run by an agent, in a transcript. If you truly need a value, read it with your system's own tool: `security find-generic-password -s horkos -a user/<name> -w` on macOS, or `secret-tool lookup service horkos username user/<name>` on Linux (`<project id>/<name>` for a project's entry).

## What is and isn't protected

Protected:

- secrets committed to git or written in `horkos.yaml`;
- other users on the machine: the keychain is yours alone, and secret files must be owner-only;
- secrets printed in logs, errors, `--json` output or tracebacks;
- agents and tools reading your keys from their environment: every program Horkos starts gets an environment with no `HORKOS_SECRET_` variable in it;
- shell history and the process list: no value is ever an argument;
- backups: secrets are never in the state folder.

Not protected:

- malware, or anyone, running as you: they can ask the keychain as Horkos does;
- administrators and root;
- a memory dump of a running Horkos;
- a secret you export in your own shell profile: every program you start can read it;
- an agent given a secret on purpose. Engines pass a session only the key it needs, and the threat model covers what an agent can do with it.
