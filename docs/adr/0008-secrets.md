---
title: "ADR-0008: Secrets"
description: "Horkos reads API keys and tokens from HORKOS_SECRET_ variables, owner-only files and the OS keychain, through an allowlist of secure backends, never a plaintext file or horkos.yaml, and never prints or passes one on."
status: Accepted
date: 2026-12-13
---

# ADR-0008: Secrets

**Status:** Accepted. **Date:** 13 Dec 2026.

## Context and problem

Horkos will soon hold credentials that matter: an Anthropic API key (P1.9-1), tracker and GitHub tokens (P5), webhook signing keys (P5.13-1) and runbook credentials (P3.7). It starts agents that have a shell, and it writes a ledger, logs, transcripts and backups. Any of these could carry a key somewhere it doesn't belong.

The question is where a secret lives, how Horkos reads it, and what keeps it from leaking, in a way users can trust without reading the code. `horkos.secrets` is the answer: one small interface every later feature uses.

## Decision drivers

- A secret never lands in `horkos.yaml`, git, the ledger, a log or a backup.
- Other users on the machine can't read it.
- No Horkos command can copy it out, and no agent Horkos starts sees it unless given it on purpose.
- It works on a laptop, a headless server, CI and a container, on Linux, macOS and Windows.
- No plaintext fallback, ever, even when it would be convenient.
- Honest limits: say what isn't protected, so users can judge.

## Options considered

### Secrets in horkos.yaml, or a file beside it

- Good: one place for everything; easy to script.
- Bad: horkos.yaml is committed, reviewed, pasted into issues and backed up. A file beside it gets committed by mistake and copied by every sync tool.

### keyring with its own backend choice

- Good: one call, works on every system.
- Bad: keyring picks from `PYTHON_KEYRING_BACKEND`, its `keyringrc.cfg`, then every installed backend, third-party plugins and keyrings.alt's plaintext and "encrypted" files included. One stray install or setting turns a keychain into a file.

### keyring's native backends, picked by Horkos from an allowlist, plus the environment

- Good: the OS keychain is per user and encrypted at rest; the environment and mounted files cover servers and containers, the way Docker, Compose and Kubernetes already hand secrets over.
- Bad: no keychain on a headless Linux server, an SSH session with a locked collection, or WSL. Horkos says so and offers the two safe options instead of writing a file.

## Decision

Chosen: the OS keychain through an allowlist Horkos applies itself, plus `HORKOS_SECRET_<NAME>` and its `_FILE`, because it covers every place Horkos runs without ever storing a secret in a file Horkos writes.

- **Sources, in order; the first that has the secret wins:**
  1. `HORKOS_SECRET_<NAME>`: the name in upper case, hyphens as underscores. One underscore after `HORKOS`, so the config loader never reads it as an override.
  2. `HORKOS_SECRET_<NAME>_FILE`: a path to a file. On Linux and macOS it must be a regular file, after any symlink, that only its owner can read or write (0600 or 0400), or it's refused with the fix. On Windows, mode bits say only read-only or not, and the standard library can't read an ACL, so the file's folder must keep it private. One trailing newline is stripped; over 8 KiB is refused.
  3. The keychain entry for this project: service `horkos`, account `<project id>/<name>`, the project id being its state folder's name (P1.1-3).
  4. The keychain entry for the user: account `user/<name>`, shared by every project.
- **The allowlist.** macOS: the Keychain. Windows: Credential Manager. Linux: the Secret Service, or KWallet. Horkos builds the backend itself and never calls keyring's picker. A backend named in `PYTHON_KEYRING_BACKEND` or `keyringrc.cfg` is used only if it's on the list, and otherwise refused by name, with the reason, and never imported: keyrings.alt's files, the null and fail backends, the chainer, any plugin. When none works, `NoSecureKeychain` says so and offers the variable or file, or a Secret Service (GNOME Keyring or KeePassXC) on Linux.
- **SecretValue.** It prints as `SecretValue(****)`; a format spec, pickling, copying and `json.dumps` raise; comparison uses `hmac.compare_digest`; `.reveal()` is the one way to the text. `revealed_values()` gives redaction (P1.3-4) what to scrub.
- **Writing.** `horkos secret set` and `unset` write the keychain only. A value is checked first: not empty, no padding, no line break or NUL, under the backend's limit (2560 bytes of UTF-16 on Windows, 8 KiB elsewhere). It's read back once after writing and compared in constant time.
- **No `get` or `show`.** Secrets go into Horkos and stay there. A command that printed one would put it in scrollback, terminal logs, screen shares and, through an agent that runs it, a transcript. The OS's own tools read a value for someone who truly needs it.
- **No value as an argument.** `set` reads a hidden prompt, asked twice, or one line of `--stdin`. Arguments land in shell history and, on Linux, in `/proc/<pid>/cmdline`, readable by every user by default. When echo can't be hidden, `set` refuses instead of echoing.
- **child_environment.** Every process Horkos starts gets a copy of the environment with each `HORKOS_SECRET_` variable removed, and only what a session needs added through `extra`. A conventions test fails the build when a module starts a process without it.
- **The config guard.** After loading, every string in horkos.yaml and in the overrides is scanned for tokens in formats their vendors document (Anthropic, GitHub, Slack), as gitleaks does, and every key named like a secret (`token`, `api_key`, `password`, `secret`) is refused. Each is a config problem at its line that never shows the value.

### What is protected

- Secrets committed to git or written in `horkos.yaml`.
- Other users on the machine: the keychain is per user, and secret files must be owner-only.
- Secrets printed in logs, errors, `--json` or tracebacks.
- Agents and tools reading the operator's keys from their environment.
- Shell history and the process list.
- Backups: secrets are never in the state folder (P1.1-6 says so too).

### What isn't

- Malware, or anyone, running as the same user: they can ask the keychain as Horkos does.
- Administrators and root.
- A memory dump of a running Horkos: Python can't wipe a string.
- A secret you export in your own shell profile: every program you start sees it.
- An agent given a secret on purpose through `extra`. Engines pass only what a session needs (P1.8 to P1.10); the threat model (P5.9-1) covers what an agent can do with it.

## Consequences

- Good: one interface for every later feature, and one place to review how a secret moves.
- Good: servers and containers need no keychain; desktops need no setup.
- Bad: a headless Linux machine needs a variable, a file or a Secret Service. The page says how.
- Bad: on macOS, a new Python binary may be asked again for Keychain access after an upgrade, as the Keychain trusts the program that created the entry.
- Watch: a vendor changing its token format, which the guard would then miss; keyring adding a backend that should be allowed; or a feature that needs to pass more than one secret to a child.

## Links

- [keyring 25.7.0](https://github.com/jaraco/keyring): `core.py`, `backend.py` and `backends/`, and the README's headless Linux and security notes, checked 13 Dec 2026.
- [CREDENTIALW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw): `CRED_MAX_CREDENTIAL_BLOB_SIZE` (5*512 bytes); [CredWrite](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew): the user's credential set, checked 13 Dec 2026.
- [Access control lists](https://developer.apple.com/documentation/security/access-control-lists) and [TN3127](https://developer.apple.com/documentation/technotes/tn3127-inside-code-signing-requirements): who the Keychain trusts, and why a changed binary is asked again, checked 13 Dec 2026.
- [Secret Service API](https://specifications.freedesktop.org/secret-service/latest/): locked collections and prompts, checked 13 Dec 2026.
- [Compose secrets](https://docs.docker.com/reference/compose-file/container-spec/), [swarm secrets](https://docs.docker.com/engine/swarm/secrets/) and [Kubernetes secret volumes](https://kubernetes.io/docs/tasks/inject-data-application/distribute-credentials-secure/): mount paths and default modes, checked 13 Dec 2026.
- [getpass](https://docs.python.org/3.13/library/getpass.html), [subprocess](https://docs.python.org/3/library/subprocess.html), [proc(5)](https://man7.org/linux/man-pages/man5/proc.5.html) and [proc_pid_environ(5)](https://man7.org/linux/man-pages/man5/proc_pid_environ.5.html), checked 13 Dec 2026.
- Token formats: [Anthropic admin keys](https://platform.claude.com/docs/en/manage-claude/admin-api-keys), [GitHub's token formats](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/about-authentication-to-github), [Slack tokens](https://docs.slack.dev/authentication/tokens/) and [gitleaks v8.30.1's rules](https://github.com/gitleaks/gitleaks/blob/master/config/gitleaks.toml), checked 13 Dec 2026.
- The user's page: [Secrets](../reference/secrets.md). The server's model: [ADR-0007](0007-room-server-security-model.md).
