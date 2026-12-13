---
title: Private term scan
description: "How horkos check terms keeps private names out of the repository: where a maintainer keeps the list, its format, and what each mode scans."
---

# Private term scan

Horkos is public, so names, IDs, emails and paths from private work must never reach it. `horkos check terms` scans text against a private list that lives only on a maintainer's machine. [Contributing](../community/contributing.md) says when it runs and what to do when a term got through.

## Keeping a list

Any maintainer can keep a list anywhere outside the repository and point at it in one of three ways. The first that is set wins:

1. `horkos check terms --list <path>`, for one run;
2. the `HORKOS_PRIVATE_TERMS` environment variable;
3. `git config horkos.privateTerms <path>`, in one clone, or with `--global` for every clone. Git config is never stored in the repository.

Give an absolute path, or one starting with `~`: the `just` recipes and the hook run `horkos` in `server/`. A leading `~` or `~/` (also `~\` on Windows) means your home folder as the system reports it, `USERPROFILE` on Windows and `HOME` elsewhere, the same for all three settings. horkos expands it itself, even in git config, because Git Bash sets `HOME` to another folder than `USERPROFILE`. `~user` is not expanded. The variable's and the key's names are set in `.horkos/terms.toml`. A path that is set but missing fails with exit code 2. The check never prints the list's path or any of its entries, in any mode: an error names only the setting and the line number, and a match shows only its first character, followed by asterisks.

## The list format

The list is plain UTF-8, one entry per line:

- Blank lines, and lines that start with `#`, are skipped. Spaces around an entry are ignored.
- A plain entry matches as a whole word, ignoring case: no letter, digit or underscore may come just before or after it. It may hold spaces, dots, slashes and hyphens, which match themselves.
- An entry that starts with `re:` is a Python regular expression, matched ignoring case, such as `re:\bXY-\d+\b` for ticket ids.

A malformed regular expression, or a list with no entries, fails with exit code 3 and names the line.

## What it scans

- `horkos check terms` (`just check-terms`): every file that is tracked or untracked and not ignored, at its current content, every file name, and the current branch name.
- `--range <from>..<to>`: what a push of those commits publishes. That is every blob the push sends, so a term added and removed again inside the range is still found, every file name changed, and every commit message, author and committer name and email. One commit on its own means its whole history.
- `--all-history` (`just check-terms-history`): every blob, file name, commit message, author, committer and ref name that any ref reaches. Run it before a release.
- `--stdin`: the text on standard input, such as a pull request's title and body or release notes.
- `--name <text>` adds a name to scan in any mode.

Binary files are skipped. It exits with 0 when nothing matches and 1 on any match, and supports `--json`.
