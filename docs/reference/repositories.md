---
title: Repositories
description: "repos in horkos.yaml: every repository the room works in, each field and what goes wrong when it's wrong, the review modes, how Horkos finds a piece of work's repo, and horkos repos check."
---

# Repositories

`repos` lists every repository the room works in, what each is called, where it lives, where finished work is pushed, and how strictly its work is reviewed, and Horkos works out which one any piece of work belongs to, or says plainly when it can't.

## An example with three repos

Acme's team works on a web shop, its infrastructure, and the dotfiles the team shares:

```yaml
version: 2
repos:
  - id: shop
    path: ~/src/acme-commerce
    github: acme/commerce
  - id: infra
    path: ~/src/acme-infra
    github: acme/infra
    push_branch: develop
  - id: dotfiles
    path: ~/src/team-dotfiles
    review: plain
```

- **`shop`** is first, so it's the default repo: work that says nothing about its repo goes there. Its `github` lets later features watch its pushes and checks. It sets no `push_branch`, so work lands on the branch the clone records as the remote's default.
- **`infra`** lands on `develop`, not on its remote's default, so it says so.
- **`dotfiles`** has no fingerprint tooling and ships to no one, so its review is `plain`. Nothing needs to watch it on GitHub, so it leaves `github` out.

All three use the remote `origin`, the default.

## Each field

| Field | Required | What it is | What goes wrong when it's wrong |
| --- | --- | --- | --- |
| `id` | yes | The repository's name in the room. Agents write it, units record it, and prompts name it, as in `Repo: shop`. Like an agent's id: up to 32 lowercase letters and digits, in words joined by single hyphens, starting with a letter. | **Keep it once work uses it.** From P2, units store it: after a rename, work recorded under the old id no longer finds its repo. |
| `path` | yes | The top folder of your clone, the one that holds `.git`, a file or a folder. Read like every path in `horkos.yaml`: from the folder that holds `horkos.yaml`, with `~` for your home folder. On Windows, `C:\src\acme` and `~/src/acme` both work. | A folder inside a clone, a bare repository or a path that isn't there is a problem: no agent can work there. A worktree works, with a warning: point it at the main clone, so Launch's worktrees share it. |
| `github` | no | The repository on GitHub, as `owner/name`: the part of its address after `github.com/`, such as `acme/commerce`. A GitHub Enterprise repository is written the same way. | Watching pushes and checks (P3.4) needs it. When it doesn't match the remote's URL, `horkos repos check` warns. |
| `remote` | no, `origin` | The remote that finished work is pushed to and read from. Set it for a fork or a mirror, such as `upstream`. | A remote the clone doesn't have is a problem; the check names the remotes it has fetched from. |
| `push_branch` | no, the remote's default | The branch a push lands on after your GO (P3.3), and the base new work starts from: Launch's worktrees (P3.9) start at `<remote>/<push_branch>`. | Unset, Horkos uses the default branch your clone recorded in `refs/remotes/<remote>/HEAD`. A clone that never recorded one is a problem. A branch the clone hasn't fetched is a warning. |
| `review` | no, `by-hash` | How strictly the room binds reviews to code here: `by-hash` or `plain`. | `plain` on code that ships drops the fingerprints, the conformance matrix and sensitive paths. |

Each rule across entries is checked when `horkos.yaml` loads: at least one repo; each `id`, each `path` as written, and each `github` in any case listed once; `push_branch` a valid branch name by the rules of `git check-ref-format --branch`; `remote` a name `git remote add` takes. Two entries that are one repository written two ways, through a link, another case or a worktree, can only be caught by git: `horkos repos check` catches them.

## Review modes

Both modes always need a review and your GO.

| | `by-hash` (default) | `plain` |
| --- | --- | --- |
| A verdict is bound to | the change's fingerprints (P2): its exact diff, its files, the commits under it | the commit's SHA |
| After a rebase that doesn't change the change | the verdict carries over, because the fingerprints still match | every review is needed again, because the SHA changed |
| Conformance matrix and sensitive paths | yes | no |
| Use it for | product code, infrastructure, anything that ships | small repos with no fingerprint tooling yet, such as dotfiles, notes or config |

P2.6 and P2.7 build what each mode does. Today Horkos records the choice and shows it.

## The default repo

The first repo in the list is the default. Work with no other evidence of its repo goes there, and Horkos always says it did. There's no `default: true` flag, so there can never be two. To change the default, move another entry to the top.

## How Horkos finds a piece of work's repo

Every unit, turn and prompt asks one question, with whatever evidence it has, and gets back the repo and how it was found. The evidence, in order:

| How | The evidence | Example |
| --- | --- | --- |
| given | The work names a repo id. An id that isn't in `repos` is an error that lists the ids, never the default. | shop, named by the work |
| prompt | The prompt's own `Repo:` line. | shop, from the prompt's Repo: line |
| worktree | The folder the work runs in is a clone or a worktree of the repo: their git common dirs match. | shop, from the folder the work is in |
| commit | A 7 to 40 hex SHA found in exactly one repo. | shop, from the commit, found only there |
| default | No evidence at all. GO (P3.3) refuses this. | shop, the default repo, with no other evidence |

**The `Repo:` line** counts only as a line of its own, and only the first one: `Repo: shop`, in any case, with an optional leading `-`, `*` or `>`, and the value optionally in backticks. The value is an id, a path (as written, with `~`, or the same folder), or a GitHub `owner/name`. Any other mention of a repo in the prompt never counts, because a prompt may talk about another repo. A `Repo:` line that names nothing is an error:

```text
The prompt's Repo: line says payments, which is no repo's id, path or GitHub name. The repos are: shop, infra, dotfiles.
```

**A commit** is looked up in every repo, read-only. Found in one, that's the repo. Found in none, it's no evidence, since it may not be fetched yet. Found in several, as a fork and its upstream share history, other evidence must pick one of them, or it's an error:

```text
Commit 4f2a9c1 is in shop and fork, and nothing else says which repo the work is in.
```

**Evidence that disagrees** is an error that names each piece. Horkos never picks one:

```text
The prompt's Repo: line says infra, but commit 4f2a9c1 is only in shop.
The work names shop, but ~/wt/dns is in infra.
```

## horkos repos and check

`horkos repos` lists every repo, the default marked, then gives each warning and problem with its fix. `--json` gives the same data as `GET /api/repos`:

```console
$ horkos repos
id               path                 github         push branch            review   status
shop (default)   ~/src/acme-commerce  acme/commerce  main (remote default)  by-hash  ok
infra            ~/src/acme-infra     acme/infra     develop                by-hash  ! origin/develop not fetched
dotfiles         ~/src/team-dotfiles  -              main (remote default)  plain    ok

Warnings and problems
! infra   origin/develop isn't in this clone yet.
    fix: run git fetch origin.

3 repos: no problems, 1 warning. The default is shop.
```

- **push branch** is `push_branch`, or `(remote default)` when it comes from the clone.
- **status** is `ok`, or the worst finding in a few words: `!` for a warning, `✗` for a problem.

`horkos repos check` runs the same checks and exits 0 when there's no problem, warnings allowed, or 1 with each problem listed. `--strict` fails on a warning too, for CI. `horkos doctor` (P1.16-2) will run it. Each check, in order:

| Check | Status when it fails | Example message |
| --- | --- | --- |
| The path exists and is a folder | problem | ~/src/acme-infra doesn't exist. |
| It's a git repository | problem | ~/src/notes isn't a git repository. |
| It isn't bare, or a `.git` folder | problem | ~/srv/acme.git is a bare repository. |
| It's the top of the working tree | problem | ~/src/acme/web is inside the repository ~/src/acme. |
| It isn't a worktree of another clone | warning | ~/wt/feature is a worktree of ~/src/acme. |
| The remote exists | problem | This clone has no remote named upstream. It has fetched from: origin. |
| `github` matches the remote's URL, in any URL form and on any host | warning | github says acme/commerce but origin points to acme/shop. |
| The push branch is known | problem | push_branch isn't set and this clone doesn't know origin's default branch. |
| `<remote>/<push_branch>` is in the clone | warning | origin/dev isn't in this clone yet. |
| No other entry is the same repository | problem | shop and web are the same repository: ~/src/acme. |

A check that can't go on stops the ones after it: a missing folder has no remote to check. `horkos repos` also reads each clone's current branch, for information only.

`horkos repos add <path>` adds a clone: it reads the id from the folder's name, `github` from a github.com remote, and leaves `push_branch` to the remote's default when the clone knows it. It shows the change and the checks, then asks; `--yes` answers. It refuses a folder that isn't the top of a working tree, and a repository already listed. `horkos repos remove <id>` refuses the last repo; from P2.5-1 it will also refuse a repo that open work uses. Both keep the comments in `horkos.yaml`. The server reads `repos` when it starts, logs `repos.loaded` and one `repos.check_problem` per problem, and starts anyway. From P1.8, agents won't start in a repo with a problem.

## What Horkos never does to your repositories

Horkos reads your repositories through a short allowlist of git commands: `rev-parse`, `symbolic-ref` reading one ref, `remote get-url`, `for-each-ref`, `cat-file -e` and `config --get`. Anything else is refused before git runs. So it never:

- fetches, pulls, pushes or runs `ls-remote`: nothing reaches the network, and a partial clone never fetches a missing object (`GIT_NO_LAZY_FETCH=1`);
- writes to a repository, or takes its index lock (`GIT_OPTIONAL_LOCKS=0`);
- runs `git status`, a git hook, or the fsmonitor program a repository's config names (`-c core.fsmonitor=false`);
- asks for a password (`GIT_TERMINAL_PROMPT=0`);
- changes `safe.directory` or any other setting;
- shows or logs a password or token from a remote's URL: it's taken out first.

It does read your own git config, such as `safe.directory`, `includeIf` and `url.<base>.insteadOf`, so it sees your repositories as git does.

## Problems and their fixes

| Problem | Fix |
| --- | --- |
| Git refuses to read ~/src/acme because it belongs to another user. | git's "dubious ownership" check. If you trust it, run `git config --global --add safe.directory ~/src/acme`, or make the clone yours. Horkos never adds it for you. |
| ~/src/acme-infra doesn't exist. | Clone it there, or correct `path`. |
| ~/src/acme/web is inside the repository ~/src/acme. | Set `path` to the clone's top folder. |
| ~/srv/acme.git is a bare repository. | Point `path` at a clone with files. |
| ~/wt/feature is a worktree of ~/src/acme. | Point `path` at the main clone. |
| This clone has no remote named upstream. | Set `remote` to the one you push to, or run `git remote add upstream <url>`. |
| github says acme/commerce but origin points to acme/shop. | Correct `github`, or the remote's URL with `git remote set-url`. |
| push_branch isn't set and this clone doesn't know origin's default branch. | Run `git remote set-head origin --auto`, which asks the remote, or set `push_branch`. Horkos only names it: it never touches the network. |
| origin/develop isn't in this clone yet. | Run `git fetch origin`. |
| shop and web are the same repository. | List it once: `horkos repos remove web`. |
| git took more than 10 seconds. | Check that the disk answers, then run `horkos repos check` again. |

Each error has a code, such as `repos.unknown` or `repos.conflicting`: see [Errors](errors.md#repos).

## Moving from version 1

Version 1 of `horkos.yaml` had one folder of code, `paths.checkout`. Version 2 replaced it with `repos`, so this Horkos refuses a version 1 file with the fix: run `horkos config migrate`. It shows the change, checks the result, asks, and keeps the old file beside the new one as `horkos.yaml.v1.bak`:

```diff
-version: 1
+version: 2
 ...
-paths:
-  # Where your clone of the shop lives. Change it to yours.
-  checkout: ~/src/acme-commerce
+repos:
+  - id: acme-commerce
+    # Where your clone of the shop lives. Change it to yours.
+    path: ~/src/acme-commerce
```

The new entry's `id` comes from the folder's name, and its `path` is the checkout's value exactly as you wrote it. The checkout's comments move with it, and `paths` keeps `state` or goes when nothing is left. Then add `github`, any other repos, and rename the id if you like: nothing has recorded it yet.
