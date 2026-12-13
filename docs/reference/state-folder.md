---
title: State folder
description: "The state folder: where a room keeps its ledger and its lock, which files are safe to touch, and why one folder runs one server."
---

# State folder

The state folder is where a room keeps its state on your machine: today the ledger, and the lock that gives the folder one server. It stays on your machine, as [Privacy](../community/privacy.md) says.

## Where it is

The state folder is the folder that holds the ledger file:

- the folder of `--ledger PATH`, when a command is given one;
- otherwise `paths.state` in `horkos.yaml`, read from the folder holding `horkos.yaml`, with `~` for your home folder. The ledger is `ledger.db` in it.

`horkos serve` and every `horkos ledger` command follow this one rule, so they always agree on the folder. This version of Horkos has no standard state folder for your system yet: set `paths.state`, or pass `--ledger PATH`. `horkos serve` makes the folder if it's missing, readable by you alone.

## What's in it

| File | What it is | Safe to copy, delete or edit? |
| --- | --- | --- |
| `ledger.db` | The [ledger](ledger.md), the record of everything that happened in the room. | Copy it only while no server runs, or use `horkos ledger export`. Never edit or delete it. |
| `ledger.db-wal`, `ledger.db-shm` | SQLite's write-ahead log and its index, there while the ledger is open. | Never delete them: the log can hold changes not yet in `ledger.db`. SQLite folds them in and removes them when the last connection closes. |
| `ledger.db.v1.bak` | A backup an upgrade made before migrating the ledger, as [Upgrades](ledger.md#upgrades) says. | Yes: copy it anywhere, and delete it once you no longer need to go back. |
| `server.lock` | The lock that gives the folder one server or command at a time. It's empty. | Never while a server runs. It's never deleted, and doesn't need to be: a lock file left after a crash is just a file. |
| `server.json` | Who holds the lock, and where the server listens. | Read it, but never edit or delete it while a server runs. Horkos removes it when the holder stops. |

`server.lock` and `server.json` are readable by you alone. `server.json` never holds a secret: a server's process id, start time in UTC, Horkos version, host name and addresses, for example:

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

`purpose` is `server`, or the command that holds the folder, such as `ledger migrate`. `listening` is empty until the server listens, then lists each URL or socket path, with the real port when `--port 0` picked one.

## One server per folder

Two servers sharing one folder would both write the ledger, hand out the same IDs and start the same agents twice. So `horkos serve` locks the state folder before it opens the ledger, and holds the lock until it stops. A second `horkos serve` on the same folder stops before it opens anything, with exit code 4:

```text
error: Another Horkos server is already using this state folder.
  Process 48213 started at 21:02 (12 minutes ago), Horkos 0.1.0, listening on http://127.0.0.1:8787.
fix: stop that server (Ctrl+C in its terminal), or point this one at another state folder with paths.state or --ledger.
```

With `--json`, the error, the fix and the holder's fields are one JSON document. Two configs that name the same folder share one lock; two different folders are two rooms, and run side by side.

The lock is the operating system's: `flock` on Linux and macOS, and a byte-range lock on Windows. The operating system releases it when the process ends, however it ends, even when it's killed or crashes. So a crash never leaves the folder locked, and there is nothing to clear by hand: start the server again. The `server.json` a crash leaves behind is ignored, and overwritten by the next server. Only the lock says whether a server runs, never a process id or a file. The agents a server starts never inherit it.

`horkos ledger migrate` takes the same lock for the whole migration, `--check` included, so it's refused while a server runs, and a server can't start while it runs: the message then names the command. The commands that only read, `horkos ledger list`, `show`, `stats`, `export`, `path` and `check`, take no lock and work beside a running server.

## Keep it on a local disk

Locks on network file systems, such as NFS and SMB shares, may not keep a second server out, and SQLite warns that network file systems can corrupt a database. Keep the state folder on a local disk. On Linux, `horkos serve` logs a warning when the folder is on a network file system, and on Windows when it's a network path such as `\\server\share`. It's only a warning: the server still starts. macOS has no such check yet.

Later versions add their files here, such as the room's access token, its logs and its backups, and this page lists each one.
