---
title: Sample repo
description: "Acme Platform, the made-up project repo Horkos builds with horkos sample create: its history, its situations and why it is the same on every machine."
---

# Sample repo

Acme Platform is a made-up project that Horkos builds as a git repository, for demos, for trying Horkos on a safe project, and for its own tests. It has a small Python API, two Terraform roots, database migrations, a CI workflow, a logo and a binary seed file. Its history is written by two made-up people, Dana Reyes and Sam Okafor, whose emails are on `acme.example`, a domain reserved for examples.

Every build is the same, byte for byte: the same files, modes, commits, tags and signatures, with the same SHAs, on Linux, macOS and Windows. Review by Hash fingerprints git history, so its tests need history whose every hash is known in advance.

## Build it

```console
$ horkos sample create acme
$ git -C acme log --graph --oneline --all
```

`horkos sample create <folder>` builds the repository into a new or empty folder and prints the folder, the branches and the situations. With `--json`, it prints the manifest instead: every ref and its full SHA, the tree of each branch tip, and the situations. A folder that is not empty is refused, with exit code 2.

It needs git 2.34 or later, the first version that signs commits with SSH keys, and `ssh-keygen`. When either is missing or git is too old, it exits 1 and says how to install it on each system. On Windows it uses the `ssh-keygen` that comes with Git for Windows.

A build takes well under a second.

## The history

`main` starts with the whole project, gets two ordinary commits and the annotated tag `v0.1.0`, then two more commits. The feature branches start either from `v0.1.0`, an older main, or from the newest main. A branch that is rewritten keeps its old version: the rewrite is made on a new branch named after it, such as `feature/clean` and `feature/clean-shifted`, so both can be compared.

`scripts/deploy.sh` is executable, mode `100755`, on every branch. `assets/logo.png` and `assets/seed.bin` are binary, and the repository's `.gitattributes` says so.

## Situations

Each situation is one case the protocol must handle. It names the ref a review was given on, before, and the ref as it stands later, after. A situation with no before has nothing earlier to compare against.

--8<-- "docs/reference/sample-situations.md"

Tests refer to a situation by its name and read its refs from the manifest, never a hardcoded SHA.

## The signed commits

The two commits on `feature/signed` are signed with an SSH test key that ships with Horkos and is published on purpose. Never trust it: anyone can sign with it. The repository trusts it in its own `.git/allowed_signers`, so `git verify-commit` passes there and nowhere else:

```console
$ git -C acme verify-commit feature/signed
Good "git" signature for sam@acme.example with ED25519 key SHA256:...
```

Ed25519 signatures are deterministic, and an SSH signature holds no timestamp, so the same commit signed on any machine has the same signature and the same SHA.

## Why it is the same everywhere

Every input to a hash is fixed in the code:

| Input | How it is fixed |
| --- | --- |
| File content | Templates and files built byte by byte in the package, UTF-8 with LF. The PNG uses uncompressed deflate blocks, so no zlib version can change it. |
| File modes | `core.fileMode` is off, and the executable script gets its mode from `git update-index --chmod=+x`, so neither the umask nor Windows changes it. |
| People | Names and emails come from the code through `GIT_AUTHOR_*` and `GIT_COMMITTER_*`. |
| Dates | A fake clock starts at 2026-01-05 09:00 UTC and moves seven minutes per commit, tag, rebase and amend, in `+0000`. |
| Config | git runs with no system, global or user config, `HOME` in a private folder, no hooks and no templates, `LC_ALL=C`, `TZ=UTC`, and `core.autocrlf` off, which Git for Windows turns on by default. |
| Signatures | The committed test key, through the `ssh-keygen` git itself runs. |

The test suite proves it. It builds the repository twice, in two processes with different folders and, on Linux and macOS, different umasks, and compares the refs and every object. It then compares the manifest with the one committed in `server/tests/data/sample_repo_manifest.json`. CI runs this on Linux, macOS and Windows.

To change the story, see "The sample repo" in [Contributing](../community/contributing.md).
