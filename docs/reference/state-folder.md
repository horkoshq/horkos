---
title: State folder
description: "The state folder: where a room keeps its ledger and its lock, which files are safe to touch, and why one folder runs one server."
---

# State folder

The state folder is where a room keeps its state on your machine: today the ledger, its logs, and the lock that gives the folder one server. It stays on your machine, as [Privacy](../community/privacy.md) says.

## Where it is

Every command finds the state folder by one rule, so `horkos serve`, `horkos stop`, and the `horkos ledger` and `horkos state` commands always agree on it:

1. the folder of `--ledger PATH`, when a command is given one;
2. otherwise `paths.state` in `horkos.yaml`, read from the folder holding `horkos.yaml`, with `~` for your home folder;
3. otherwise the project's standard state folder, under the standard root for your system.

The ledger is `ledger.db` in that folder. `horkos state path` prints the folder and which rule chose it:

```console
$ horkos state path
/home/dana/.local/state/horkos/projects/acme-4efcd6
Chosen by   the standard state folder for this project, under /home/dana/.local/state/horkos
```

`horkos serve` makes the folder if it's missing, readable by you alone.

## The standard state folder

With no `paths.state`, each project gets a folder of its own under the standard root, in the place your system keeps an app's own data:

| System | Standard root |
| --- | --- |
| Linux | `$XDG_STATE_HOME/horkos`, or `~/.local/state/horkos` when `XDG_STATE_HOME` is unset or not an absolute path |
| macOS | `~/Library/Application Support/Horkos` |
| Windows | `%LOCALAPPDATA%\Horkos\State`, such as `C:\Users\Dana\AppData\Local\Horkos\State` |

On Linux this follows the [XDG Base Directory spec](https://specifications.freedesktop.org/basedir-spec/latest/), which keeps history such as the ledger in `XDG_STATE_HOME`. On Windows the folder is the local app data folder, not the roaming one: a ledger belongs to one machine and can be large. Horkos asks Windows for the folder, and reads `%LOCALAPPDATA%` only if that fails. To keep the root somewhere else, for a portable setup or tests, set `HORKOS_STATE_HOME` to an absolute path.

Horkos makes the root and the `projects` folder in it readable by you alone. On Windows, they're in your user profile and are protected like the rest of it.

### How a project finds its folder

Each project's folder is `projects/<name>-<6 characters>` under the root, such as `projects/acme-4efcd6`: the project's name, made safe for a folder name, and a random suffix, so two projects named Acme never share one. In it, `project.json` says whose folder it is:

```json
{
  "config_folder": "/home/dana/code/acme",
  "name": "Acme",
  "created": "2026-12-13T05:00:09Z",
  "attached": "2026-12-13T05:00:09Z"
}
```

`config_folder` is the folder holding the project's `horkos.yaml`. A project finds its folder by that path, never by its name: renaming the project keeps its folder, and two checkouts of one repository are two projects. Horkos compares the paths through the file system, so a link to the folder, or the same path typed in another case on macOS or Windows, finds the same folder. The first command that needs a folder for a project makes it.

### Listing and moving

`horkos state list` lists every project folder under the root, with its project's name, when its ledger last changed, its size and its config folder:

```console
$ horkos state list
✓ acme-4efcd6     Acme    2026-12-13 09:41  1.2 MiB    running  /home/dana/code/acme
! globex-91c2aa   Globex  2026-12-10 17:02  88.0 KiB   orphan   /home/dana/old/globex

2 project folders under /home/dana/.local/state/horkos.
```

`running` marks a folder a server runs on. `orphan` marks one whose config folder is gone, usually because the project moved. Horkos never deletes a project folder: delete one yourself when you no longer need its history.

When you move a project, its next command makes a new, empty folder for the new place. To keep the history, attach the old folder from the project's new place:

```console
$ cd ~/code/globex
$ horkos state attach globex-91c2aa
Project   Globex
Was for   /home/dana/old/globex (gone)
Now for   /home/dana/code/globex
Point /home/dana/.local/state/horkos/projects/globex-91c2aa at this project? [y/N] y

Attached /home/dana/.local/state/horkos/projects/globex-91c2aa to this project.
```

`horkos state attach` takes the folder's name or its path, asks first (`--yes` skips the question), and rewrites `project.json` while it holds the folder's lock. It's refused, with exit code 4, while a server runs on that folder or on the project's current one. The folder the project used until then is kept. `horkos state path`, `list` and `attach` all take `--json`.

### Long paths on Windows

Windows limits a path to 260 characters unless long paths are turned on. A deep `paths.state` can pass that limit with the ledger's own files. When a state path would be too long and long paths are off, Horkos stops before it makes anything, with exit code 3, and says how to turn them on:

```text
error: The state path C:\Users\Dana\...\ledger.db is 274 characters long, over Windows' limit of 259, and long paths aren't turned on for this system.
fix: turn long paths on: in PowerShell as an administrator, run New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name "LongPathsEnabled" -Value 1 -PropertyType DWORD -Force, or turn on the policy Computer Configuration > Administrative Templates > System > Filesystem > Enable Win32 long paths, then restart Windows. Or set a shorter paths.state.
```

With long paths on, every state path works at any length. Every file name Horkos makes in a state folder also works on every system: none is a name Windows reserves, such as `CON` or `NUL`, or holds a character Windows forbids. A folder made on Linux opens on Windows, and the other way round.

## What's in it

| File | What it is | Safe to copy, delete or edit? |
| --- | --- | --- |
| `ledger.db` | The [ledger](ledger.md), the record of everything that happened in the room. | Copy it only while no server runs, or use `horkos ledger export`. Never edit or delete it. |
| `ledger.db-wal`, `ledger.db-shm` | SQLite's write-ahead log and its index, there while the ledger is open. | Never delete them: the log can hold changes not yet in `ledger.db`. SQLite folds them in and removes them when the last connection closes. |
| `ledger.db.v1.bak` | A backup an upgrade made before migrating the ledger, as [Upgrades](ledger.md#upgrades) says. | Yes: copy it anywhere, and delete it once you no longer need to go back. |
| `server.lock` | The lock that gives the folder one server or command at a time. It's empty. | Never while a server runs. It's never deleted, and doesn't need to be: a lock file left after a crash is just a file. |
| `access-token` | The room's [access token](../guides/signing-in.md), new at each start, which the CLI, the desktop app and your scripts send with every call. Readable by you alone. | Never copy or share it, and never put it in a backup: a backup never includes it. The server removes it when it stops; one left after a crash is harmless, since no server accepts it, and the next start replaces it. If it leaked, run `horkos token rotate`. |
| `server.json` | Who holds the lock, where the server listens, and on Windows how to ask it to stop. | Read it, but never edit or delete it while a server runs. Horkos removes it when the holder stops. |
| `backups/` | The [backups](../guides/backups.md) `horkos backup` makes, unless `backups.destination` or `--output` puts them elsewhere, and the `pre-restore-<time>.horkos-backup` files a restore makes first. Readable by you alone. | Yes: copy them to another disk, and delete old ones you no longer need. Keep the newest pre-restore backup until you're sure of a restore: `horkos restore --undo` uses it. |
| `backup.lock` | The small lock that lets one backup run at a time, manual or automatic, from the server or `horkos backup auto run`. It's empty, and a backup takes no state lock, so it runs beside a server. | Never delete it while a backup runs. Like `server.lock`, a crash leaves nothing to clear. |
| `automatic-backups.json` | The [automatic backups](../guides/automatic-backups.md)' status: the last attempt, the last success, the failures in a row, when the next is due, and the record of the encrypted backups this project made and the backup it's writing, so a same-named project's files are never touched. Readable by you alone, and never holds a passphrase. `horkos backup auto` reads it. | Read it any time. If you delete it, the next run rebuilds it from the backups folder, but the encrypted automatic backups made before are no longer on the record, so they're kept until you delete them yourself. |
| `.horkos-work-<random>/` | The work folder of a backup or a restore, readable by you alone, removed when it finishes. `horkos backup verify`, `show` and `list` use one in the system's temporary folder instead. | A leftover from a killed process holds only copies: delete it while no backup or restore runs. |
| `.restore-<id>/` | A restore in progress: `staged/` holds the backup's files, `previous/` the ones they replaced, and `journal.json` how far it got. Removed when the restore finishes. | Never touch it. If one is left after a crash, the next `horkos serve`, `horkos ledger migrate` or `horkos restore` puts every file back from it and removes it, as [Backups](../guides/backups.md#a-crash-during-a-restore) says. |
| `files/` | The [files](files.md) people attach, each kept once. `sha256/` holds each file, named by the SHA-256 of its bytes, in a folder named by its first two digits, such as `sha256/9f/9f86d0…`. `incoming/` holds the uploads being written, each `<random>.part`, never a kept file. Everything there is readable by you alone. A [backup](../guides/backups.md#files) holds each file in `sha256/` that its ledger records, never `incoming/` or a file no record names, and a restore swaps the whole `files/` folder with the ledger. | Never edit or delete a file in `sha256/` while a server runs: a file is found by its hash, and one changed no longer matches it. A `.part` left in `incoming/` by a crash is harmless, and the next start removes it. |
| `logs/` | The [logs](../guides/logs.md): one `horkos-<time>-<process id>.jsonl` file after another for each server or command that logged, JSON lines, readable by you alone. | Copy or read them any time, even while a server writes: Horkos never renames a file. Delete old ones if you like, though the server deletes them itself past `logging.keep_days` and `logging.max_total_mb`. |

`server.lock` and `server.json` are readable by you alone. `horkos stop` trusts the process id in `server.json` only that far: on Linux and macOS it refuses to signal anything when the state folder, `server.lock` or `server.json` isn't yours, can be written by other users, or is a link, and it signals only a process it has checked is the one holding the lock, so a stale `server.json` never reaches another process. `server.json` never holds a secret: a server's process id, start time in UTC, Horkos version, host name and addresses, for example:

```json
{
  "purpose": "server",
  "pid": 48213,
  "started": "2026-12-12T21:02:03Z",
  "version": "0.1.0",
  "host": "dana-laptop",
  "listening": ["http://127.0.0.1:8787"]
}
```

`purpose` is `server`, or the command that holds the folder, such as `ledger migrate`. `listening` is empty until the server listens, then lists each URL or socket path, with the real port when `--port 0` picked one. On Windows, a server's `server.json` also has `stop_event`, the name of the event `horkos stop` sets to ask it to stop, such as `Local\horkos-stop-48213`.

## One server per folder

Two servers sharing one folder would both write the ledger, hand out the same IDs and start the same agents twice. So `horkos serve` locks the state folder before it opens the ledger, and holds the lock until it stops. A second `horkos serve` on the same folder stops before it opens anything, with exit code 4:

```text
error: Another Horkos server is already using this state folder.
  Process 48213 started at 21:02 (12 minutes ago), Horkos 0.1.0, listening on http://127.0.0.1:8787.
fix: stop that server (horkos stop, or Ctrl+C in its terminal), or point this one at another state folder with paths.state or --ledger.
```

With `--json`, the error, the fix and the holder's fields are one JSON document. Two configs that name the same folder share one lock; two different folders are two rooms, and run side by side.

The lock is the operating system's: `flock` on Linux and macOS, and a byte-range lock on Windows. The operating system releases it when the process ends, however it ends, even when it's killed or crashes. So a crash never leaves the folder locked, and there is nothing to clear by hand: start the server again. The `server.json` a crash leaves behind is ignored, and overwritten by the next server. Only the lock says whether a server runs, never a process id or a file. The agents a server starts never inherit it.

`horkos ledger migrate` takes the same lock for the whole migration, `--check` included, so it's refused while a server runs, and a server can't start while it runs: the message then names the command. The commands that only read, `horkos ledger list`, `show`, `stats`, `export`, `path` and `check`, take no lock and work beside a running server.

## Keep it on a local disk

Locks on network file systems, such as NFS and SMB shares, may not keep a second server out, and SQLite warns that network file systems can corrupt a database. Keep the state folder on a local disk. On Linux, `horkos serve` logs a warning when the folder is on a network file system, and on Windows when it's a network path such as `\\server\share`. It's only a warning: the server still starts. macOS has no such check yet.

Secrets are never in the state folder: API keys and tokens live in your OS keychain or your environment, as [Secrets](secrets.md) says, so a copy or backup of the folder holds none.

## What a backup never holds

A backup holds `ledger.db`, `project.json`, every file in `files/sha256/` its ledger records and, by default, a snapshot of the config, as [Backups](../guides/backups.md#what-a-backup-holds) says. It never holds `server.lock`, `server.json`, `backup.lock` or `automatic-backups.json`, the ledger's `-wal` and `-shm` files (its copy of the ledger is one whole file), `ledger.db.vN.bak` migration backups, the `backups/` folder itself, `.horkos-work-*` and `.restore-*` folders, the room's access token, uploads in progress in `files/incoming/`, or stored files no record names. Logs are included only with `--with-logs`.

Later versions add their files here, such as the room's access token, and this page lists each one.
